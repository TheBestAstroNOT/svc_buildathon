import json

import numpy as np
import pandas as pd

from catboost import Pool
from scipy.special import expit

from .config import (
    CORE_FEATURES,
    METRICS_DIR,
)

from .schemas import (
    LeadFeatures,
    PredictionRequest,
)

from .preprocessing import normalize_features

from .predictor import (
    load_model,
    get_preprocessor,
    has_usable_features,
    predict_batch,
)

from .calibration import apply_calibrator


OUTPUT_SCALE = "log_odds"

MAX_EXPLANATION_BATCH = 500

ADDITIVITY_TOLERANCE = 1e-6


def get_transformed_feature_mapping(bundle):
    """Map each transformed feature to its original input."""

    preprocessor = get_preprocessor(bundle)

    transformed_names = [
        str(name)
        for name in preprocessor.get_feature_names_out()
    ]

    mapping = []

    for transformed_name in transformed_names:

        name = transformed_name.split("__", 1)[-1]

        matches = []

        for original in CORE_FEATURES:

            if (
                name == original
                or name.startswith(original + "_")
                or name == "missingindicator_" + original
            ):
                matches.append(original)

        if len(matches) != 1:
            raise ValueError(
                "Ambiguous or unknown transformed feature: "
                + transformed_name
            )

        mapping.append(matches[0])

    if set(mapping) != set(CORE_FEATURES):
        raise ValueError(
            "Original feature mapping is incomplete"
        )

    return transformed_names, mapping


def aggregate_shap_values(shap_values, mapping):
    """Group encoded-feature contributions by original feature."""

    values = np.asarray(shap_values, dtype=float)

    if values.ndim != 2:
        raise ValueError(
            "SHAP contributions must be two-dimensional"
        )

    if values.shape[1] != len(mapping):
        raise ValueError(
            "SHAP contribution width does not match mapping"
        )

    if not np.all(np.isfinite(values)):
        raise ValueError(
            "Non-finite SHAP contributions"
        )

    grouped = np.zeros(
        (values.shape[0], len(CORE_FEATURES)),
        dtype=float,
    )

    original_positions = {
        name: index
        for index, name in enumerate(CORE_FEATURES)
    }

    for column_index, original in enumerate(mapping):

        if original not in original_positions:
            raise ValueError(
                "Unknown original feature: " + original
            )

        target = original_positions[original]

        grouped[:, target] += values[:, column_index]

    if not np.allclose(
        grouped.sum(axis=1),
        values.sum(axis=1),
        atol=ADDITIVITY_TOLERANCE,
        rtol=0,
    ):
        raise ValueError(
            "Feature aggregation violated SHAP additivity"
        )

    return grouped


def compute_shap(X, bundle=None):
    """Compute native TreeSHAP and verify model reconstruction."""

    if bundle is None:
        bundle = load_model()

    if len(X) == 0:
        raise ValueError(
            "Cannot explain an empty dataset"
        )

    X = normalize_features(
        X,
        strict=True,
    )

    pipeline = bundle["pipeline"]

    preprocessor = get_preprocessor(bundle)

    model = pipeline.steps[-1][1]

    Xt = preprocessor.transform(X)

    transformed_names, mapping = (
        get_transformed_feature_mapping(bundle)
    )

    if Xt.shape[1] != len(transformed_names):
        raise ValueError(
            "Transformed feature width mismatch"
        )

    pool = Pool(Xt)

    native_shap = np.asarray(
        model.get_feature_importance(
            pool,
            type="ShapValues",
        ),
        dtype=float,
    )

    expected_shape = (
        len(X),
        len(transformed_names) + 1,
    )

    if native_shap.shape != expected_shape:
        raise ValueError(
            f"Unexpected native SHAP shape: {native_shap.shape}"
        )

    if not np.all(np.isfinite(native_shap)):
        raise ValueError(
            "Native SHAP contains non-finite values"
        )

    transformed_contributions = native_shap[:, :-1]

    base_values = native_shap[:, -1]

    raw_margin = np.asarray(
        model.predict(
            Xt,
            prediction_type="RawFormulaVal",
        ),
        dtype=float,
    ).reshape(-1)

    reconstructed_margin = (
        base_values
        + transformed_contributions.sum(axis=1)
    )

    additivity_errors = np.abs(
        reconstructed_margin - raw_margin
    )

    if np.any(
        additivity_errors > ADDITIVITY_TOLERANCE
    ):
        raise ValueError(
            "Native SHAP failed raw-margin reconstruction"
        )

    raw_probabilities = np.asarray(
        pipeline.predict_proba(X)[:, 1],
        dtype=float,
    )

    reconstructed_probabilities = expit(
        reconstructed_margin
    )

    probability_errors = np.abs(
        reconstructed_probabilities - raw_probabilities
    )

    if np.any(
        probability_errors > ADDITIVITY_TOLERANCE
    ):
        raise ValueError(
            "SHAP probability reconstruction failed"
        )

    grouped = aggregate_shap_values(
        transformed_contributions,
        mapping,
    )

    grouped_margin = (
        base_values + grouped.sum(axis=1)
    )

    if not np.allclose(
        grouped_margin,
        raw_margin,
        atol=ADDITIVITY_TOLERANCE,
        rtol=0,
    ):
        raise ValueError(
            "Grouped SHAP failed additivity verification"
        )

    final_probabilities = apply_calibrator(
        bundle["calibration_method"],
        bundle["calibrator"],
        raw_probabilities,
    )

    return {
        "transformed_feature_names": transformed_names,
        "feature_mapping": mapping,
        "transformed_contributions": transformed_contributions,
        "grouped_contributions": grouped,
        "base_values": base_values,
        "raw_model_output": raw_margin,
        "raw_probabilities": raw_probabilities,
        "conversion_probabilities": final_probabilities,
        "additivity_errors": additivity_errors,
        "probability_errors": probability_errors,
    }


def contribution_direction(value):

    value = float(value)

    if value > 1e-12:
        return "positive"

    if value < -1e-12:
        return "negative"

    return "neutral"


def explain_batch(leads):
    """Explain a batch of PredictionRequest-compatible leads."""

    if not isinstance(leads, (list, tuple)):
        raise TypeError(
            "Expected a list of lead requests"
        )

    if not leads:
        return []

    if len(leads) > MAX_EXPLANATION_BATCH:
        raise ValueError(
            f"Maximum explanation batch is {MAX_EXPLANATION_BATCH}"
        )

    requests = [
        PredictionRequest.model_validate(lead)
        for lead in leads
    ]

    predictions = predict_batch(requests)

    original_rows = [
        request.features.model_dump()
        for request in requests
    ]

    X = pd.DataFrame(
        original_rows,
        columns=CORE_FEATURES,
    )

    normalized = normalize_features(
        X,
        strict=True,
    )

    for _, row in normalized.iterrows():

        if not has_usable_features(row):
            raise ValueError(
                "Cannot explain a lead without usable ML inputs"
            )

    bundle = load_model()

    explanation = compute_shap(
        normalized,
        bundle,
    )

    output = []

    for index, request in enumerate(requests):

        prediction = predictions[index]

        probability = float(
            explanation["conversion_probabilities"][index]
        )

        if not np.isclose(
            probability,
            prediction["conversion_probability"],
            atol=ADDITIVITY_TOLERANCE,
            rtol=0,
        ):
            raise ValueError(
                "Prediction and explanation disagree"
            )

        contributions = []

        for feature_index, feature in enumerate(CORE_FEATURES):

            contribution = float(
                explanation["grouped_contributions"][
                    index,
                    feature_index,
                ]
            )

            normalized_value = normalized.iloc[index][feature]

            if (
                pd.isna(normalized_value)
                or str(normalized_value).lower() == "__missing__"
            ):
                normalized_value = None

            elif isinstance(normalized_value, np.generic):
                normalized_value = normalized_value.item()

            contributions.append({
                "feature": feature,
                "value": original_rows[index][feature],
                "normalized_value": normalized_value,
                "contribution": contribution,
                "direction": contribution_direction(
                    contribution
                ),
            })

        ranked = sorted(
            contributions,
            key=lambda item: abs(item["contribution"]),
            reverse=True,
        )

        result = {
            "lead_id": request.lead_id,
            "model_version": bundle["model_version"],
            "prediction_mode": "predictive_ml",
            "method": "catboost_native_treeshap",
            "output_scale": OUTPUT_SCALE,
            "aggregation": "sum_by_original_feature",
            "calibration_method": bundle["calibration_method"],
            "base_value": float(
                explanation["base_values"][index]
            ),
            "raw_model_output": float(
                explanation["raw_model_output"][index]
            ),
            "raw_probability": float(
                explanation["raw_probabilities"][index]
            ),
            "conversion_probability": probability,
            "priority_score": prediction["priority_score"],
            "priority": prediction["priority"],
            "contributions": contributions,
            "ranked_contributions": ranked,
            "additivity_error": float(
                explanation["additivity_errors"][index]
            ),
            "probability_reconstruction_error": float(
                explanation["probability_errors"][index]
            ),
            "additivity_verified": True,
            "validation_scope": prediction["validation_scope"],
            "warnings": prediction["warnings"] + [
                "SHAP values explain model log-odds, not percentage-point probability changes.",
                "SHAP contributions are not causal effects.",
            ],
        }

        output.append(result)

    return output


def explain_prediction(features, lead_id=None):
    """Explain one individual lead."""

    if isinstance(features, PredictionRequest):

        request = features

    elif lead_id is None:

        request = PredictionRequest.model_validate(
            features
        )

    else:

        request = PredictionRequest(
            lead_id=lead_id,
            features=LeadFeatures.model_validate(
                features
            ),
        )

    return explain_batch([request])[0]


def compute_global_importance(
    X,
    sample_scope="unspecified",
):
    """Calculate grouped global SHAP importance."""

    bundle = load_model()

    result = compute_shap(
        X,
        bundle,
    )

    values = result["grouped_contributions"]

    mean_absolute = np.mean(
        np.abs(values),
        axis=0,
    )

    mean_signed = np.mean(
        values,
        axis=0,
    )

    standard_deviation = np.std(
        values,
        axis=0,
    )

    total_importance = float(
        mean_absolute.sum()
    )

    importance = []

    for index, name in enumerate(CORE_FEATURES):

        share = (
            float(mean_absolute[index])
            / total_importance
            * 100.0
            if total_importance > 0
            else 0.0
        )

        importance.append({
            "feature": name,
            "mean_absolute_shap": float(
                mean_absolute[index]
            ),
            "mean_signed_shap": float(
                mean_signed[index]
            ),
            "standard_deviation": float(
                standard_deviation[index]
            ),
            "importance_share_pct": share,
            "positive_contribution_pct": float(
                np.mean(values[:, index] > 1e-12)
                * 100.0
            ),
            "negative_contribution_pct": float(
                np.mean(values[:, index] < -1e-12)
                * 100.0
            ),
        })

    importance.sort(
        key=lambda item: item["mean_absolute_shap"],
        reverse=True,
    )

    for rank, item in enumerate(
        importance,
        start=1,
    ):
        item["rank"] = rank

    transformed_importance = []

    for index, name in enumerate(
        result["transformed_feature_names"]
    ):

        transformed_importance.append({
            "transformed_feature": name,
            "original_feature": result["feature_mapping"][index],
            "mean_absolute_shap": float(
                np.mean(
                    np.abs(
                        result["transformed_contributions"][:, index]
                    )
                )
            ),
        })

    transformed_importance.sort(
        key=lambda item: item["mean_absolute_shap"],
        reverse=True,
    )

    return {
        "model_version": bundle["model_version"],
        "method": "catboost_native_treeshap",
        "output_scale": OUTPUT_SCALE,
        "sample_scope": sample_scope,
        "sample_rows": int(len(X)),
        "original_feature_count": len(CORE_FEATURES),
        "transformed_feature_count": len(
            result["transformed_feature_names"]
        ),
        "aggregation": "mean_absolute_of_grouped_shap_values",
        "importance": importance,
        "transformed_importance": transformed_importance,
        "mean_base_value": float(
            np.mean(result["base_values"])
        ),
        "max_additivity_error": float(
            np.max(result["additivity_errors"])
        ),
        "max_probability_reconstruction_error": float(
            np.max(result["probability_errors"])
        ),
        "additivity_verified": True,
        "limitations": [
            "Importance describes model behavior on the selected sample.",
            "Importance shares are normalized grouped SHAP magnitudes.",
            "Grouped importance may differ from summed absolute encoded-feature importance.",
            "SHAP does not establish causality.",
            "External business validation is unavailable.",
        ],
    }


def get_global_importance():

    path = METRICS_DIR / "global_shap_importance.json"

    report = json.loads(
        path.read_text(encoding="utf-8-sig")
    )

    bundle = load_model()

    if report["model_version"] != bundle["model_version"]:
        raise ValueError(
            "Global SHAP model version mismatch"
        )

    if report.get("additivity_verified") is not True:
        raise ValueError(
            "Global SHAP verification incomplete"
        )

    return report
