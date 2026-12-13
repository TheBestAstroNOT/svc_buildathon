from pathlib import Path
import hashlib

import numpy as np
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from .config import (
    DATASET_PATH,
    EXPECTED_DATASET_SHA256,
    FEATURE_MAP,
    CORE_FEATURES,
    CATEGORICAL_FEATURES,
    NUMERICAL_FEATURES,
    PLACEHOLDERS,
    MISSING_CATEGORY,
    TARGET,
)


def verify_dataset_integrity(path=DATASET_PATH):
    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(path)

    actual_hash = hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

    if actual_hash != EXPECTED_DATASET_SHA256:
        raise ValueError(
            "Dataset SHA256 mismatch. "
            "The source dataset differs from the audited version."
        )

    return actual_hash


def normalize_features(frame, strict=True):

    frame = frame.copy()

    missing_columns = [
        col for col in CORE_FEATURES
        if col not in frame.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Required feature columns missing: {missing_columns}"
        )

    result = frame[CORE_FEATURES].copy()

    # Categorical normalization
    for col in CATEGORICAL_FEATURES:

        values = (
            result[col]
            .astype("string")
            .str.strip()
            .str.lower()
        )

        values = values.mask(
            values.isin(
                PLACEHOLDERS | {MISSING_CATEGORY.lower()}
            )
        )

        result[col] = (
            values
            .fillna(MISSING_CATEGORY)
            .astype(str)
        )

    # Numerical validation
    for col in NUMERICAL_FEATURES:

        original = result[col]

        numeric = pd.to_numeric(
            original,
            errors="coerce",
        ).astype(float)

        malformed = (
            original.notna()
            & numeric.isna()
        )

        invalid_range = (
            numeric.notna()
            & (
                ~np.isfinite(numeric)
                | (numeric < 0)
            )
        )

        invalid = malformed | invalid_range

        if strict and invalid.any():
            raise ValueError(
                f"{col}: {int(invalid.sum())} "
                "invalid numerical values"
            )

        result[col] = numeric.mask(invalid)

    return result


def load_dataset(path=DATASET_PATH):

    verify_dataset_integrity(path)

    raw = pd.read_csv(
        path,
        low_memory=False,
    )

    required = list(FEATURE_MAP.keys()) + [TARGET]

    missing = [
        col for col in required
        if col not in raw.columns
    ]

    if missing:
        raise ValueError(
            f"Missing dataset columns: {missing}"
        )

    if raw[TARGET].isna().any():
        raise ValueError("Missing target labels")

    if set(raw[TARGET].unique()) != {0, 1}:
        raise ValueError(
            "Expected binary target labels 0 and 1"
        )

    X = (
        raw[list(FEATURE_MAP.keys())]
        .rename(columns=FEATURE_MAP)
    )

    X = normalize_features(X, strict=True)

    y = raw[TARGET].astype(int)

    return X, y


def build_preprocessor(scale_numeric=True):

    numeric_steps = [
        (
            "imputer",
            SimpleImputer(
                strategy="median",
                add_indicator=True,
                keep_empty_features=True,
            ),
        )
    ]

    if scale_numeric:
        numeric_steps.append(
            ("scaler", StandardScaler())
        )

    numeric_pipeline = Pipeline(
        steps=numeric_steps
    )

    categorical_pipeline = Pipeline(
        steps=[
            (
                "encoder",
                OneHotEncoder(
                    handle_unknown="ignore",
                    sparse_output=False,
                ),
            )
        ]
    )

    return ColumnTransformer(
        transformers=[
            (
                "numeric",
                numeric_pipeline,
                NUMERICAL_FEATURES,
            ),
            (
                "categorical",
                categorical_pipeline,
                CATEGORICAL_FEATURES,
            ),
        ],
        remainder="drop",
        verbose_feature_names_out=True,
    )


def create_feature_groups(X):

    normalized = normalize_features(
        X,
        strict=True,
    )

    # Hash identical normalized feature vectors.
    # These groups support a stricter robustness evaluation.

    return pd.util.hash_pandas_object(
        normalized,
        index=False,
    ).to_numpy()


def prepare_catboost_frame(X):

    # CatBoost handles categorical strings natively.
    # Numeric missing values remain NaN.

    return normalize_features(
        X,
        strict=True,
    )
