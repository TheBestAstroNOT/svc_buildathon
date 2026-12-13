import math

import numpy as np

from .response_model import RESPONSE_RATES


RISK_MODEL_VERSION = "growthpilot-risk-v1"

DEFAULT_TRIALS = 20000
DEFAULT_SEED = 42

SCENARIOS = (
    "pessimistic",
    "expected",
    "optimistic",
)


def prepare_risk_inputs(selected_actions, scenario="expected"):

    if scenario not in SCENARIOS:
        raise ValueError("Unknown financial scenario")

    ids = set()

    probabilities = []
    margins = []
    prices = []
    costs = []
    headrooms = []
    base_rates = []

    for row in selected_actions:

        lead_id = row["lead_id"]

        if lead_id in ids:
            raise ValueError("Duplicate selected lead")

        ids.add(lead_id)

        if row["eligible"] is not True:
            raise ValueError("Ineligible selected action")

        if row["requires_approval"] is not True:
            raise ValueError("Missing approval requirement")

        probability = float(
            row["scenarios"][scenario][
                "incremental_conversion_probability"
            ]
        )

        margin = float(row["contribution_margin_inr"])
        price = float(row["product_price_inr"])
        cost = float(row["cost_inr"])

        if not all(
            math.isfinite(value)
            for value in [probability, margin, price, cost]
        ):
            raise ValueError("Non-finite risk input")

        if not 0 <= probability <= 1:
            raise ValueError("Invalid response probability")

        if not 0 < margin <= price:
            raise ValueError("Invalid product economics")

        if cost < 0:
            raise ValueError("Negative marketing cost")

        mode = row["prediction_mode"]

        if mode == "predictive_ml":

            propensity = row["conversion_probability"]

            if propensity is None:
                raise ValueError("Missing predictive probability")

            propensity = float(propensity)

            if not math.isfinite(propensity):
                raise ValueError("Invalid predictive probability")

            if not 0 <= propensity <= 1:
                raise ValueError("Invalid predictive probability")

            headroom = 1.0 - propensity

        elif mode == "heuristic":

            if row["conversion_probability"] is not None:
                raise ValueError("Heuristic probability must be null")

            headroom = 1.0

        else:
            raise ValueError("Unsupported prediction mode")

        if probability > headroom + 1e-10:
            raise ValueError("Probability exceeds headroom")

        intent = row["purchase_intent"] or "unknown"

        base_rate = float(
            RESPONSE_RATES[intent][row["action_id"]]
        )

        probabilities.append(probability)
        margins.append(margin)
        prices.append(price)
        costs.append(cost)
        headrooms.append(headroom)
        base_rates.append(base_rate)

    return {
        "probabilities": np.asarray(
            probabilities, dtype=float
        ),
        "margins": np.asarray(
            margins, dtype=float
        ),
        "prices": np.asarray(
            prices, dtype=float
        ),
        "costs": np.asarray(
            costs, dtype=float
        ),
        "headrooms": np.asarray(
            headrooms, dtype=float
        ),
        "base_rates": np.asarray(
            base_rates, dtype=float
        ),
    }


def analytical_risk(selected_actions, scenario="expected"):

    data = prepare_risk_inputs(
        selected_actions,
        scenario,
    )

    p = data["probabilities"]
    margins = data["margins"]
    prices = data["prices"]

    total_cost = float(data["costs"].sum())

    expected_gross = float(np.dot(p, margins))

    expected_revenue = float(np.dot(p, prices))

    variance = float(
        np.sum(
            margins ** 2 * p * (1.0 - p)
        )
    )

    probability_zero = float(
        np.prod(1.0 - p)
    )

    return {
        "scenario": scenario,
        "selected_leads": int(len(p)),
        "marketing_cost_inr": total_cost,
        "expected_incremental_conversions": float(p.sum()),
        "expected_incremental_revenue_inr": expected_revenue,
        "expected_gross_contribution_inr": expected_gross,
        "expected_net_contribution_inr": (
            expected_gross - total_cost
        ),
        "net_contribution_variance": variance,
        "net_contribution_std_inr": math.sqrt(variance),
        "probability_zero_incremental_conversions": (
            probability_zero
        ),
        "independence_assumption": True,
    }


def summarize_simulation(net, conversions, revenue):

    net = np.asarray(net, dtype=float)
    conversions = np.asarray(conversions)
    revenue = np.asarray(revenue, dtype=float)

    if net.ndim != 1 or len(net) == 0:
        raise ValueError("Invalid simulation output")

    if not (
        len(net) == len(conversions) == len(revenue)
    ):
        raise ValueError("Simulation array size mismatch")

    if not (
        np.isfinite(net).all()
        and np.isfinite(conversions).all()
        and np.isfinite(revenue).all()
    ):
        raise ValueError("Non-finite simulation result")

    trials = len(net)

    percentiles = np.percentile(
        net,
        [5, 25, 50, 75, 95],
    )

    losses = -net

    var95 = float(
        np.quantile(losses, 0.95, method="higher")
    )

    tail_size = max(
        1,
        math.ceil(0.05 * trials),
    )

    worst_losses = np.sort(losses)[-tail_size:]

    cvar95 = float(
        np.mean(worst_losses)
    )

    mean = float(np.mean(net))

    std = float(np.std(net, ddof=1)) if trials > 1 else 0.0

    standard_error = std / math.sqrt(trials)

    probability_loss = float(
        np.mean(net < 0)
    )

    probability_break_even = float(
        np.mean(net >= 0)
    )

    probability_zero = float(
        np.mean(conversions == 0)
    )

    return {
        "trials": trials,
        "mean_net_contribution_inr": mean,
        "median_net_contribution_inr": float(
            np.median(net)
        ),
        "std_net_contribution_inr": std,
        "minimum_net_contribution_inr": float(net.min()),
        "maximum_net_contribution_inr": float(net.max()),
        "mean_incremental_conversions": float(
            np.mean(conversions)
        ),
        "mean_incremental_revenue_inr": float(
            np.mean(revenue)
        ),
        "probability_of_loss": probability_loss,
        "probability_break_even_or_better": (
            probability_break_even
        ),
        "probability_zero_incremental_conversions": (
            probability_zero
        ),
        "percentiles_inr": {
            key: float(value)
            for key, value in zip(
                ["p05", "p25", "p50", "p75", "p95"],
                percentiles,
            )
        },
        "value_at_risk_95_loss_inr": var95,
        "conditional_value_at_risk_95_loss_inr": cvar95,
        "mean_standard_error_inr": standard_error,
        "monte_carlo_mean_ci95_inr": [
            mean - 1.96 * standard_error,
            mean + 1.96 * standard_error,
        ],
    }


def simulate_campaign(
    selected_actions,
    scenario="expected",
    trials=DEFAULT_TRIALS,
    seed=DEFAULT_SEED,
    shared_uncertainty=False,
    batch_size=1000,
    return_samples=False,
):

    if (
        isinstance(trials, bool)
        or not isinstance(trials, int)
        or not 2 <= trials <= 1000000
    ):
        raise ValueError("Trials must be from 2 to 1,000,000")

    if (
        isinstance(batch_size, bool)
        or not isinstance(batch_size, int)
        or batch_size < 1
    ):
        raise ValueError("Invalid simulation batch size")

    if (
        isinstance(seed, bool)
        or not isinstance(seed, int)
        or seed < 0
    ):
        raise ValueError("Invalid random seed")

    if shared_uncertainty and scenario != "expected":
        raise ValueError(
            "Shared uncertainty is centered on expected response rates"
        )

    data = prepare_risk_inputs(
        selected_actions,
        scenario,
    )

    p = data["probabilities"]

    margins = data["margins"]
    prices = data["prices"]

    total_cost = float(data["costs"].sum())

    rng = np.random.default_rng(seed)

    net = np.empty(trials, dtype=float)

    conversions = np.empty(trials, dtype=np.int64)

    revenue = np.empty(trials, dtype=float)

    if shared_uncertainty:

        multipliers = rng.triangular(
            0.5,
            1.0,
            1.5,
            size=trials,
        )

    else:

        multipliers = None

    effective_batch_size = min(
        batch_size,
        max(1, 1000000 // max(len(p), 1)),
    )

    for start in range(0, trials, effective_batch_size):

        stop = min(
            start + effective_batch_size,
            trials,
        )

        count = stop - start

        if shared_uncertainty:

            adjusted = np.minimum(
                multipliers[start:stop, None]
                * data["base_rates"][None, :],
                data["headrooms"][None, :],
            )

        else:

            adjusted = p[None, :]

        uniforms = rng.random(
            (count, len(p))
        )

        outcomes = uniforms < adjusted

        net[start:stop] = (
            outcomes @ margins - total_cost
        )

        revenue[start:stop] = (
            outcomes @ prices
        )

        conversions[start:stop] = (
            outcomes.sum(axis=1)
        )

    report = summarize_simulation(
        net,
        conversions,
        revenue,
    )

    report.update({
        "risk_model_version": RISK_MODEL_VERSION,
        "scenario": scenario,
        "random_seed": seed,
        "selected_leads": len(p),
        "marketing_cost_inr": total_cost,
        "simulation_method": (
            "shared_triangular_response_uncertainty"
            if shared_uncertainty
            else "independent_bernoulli_responses"
        ),
        "shared_response_multiplier": (
            {
                "distribution": "triangular",
                "minimum": 0.5,
                "mode": 1.0,
                "maximum": 1.5,
            }
            if shared_uncertainty else None
        ),
        "empirically_calibrated_risk": False,
        "outreach_executed": False,
    })

    if not shared_uncertainty:

        theoretical = analytical_risk(
            selected_actions,
            scenario,
        )

        mean_error = abs(
            report["mean_net_contribution_inr"]
            - theoretical["expected_net_contribution_inr"]
        )

        theoretical_se = (
            theoretical["net_contribution_std_inr"]
            / math.sqrt(trials)
        )

        report["analytical_verification"] = {
            "analytical_results": theoretical,
            "absolute_mean_error_inr": mean_error,
            "theoretical_standard_error_inr": (
                theoretical_se
            ),
            "mean_within_five_standard_errors": (
                mean_error <= 5 * theoretical_se + 1e-8
            ),
        }

    else:

        report["analytical_verification"] = None

    if return_samples:

        return report, {
            "net_contribution": net,
            "conversions": conversions,
            "revenue": revenue,
        }

    return report


def break_even_response_multiplier(selected_actions):

    data = prepare_risk_inputs(
        selected_actions,
        "expected",
    )

    rates = data["base_rates"]
    margins = data["margins"]
    headrooms = data["headrooms"]

    cost = float(data["costs"].sum())

    def contribution(multiplier):

        probabilities = np.minimum(
            rates * multiplier,
            headrooms,
        )

        return float(
            probabilities @ margins - cost
        )

    if cost == 0:

        return {
            "break_even_multiplier": 0.0,
            "break_even_possible": True,
            "marketing_cost_inr": 0.0,
        }

    maximum_probabilities = np.where(
        rates > 0,
        headrooms,
        0.0,
    )

    maximum_gross = float(
        maximum_probabilities @ margins
    )

    if maximum_gross < cost:

        return {
            "break_even_multiplier": None,
            "break_even_possible": False,
            "marketing_cost_inr": cost,
        }

    positive = rates > 0

    upper = float(
        np.max(
            headrooms[positive] / rates[positive]
        )
    )

    lower = 0.0

    for _ in range(80):

        midpoint = (lower + upper) / 2

        if contribution(midpoint) >= 0:

            upper = midpoint

        else:

            lower = midpoint

    return {
        "break_even_multiplier": upper,
        "break_even_possible": True,
        "marketing_cost_inr": cost,
        "break_even_response_strength_pct": (
            100.0 * upper
        ),
        "expected_response_net_contribution_inr": (
            contribution(1.0)
        ),
        "break_even_net_contribution_inr": (
            contribution(upper)
        ),
        "method": "monotonic_bisection_with_headroom_caps",
    }
