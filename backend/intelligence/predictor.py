import hashlib
import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .config import (
    MODEL_DIR,
    METRICS_DIR,
    CORE_FEATURES,
)

from .schemas import (
    LeadFeatures,
    PredictionRequest,
    PredictionResponse,
)

from .preprocessing import normalize_features
from .calibration import apply_calibrator


VALIDATION_SCOPE = "source_dataset_held_out_only"

MAX_BATCH_SIZE = 5000

HIGH_PRIORITY_THRESHOLD = 70.0
MEDIUM_PRIORITY_THRESHOLD = 40.0


def sha256_file(path):
    """Calculate SHA-256 checksum of a local file."""

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def read_json(path):
    """Read a UTF-8 JSON file."""

    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )


@lru_cache(maxsize=1)
def load_model():
    """
    Load and verify the trusted model bundle.

    The original training dataset is not required.

    Only trusted project-generated joblib files
    must be loaded.
    """

    metadata = read_json(
        MODEL_DIR / "model_metadata.json"
    )

    calibration = read_json(
        MODEL_DIR / "calibration_metadata.json"
    )

    filename = calibration["bundle_filename"]

    if Path(filename).name != filename:
        raise ValueError(
            "Invalid model bundle filename"
        )

    bundle_path = MODEL_DIR / filename

    if not bundle_path.is_file():
        raise FileNotFoundError(
            f"Model bundle not found: {bundle_path}"
        )

    actual_hash = sha256_file(bundle_path)

    if actual_hash != calibration["bundle_sha256"]:
        raise ValueError(
            "Model bundle integrity check failed"
        )

    if (
        calibration["source_model_sha256"]
        != metadata["model_sha256"]
    ):
        raise ValueError(
            "Model provenance mismatch"
        )

    bundle = joblib.load(bundle_path)

    required_keys = {
        "pipeline",
        "calibration_method",
        "calibrator",
        "model_version",
        "input_features",
    }

    if not required_keys.issubset(bundle):
        raise ValueError(
            "Model bundle is incomplete"
        )

    if (
        bundle["model_version"]
        != metadata["model_version"]
    ):
        raise ValueError(
            "Model version mismatch"
        )

    if (
        list(bundle["input_features"])
        != list(CORE_FEATURES)
    ):
        raise ValueError(
            "Model feature ordering mismatch"
        )

    if (
        bundle["calibration_method"]
        != calibration["selected_calibration_method"]
    ):
        raise ValueError(
            "Calibration method mismatch"
        )

    classes = list(
        bundle["pipeline"].classes_
    )

    if classes != [0, 1]:
        raise ValueError(
            "Unexpected model class ordering"
        )

    return bundle


def priority_from_score(score):
    """
    Convert a priority score into an operational
    business priority category.
    """

    score = float(score)

    if not np.isfinite(score):
        raise ValueError(
            "Priority score must be finite"
        )

    if not 0 <= score <= 100:
        raise ValueError(
            "Priority score must be between 0 and 100"
        )

    if score >= HIGH_PRIORITY_THRESHOLD:
        return "high"

    if score >= MEDIUM_PRIORITY_THRESHOLD:
        return "medium"

    return "low"


def prepare_features(features):
    """
    Validate one lead and normalize its features
    using the existing training-time logic.
    """

    validated = LeadFeatures.model_validate(
        features
    )

    frame = pd.DataFrame(
        [validated.model_dump()],
        columns=CORE_FEATURES,
    )

    return normalize_features(
        frame,
        strict=True,
    )


def get_preprocessor(bundle):
    """
    Find the fitted column transformer without
    assuming its pipeline step name.
    """

    pipeline = bundle["pipeline"]

    for _, step in pipeline.steps:
        if hasattr(step, "transformers_"):
            return step

    raise ValueError(
        "Fitted preprocessing transformer not found"
    )


def get_known_categories(bundle):
    """
    Extract the categories learned during training.

    Returns:
        Mapping of feature name to known values.
    """

    preprocessor = get_preprocessor(bundle)

    known_categories = {}

    for _, transformer, columns in preprocessor.transformers_:

        if isinstance(transformer, str):
            continue

        encoder = None

        if hasattr(transformer, "categories_"):
            encoder = transformer

        elif hasattr(transformer, "steps"):

            for _, step in transformer.steps:
                if hasattr(step, "categories_"):
                    encoder = step
                    break

        if encoder is None:
            continue

        if isinstance(columns, str):
            columns = [columns]

        if isinstance(columns, slice):
            columns = list(CORE_FEATURES)[columns]

        for column, categories in zip(
            columns,
            encoder.categories_,
        ):

            if isinstance(
                column,
                (int, np.integer),
            ):
                column = CORE_FEATURES[int(column)]

            if column in CORE_FEATURES[:2]:

                known_categories[column] = {
                    str(value)
                    for value in categories
                }

    if not all(
        name in known_categories
        for name in CORE_FEATURES[:2]
    ):
        raise ValueError(
            "Could not identify trained categories"
        )

    return known_categories


def has_usable_features(normalized_row):
    """
    Determine whether at least one normalized
    ML input is available.
    """

    numeric_available = any(
        not pd.isna(normalized_row[name])
        for name in CORE_FEATURES[2:]
    )

    categorical_available = any(
        not pd.isna(normalized_row[name])
        and str(normalized_row[name]).lower()
        != "__missing__"
        for name in CORE_FEATURES[:2]
    )

    return (
        numeric_available
        or categorical_available
    )


def feature_warnings(
    normalized_row,
    known_categories,
):
    """Generate transparent model-scope warnings."""

    warnings = [
        "Validated on the X Education source dataset only.",
        "Conversion propensity is not causal marketing uplift.",
        "Website engagement duration uses the seconds assumption.",
    ]

    missing_features = []

    for name in CORE_FEATURES:

        value = normalized_row[name]

        if (
            pd.isna(value)
            or str(value).lower() == "__missing__"
        ):
            missing_features.append(name)

    if missing_features:

        warnings.append(
            "Missing inputs: "
            + ", ".join(missing_features)
        )

    for name, categories in known_categories.items():

        value = str(normalized_row[name])

        if value.lower() == "__missing__":
            continue

        if value not in categories:

            warnings.append(
                f"Unseen categorical input: {name}={value}"
            )

    return warnings


def predict_batch(leads):
    """
    Perform vectorized batch inference.

    Parameters:
        leads:
            List of PredictionRequest-compatible objects.

    Returns:
        List of JSON-compatible prediction dictionaries.

    Output ordering matches input ordering.

    Invalid requests raise an error.

    Heuristic fallback is implemented separately.
    """

    if not isinstance(leads, (list, tuple)):
        raise TypeError(
            "Expected a list of lead requests"
        )

    if len(leads) == 0:
        return []

    if len(leads) > MAX_BATCH_SIZE:

        raise ValueError(
            f"Maximum batch size is {MAX_BATCH_SIZE}"
        )

    requests = [
        PredictionRequest.model_validate(lead)
        for lead in leads
    ]

    lead_ids = [
        request.lead_id
        for request in requests
    ]

    if any(
        not lead_id.strip()
        for lead_id in lead_ids
    ):
        raise ValueError(
            "Lead ID cannot be empty"
        )

    if len(set(lead_ids)) != len(lead_ids):
        raise ValueError(
            "Duplicate lead IDs in prediction batch"
        )

    rows = [
        request.features.model_dump()
        for request in requests
    ]

    X = pd.DataFrame(
        rows,
        columns=CORE_FEATURES,
    )

    X = normalize_features(
        X,
        strict=True,
    )

    for index, row in X.iterrows():

        if not has_usable_features(row):

            raise ValueError(
                f"No usable ML inputs for lead "
                f"{requests[index].lead_id}. "
                "Use cold-start heuristic mode."
            )

    bundle = load_model()

    known_categories = get_known_categories(
        bundle
    )

    raw_probabilities = np.asarray(
        bundle["pipeline"].predict_proba(X)[:, 1],
        dtype=float,
    )

    probabilities = np.asarray(
        apply_calibrator(
            bundle["calibration_method"],
            bundle["calibrator"],
            raw_probabilities,
        ),
        dtype=float,
    )

    if probabilities.shape != (len(requests),):
        raise ValueError(
            "Unexpected prediction output shape"
        )

    if not np.all(
        np.isfinite(probabilities)
    ):
        raise ValueError(
            "Model produced non-finite probabilities"
        )

    if np.any(
        (probabilities < 0)
        | (probabilities > 1)
    ):
        raise ValueError(
            "Model produced invalid probabilities"
        )

    results = []

    for index, request in enumerate(requests):

        probability = float(
            probabilities[index]
        )

        score = probability * 100.0

        response = PredictionResponse(
            lead_id=request.lead_id,
            prediction_mode="predictive_ml",
            conversion_probability=probability,
            priority_score=score,
            priority=priority_from_score(score),
            model_version=bundle["model_version"],
            validation_scope=VALIDATION_SCOPE,
            warnings=feature_warnings(
                X.iloc[index],
                known_categories,
            ),
        )

        results.append(
            response.model_dump(mode="json")
        )

    return results


def predict_lead(features, lead_id=None):
    """
    Perform single-lead inference.

    Supported usage:

    predict_lead({
        "lead_id": "lead-001",
        "features": {...}
    })

    predict_lead(
        {...},
        lead_id="lead-001"
    )
    """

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

    return predict_batch([request])[0]


def get_model_metrics():
    """
    Retrieve actual held-out evaluation metrics
    associated with the deployed model.
    """

    report = read_json(
        METRICS_DIR / "final_test_metrics.json"
    )

    calibration = read_json(
        MODEL_DIR / "calibration_metadata.json"
    )

    if not report.get("final_test_evaluated"):
        raise ValueError(
            "Final model evaluation is incomplete"
        )

    if (
        report["bundle_sha256"]
        != calibration["bundle_sha256"]
    ):
        raise ValueError(
            "Evaluation metrics do not match model bundle"
        )

    bundle = load_model()

    if (
        report["model_version"]
        != bundle["model_version"]
    ):
        raise ValueError(
            "Evaluation model version mismatch"
        )

    return report
