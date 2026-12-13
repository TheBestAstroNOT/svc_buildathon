import math
import time

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from ortools.sat.python import cp_model

from .campaign_schemas import (
    CampaignConfig,
    CampaignCandidate,
    ProductEconomics,
)

from .response_model import (
    calculate_action_economics,
    money_to_paise,
    paise_to_inr,
    SCENARIO_MULTIPLIERS,
    RESPONSE_MODEL_VERSION,
)

from .action_policy import POLICY_VERSION


OPTIMIZER_VERSION = "growthpilot-cpsat-v1"


def parse_snapshot(value):

    timestamp = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if timestamp.tzinfo is None:

        raise ValueError(
            "Eligibility timestamp must be timezone-aware"
        )

    return timestamp.astimezone(timezone.utc)


def prepare_campaign_candidates(
    candidates,
    products,
):

    catalogue = {}

    for item in products:

        product = ProductEconomics.model_validate(
            item
        )

        if product.product_id in catalogue:

            raise ValueError(
                "Duplicate product ID"
            )

        catalogue[product.product_id] = product

    prepared = []

    seen = set()

    lead_signatures = {}

    snapshots = set()

    for item in candidates:

        candidate = CampaignCandidate.model_validate(
            item
        )

        key = (
            candidate.lead_id,
            candidate.action_id,
        )

        if key in seen:

            raise ValueError(
                f"Duplicate lead-action candidate: {key}"
            )

        seen.add(key)

        signature = (
            candidate.product_id,
            candidate.segment_id,
            candidate.prediction_mode,
            candidate.conversion_probability,
            candidate.priority_score,
            candidate.priority,
            candidate.purchase_intent,
        )

        previous = lead_signatures.get(
            candidate.lead_id
        )

        if previous is not None and previous != signature:

            raise ValueError(
                "Inconsistent lead information across actions"
            )

        lead_signatures[
            candidate.lead_id
        ] = signature

        if candidate.product_id not in catalogue:

            raise ValueError(
                "Unknown product in campaign candidate"
            )

        snapshots.add(
            parse_snapshot(
                candidate.evaluated_at
            )
        )

        prepared.append(
            calculate_action_economics(
                candidate,
                catalogue[candidate.product_id],
            )
        )

    if len(snapshots) > 1:

        raise ValueError(
            "Campaign candidates have mixed eligibility snapshots"
        )

    prepared.sort(
        key=lambda row: (
            row["lead_id"],
            row["action_id"],
        )
    )

    return prepared


def evaluate_allocation(
    selected,
    config,
    candidate_universe,
):

    config = CampaignConfig.model_validate(
        config
    )

    universe = {
        (row["lead_id"], row["action_id"]): row
        for row in candidate_universe
    }

    canonical = []

    seen_leads = set()

    for row in selected:

        key = (
            row["lead_id"],
            row["action_id"],
        )

        if key not in universe:

            raise ValueError(
                "Selected action outside candidate universe"
            )

        if row != universe[key]:

            raise ValueError(
                "Selected action differs from canonical candidate"
            )

        if row["lead_id"] in seen_leads:

            raise ValueError(
                "Multiple selected actions for one lead"
            )

        seen_leads.add(
            row["lead_id"]
        )

        if not row["eligible"]:

            raise ValueError(
                "Selected action is ineligible"
            )

        if not row["requires_approval"]:

            raise ValueError(
                "Selected outbound action lacks approval requirement"
            )

        canonical.append(row)

    spent = sum(
        row["cost_paise"]
        for row in canonical
    )

    actions = Counter(
        row["action_id"]
        for row in canonical
    )

    email_used = (
        actions["send_email"]
        + actions["webinar_invite"]
    )

    phone_used = actions["phone_call"]

    webinar_used = actions["webinar_invite"]

    budget = money_to_paise(
        config.budget_inr
    )

    if spent > budget:
        raise ValueError("Budget constraint violated")

    if email_used > config.email_capacity:
        raise ValueError("Email channel capacity violated")

    if phone_used > config.phone_capacity:
        raise ValueError("Phone capacity violated")

    if webinar_used > config.webinar_capacity:
        raise ValueError("Webinar capacity violated")

    if len(canonical) > config.max_selected_leads:
        raise ValueError("Selected lead limit violated")

    scenario_results = {}

    for scenario in SCENARIO_MULTIPLIERS:

        incremental_conversions = math.fsum(
            row["scenarios"][scenario][
                "incremental_conversion_probability"
            ]
            for row in canonical
        )

        revenue = sum(
            row["scenarios"][scenario][
                "expected_incremental_revenue_paise"
            ]
            for row in canonical
        )

        gross = sum(
            row["scenarios"][scenario][
                "expected_gross_contribution_paise"
            ]
            for row in canonical
        )

        net = gross - spent

        scenario_results[scenario] = {
            "expected_incremental_conversions": (
                incremental_conversions
            ),
            "expected_incremental_revenue_inr": (
                paise_to_inr(revenue)
            ),
            "expected_gross_contribution_inr": (
                paise_to_inr(gross)
            ),
            "marketing_cost_inr": (
                paise_to_inr(spent)
            ),
            "expected_net_contribution_paise": net,
            "expected_net_contribution_inr": (
                paise_to_inr(net)
            ),
            "net_return_on_marketing_spend_pct": (
                100.0 * net / spent
                if spent > 0 else None
            ),
        }

    return {
        "selected_leads": len(canonical),
        "selected_action_count": len(canonical),
        "action_counts": {
            action: actions[action]
            for action in (
                "send_email",
                "phone_call",
                "webinar_invite",
            )
        },
        "total_cost_paise": spent,
        "total_cost_inr": paise_to_inr(spent),
        "budget_inr": config.budget_inr,
        "unused_budget_inr": paise_to_inr(
            budget - spent
        ),
        "budget_utilization_pct": (
            100.0 * spent / budget
            if budget > 0 else 0.0
        ),
        "capacity_utilization": {
            "email": {
                "used": email_used,
                "limit": config.email_capacity,
                "remaining": (
                    config.email_capacity - email_used
                ),
            },
            "phone": {
                "used": phone_used,
                "limit": config.phone_capacity,
                "remaining": (
                    config.phone_capacity - phone_used
                ),
            },
            "webinar": {
                "used": webinar_used,
                "limit": config.webinar_capacity,
                "remaining": (
                    config.webinar_capacity - webinar_used
                ),
            },
        },
        "prediction_mode_counts": dict(
            Counter(
                row["prediction_mode"]
                for row in canonical
            )
        ),
        "segment_counts": dict(
            Counter(
                row["segment_id"]
                for row in canonical
            )
        ),
        "product_counts": dict(
            Counter(
                row["product_id"]
                for row in canonical
            )
        ),
        "scenario_results": scenario_results,
        "constraints_verified": True,
    }


def optimize_campaign(
    candidates,
    products,
    config=None,
):

    start = time.perf_counter()

    config = CampaignConfig.model_validate(
        config if config is not None else {}
    )

    prepared = prepare_campaign_candidates(
        candidates,
        products,
    )

    scenario = config.objective_scenario

    profitable = [
        row
        for row in prepared
        if row["scenarios"][scenario][
            "expected_net_contribution_paise"
        ] > 0
    ]

    if sum(
        row["scenarios"][scenario][
            "expected_net_contribution_paise"
        ]
        for row in profitable
    ) > 2**60:

        raise ValueError(
            "Optimization objective exceeds safe integer range"
        )

    model = cp_model.CpModel()

    variables = [
        model.new_bool_var(
            f"select_{index}"
        )
        for index in range(len(profitable))
    ]

    groups = defaultdict(list)

    for index, row in enumerate(profitable):

        groups[row["lead_id"]].append(
            variables[index]
        )

    for lead_variables in groups.values():

        model.add(
            sum(lead_variables) <= 1
        )

    model.add(
        sum(
            row["cost_paise"] * variables[index]
            for index, row in enumerate(profitable)
        )
        <= money_to_paise(config.budget_inr)
    )

    model.add(
        sum(
            variables[index]
            for index, row in enumerate(profitable)
            if row["channel"] == "email"
        )
        <= config.email_capacity
    )

    model.add(
        sum(
            variables[index]
            for index, row in enumerate(profitable)
            if row["action_id"] == "phone_call"
        )
        <= config.phone_capacity
    )

    model.add(
        sum(
            variables[index]
            for index, row in enumerate(profitable)
            if row["action_id"] == "webinar_invite"
        )
        <= config.webinar_capacity
    )

    model.add(
        sum(variables)
        <= config.max_selected_leads
    )

    coefficients = [
        row["scenarios"][scenario][
            "expected_net_contribution_paise"
        ]
        for row in profitable
    ]

    model.maximize(
        sum(
            value * variable
            for value, variable in zip(
                coefficients,
                variables,
            )
        )
    )

    for variable in variables:

        model.add_hint(
            variable,
            0,
        )

    solver = cp_model.CpSolver()

    solver.parameters.max_time_in_seconds = (
        config.time_limit_seconds
    )

    solver.parameters.num_search_workers = (
        config.solver_workers
    )

    solver.parameters.random_seed = (
        config.random_seed
    )

    status = solver.solve(model)

    status_name = solver.status_name(status)

    has_solution = status in (
        cp_model.OPTIMAL,
        cp_model.FEASIBLE,
    )

    if status in (
        cp_model.MODEL_INVALID,
        cp_model.INFEASIBLE,
    ):

        raise RuntimeError(
            f"Unexpected solver status: {status_name}"
        )

    if has_solution:

        selected = [
            row
            for index, row in enumerate(profitable)
            if solver.value(variables[index]) == 1
        ]

    else:

        selected = []

    allocation = evaluate_allocation(
        selected,
        config,
        prepared,
    )

    exact_objective = allocation[
        "scenario_results"
    ][scenario][
        "expected_net_contribution_paise"
    ]

    if has_solution:

        reported = solver.objective_value

        if abs(reported - exact_objective) > 0.5:

            raise RuntimeError(
                "Solver objective disagrees with independent evaluation"
            )

        upper_bound = math.ceil(
            solver.best_objective_bound
        )

        if upper_bound < exact_objective:

            raise RuntimeError(
                "Invalid solver objective bound"
            )

        gap = (
            100.0
            * (upper_bound - exact_objective)
            / max(abs(exact_objective), 1)
        )

    else:

        upper_bound = None

        gap = None

    selected_keys = {
        (row["lead_id"], row["action_id"])
        for row in selected
    }

    selected_output = []

    for row in selected:

        selected_output.append({
            **row,
            "selection_status": (
                "proposed_pending_approval"
            ),
            "execution_authorized": False,
        })

    eligible_leads = {
        row["lead_id"]
        for row in prepared
    }

    selected_leads = {
        row["lead_id"]
        for row in selected
    }

    snapshot = (
        parse_snapshot(
            prepared[0]["evaluated_at"]
        )
        if prepared else None
    )

    return {
        "optimizer_version": OPTIMIZER_VERSION,
        "response_model_version": RESPONSE_MODEL_VERSION,
        "policy_version": POLICY_VERSION,
        "solver": "Google OR-Tools CP-SAT",
        "solver_status": status_name,
        "has_solver_solution": has_solution,
        "optimality_proven": (
            status == cp_model.OPTIMAL
        ),
        "fallback_used": not has_solution,
        "objective_scenario": scenario,
        "objective_value_paise": exact_objective,
        "objective_value_inr": paise_to_inr(
            exact_objective
        ),
        "best_objective_bound_paise": upper_bound,
        "best_objective_bound_inr": (
            paise_to_inr(upper_bound)
            if upper_bound is not None
            else None
        ),
        "optimality_gap_pct": gap,
        "solver_wall_time_seconds": (
            solver.wall_time
        ),
        "total_execution_seconds": (
            time.perf_counter() - start
        ),
        "campaign_config": config.model_dump(
            mode="json"
        ),
        "eligible_candidate_count": len(
            prepared
        ),
        "positive_value_candidate_count": len(
            profitable
        ),
        "non_positive_candidates_excluded": (
            len(prepared) - len(profitable)
        ),
        "eligible_lead_count": len(
            eligible_leads
        ),
        "unselected_eligible_lead_count": len(
            eligible_leads - selected_leads
        ),
        "unselected_candidate_count": (
            len(prepared) - len(selected_keys)
        ),
        "eligibility_snapshot": (
            snapshot.isoformat()
            if snapshot is not None
            else None
        ),
        "campaign_horizon_end": (
            (
                snapshot
                + timedelta(
                    days=config.campaign_horizon_days
                )
            ).isoformat()
            if snapshot is not None
            else None
        ),
        "allocation": allocation,
        "selected_actions": selected_output,
        "outreach_executed": False,
        "requires_execution_revalidation": True,
        "limitations": [
            "Financial outputs use explicit assumed response rates.",
            "No randomized causal uplift model was trained.",
            "Model propensity is not a validated untreated baseline.",
            "Heuristic priority scores are not conversion probabilities.",
            "Candidate eligibility is trusted backend snapshot data.",
            "Campaign horizon is not a day-by-day schedule.",
            "Eligibility must be rechecked immediately before sending.",
            "Costs and margins are fictional demonstration assumptions.",
        ],
    }
