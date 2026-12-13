import json
import time

from pathlib import Path

import numpy as np

from scipy.optimize import (
    milp,
    Bounds,
    LinearConstraint,
)

from scipy.sparse import csr_matrix

from backend.intelligence.campaign_optimizer import (
    prepare_campaign_candidates,
    evaluate_allocation,
)

from backend.intelligence.campaign_schemas import (
    CampaignConfig,
)

from scripts.export_campaign_optimization import (
    verify_eligibility_snapshot,
)


def main():

    candidates, population = (
        verify_eligibility_snapshot()
    )

    products = json.loads(
        Path(
            "datasets/demo/skillforge_products.json"
        ).read_text(encoding="utf-8-sig")
    )["products"]

    config = CampaignConfig(
        budget_inr=5000.0,
        email_capacity=140,
        phone_capacity=35,
        webinar_capacity=40,
        max_selected_leads=500,
        objective_scenario="expected",
    )

    prepared = prepare_campaign_candidates(
        candidates,
        products,
    )

    rows = [
        row for row in prepared
        if row["scenarios"]["expected"][
            "expected_net_contribution_paise"
        ] > 0
    ]

    n = len(rows)

    objective = np.array([
        row["scenarios"]["expected"][
            "expected_net_contribution_paise"
        ]
        for row in rows
    ], dtype=float)

    matrix = []

    upper = []

    lead_ids = sorted({
        row["lead_id"]
        for row in rows
    })

    for lead_id in lead_ids:

        matrix.append([
            int(row["lead_id"] == lead_id)
            for row in rows
        ])

        upper.append(1)

    matrix.append([
        row["cost_paise"]
        for row in rows
    ])

    upper.append(
        int(config.budget_inr * 100)
    )

    matrix.append([
        int(row["channel"] == "email")
        for row in rows
    ])

    upper.append(config.email_capacity)

    matrix.append([
        int(row["action_id"] == "phone_call")
        for row in rows
    ])

    upper.append(config.phone_capacity)

    matrix.append([
        int(row["action_id"] == "webinar_invite")
        for row in rows
    ])

    upper.append(config.webinar_capacity)

    matrix.append([
        1 for row in rows
    ])

    upper.append(
        config.max_selected_leads
    )

    A = csr_matrix(
        np.asarray(matrix, dtype=float)
    )

    constraint = LinearConstraint(
        A,
        lb=np.full(len(upper), -np.inf),
        ub=np.asarray(upper, dtype=float),
    )

    print("=" * 70)
    print("INDEPENDENT SCIPY HIGHS MILP VALIDATION")
    print("=" * 70)

    print("Variables:", n)
    print("Constraints:", A.shape[0])

    start = time.perf_counter()

    result = milp(
        c=-objective,
        integrality=np.ones(n),
        bounds=Bounds(
            np.zeros(n),
            np.ones(n),
        ),
        constraints=constraint,
        options={
            "time_limit": 60.0,
            "mip_rel_gap": 0.0,
            "presolve": True,
        },
    )

    elapsed = time.perf_counter() - start

    if result.x is None:

        raise RuntimeError(
            str(result.message)
        )

    if not np.allclose(
        result.x,
        np.rint(result.x),
        atol=1e-6,
        rtol=0,
    ):

        raise ValueError(
            "MILP result contains fractional decisions"
        )

    selected = [
        row
        for row, decision in zip(
            rows,
            result.x,
        )
        if decision > 0.5
    ]

    allocation = evaluate_allocation(
        selected,
        config,
        prepared,
    )

    exact_objective = allocation[
        "scenario_results"
    ]["expected"][
        "expected_net_contribution_paise"
    ]

    if abs(
        -result.fun - exact_objective
    ) > 0.5:

        raise ValueError(
            "MILP objective verification failed"
        )

    cp_result = json.loads(
        Path(
            "artifacts/audit/best_cpsat_benchmark_result.json"
        ).read_text(encoding="utf-8")
    )

    cp_objective = cp_result[
        "objective_value_inr"
    ]

    milp_objective = (
        exact_objective / 100
    )

    dual_bound = getattr(
        result,
        "mip_dual_bound",
        None,
    )

    mip_gap = getattr(
        result,
        "mip_gap",
        None,
    )

    report = {
        "solver": "SciPy MILP / HiGHS",
        "solver_status_code": int(result.status),
        "solver_message": str(result.message),
        "optimality_proven": (
            result.status == 0
        ),
        "binary_variables": n,
        "constraints": A.shape[0],
        "objective_value_paise": exact_objective,
        "objective_value_inr": milp_objective,
        "objective_upper_bound_inr": (
            float(-dual_bound / 100)
            if dual_bound is not None
            and np.isfinite(dual_bound)
            else None
        ),
        "mip_gap_pct": (
            float(mip_gap * 100)
            if mip_gap is not None
            and np.isfinite(mip_gap)
            else None
        ),
        "execution_seconds": elapsed,
        "cp_sat_objective_inr": cp_objective,
        "cp_sat_optimality_proven": cp_result[
            "optimality_proven"
        ],
        "objective_difference_inr": (
            milp_objective - cp_objective
        ),
        "objectives_match": (
            exact_objective
            == cp_result["objective_value_paise"]
        ),
        "allocation": allocation,
        "selected_keys": [
            {
                "lead_id": row["lead_id"],
                "action_id": row["action_id"],
            }
            for row in selected
        ],
        "constraints_verified": True,
        "financial_assumption_based": True,
    }

    Path(
        "artifacts/metrics/independent_milp_validation.json"
    ).write_text(
        json.dumps(
            report,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    display_report = {
        key: value
        for key, value in report.items()
        if key not in [
            "selected_keys",
            "allocation",
        ]
    }

    print(
        json.dumps(
            display_report,
            indent=2,
            allow_nan=False,
        )
    )

    print("\nINDEPENDENT MILP VALIDATION COMPLETED")


if __name__ == "__main__":
    main()
