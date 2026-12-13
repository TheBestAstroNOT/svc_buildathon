from pathlib import Path
import hashlib
import json
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

# ============================================================
# GROWTHPILOT X
# Module: Comprehensive Dataset Audit
# Author: Ankush GM
# ============================================================

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "datasets" / "raw"
OUTPUT = ROOT / "artifacts" / "audit"

CSV_PATH = RAW / "Lead Scoring.csv"
DICTIONARY_PATH = RAW / "Leads Data Dictionary.xlsx"

TARGET = "Converted"

IDENTIFIERS = [
    "Prospect ID",
    "Lead Number",
]

CORE_FEATURES = [
    "Lead Origin",
    "Lead Source",
    "TotalVisits",
    "Total Time Spent on Website",
    "Page Views Per Visit",
]

EXTENDED_FEATURES = [
    "Specialization",
    "How did you hear about X Education",
    "What matters most to you in choosing a course",
    "A free copy of Mastering The Interview",
]

QUARANTINED_FEATURES = [
    "Last Activity",
    "Last Notable Activity",
    "Tags",
    "Lead Quality",
    "Lead Profile",
    "Asymmetrique Activity Index",
    "Asymmetrique Profile Index",
    "Asymmetrique Activity Score",
    "Asymmetrique Profile Score",
]

BUSINESS_FEATURES = [
    "Do Not Email",
    "Do Not Call",
]

PLACEHOLDERS = {
    "",
    "select",
    "select specialization",
    "unknown",
    "not specified",
    "not applicable",
    "n/a",
    "na",
    "null",
    "none",
    "nan",
}

OUTPUT.mkdir(parents=True, exist_ok=True)


def save_json(filename, data):
    with open(OUTPUT / filename, "w", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )


def sha256_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_placeholders(frame):
    result = frame.copy()

    for col in result.columns:
        if not pd.api.types.is_numeric_dtype(result[col]):
            values = result[col].astype("string").str.strip()
            mask = values.str.lower().isin(PLACEHOLDERS)
            result[col] = values.mask(mask)

    return result


def classify_feature(col, unique, dominant):
    if col == TARGET:
        return "TARGET", "Binary conversion outcome"

    if col in IDENTIFIERS:
        return "EXCLUDE", "Unique identifier"

    if col in BUSINESS_FEATURES:
        return "BUSINESS_LOGIC", "Contact eligibility and preference"

    if col in QUARANTINED_FEATURES:
        return "QUARANTINE", "Uncertain timing or existing sales annotation"

    if unique <= 1:
        return "EXCLUDE", "Constant or entirely missing"

    if dominant >= 0.99:
        return "EXCLUDE", "Near-constant feature"

    if col in CORE_FEATURES:
        return "CORE_CANDIDATE", "Acquisition or behavioral feature"

    if col in EXTENDED_FEATURES:
        return "EXTENDED_CANDIDATE", "Requires availability verification"

    return "EXCLUDE_INITIAL", "Not required in conservative model"


def duplicate_feature_analysis(frame, features):
    subset = frame[features + [TARGET]].copy()

    # Exact feature patterns after placeholder normalization.
    # Do not remove different customers merely because their
    # available feature values happen to be identical.
    group_sizes = subset.groupby(
        features,
        dropna=False,
        observed=True,
    ).size()

    group_labels = subset.groupby(
        features,
        dropna=False,
        observed=True,
    )[TARGET].nunique()

    duplicate_groups = group_sizes[group_sizes > 1]
    conflicting_groups = group_labels[group_labels > 1]

    return {
        "features": features,
        "total_rows": int(len(subset)),
        "unique_feature_patterns": int(len(group_sizes)),
        "duplicate_feature_groups": int(len(duplicate_groups)),
        "rows_in_duplicate_feature_groups": int(
            duplicate_groups.sum()
        ),
        "duplicate_feature_rows_beyond_first": int(
            subset.duplicated(subset=features).sum()
        ),
        "conflicting_label_groups": int(len(conflicting_groups)),
        "rows_in_conflicting_groups": int(
            group_sizes.loc[conflicting_groups.index].sum()
        ),
    }


def main():

    print("=" * 80)
    print("GROWTHPILOT X - COMPREHENSIVE DATASET AUDIT")
    print("=" * 80)

    if not CSV_PATH.is_file():
        raise FileNotFoundError(CSV_PATH)

    if not DICTIONARY_PATH.is_file():
        raise FileNotFoundError(DICTIONARY_PATH)

    raw = pd.read_csv(CSV_PATH, low_memory=False)

    required = CORE_FEATURES + IDENTIFIERS + [TARGET]
    absent = [col for col in required if col not in raw.columns]

    if absent:
        raise ValueError(f"Required columns missing: {absent}")

    if raw[TARGET].isna().any():
        raise ValueError("Target contains missing values")

    if set(raw[TARGET].unique()) != {0, 1}:
        raise ValueError("Target must contain binary labels 0 and 1")

    clean = normalize_placeholders(raw)

    n_rows, n_cols = raw.shape

    # --------------------------------------------------------
    # 1. Dataset metadata
    # --------------------------------------------------------

    metadata = {
        "project": "GrowthPilot X",
        "dataset": "X Education Lead Scoring",
        "filename": CSV_PATH.name,
        "rows": int(n_rows),
        "columns": int(n_cols),
        "target": TARGET,
        "file_size_bytes": CSV_PATH.stat().st_size,
        "sha256": sha256_file(CSV_PATH),
        "dictionary_sha256": sha256_file(DICTIONARY_PATH),
        "audit_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
        "pandas_version": pd.__version__,
        "numpy_version": np.__version__,
    }

    save_json("dataset_summary.json", metadata)

    print("\n[1] DATASET METADATA")
    print("Rows:", n_rows)
    print("Columns:", n_cols)
    print("SHA256:", metadata["sha256"])

    # --------------------------------------------------------
    # 2. Target distribution
    # --------------------------------------------------------

    counts = raw[TARGET].value_counts().sort_index()

    target_report = {
        "non_converted": int(counts.loc[0]),
        "converted": int(counts.loc[1]),
        "non_converted_percentage": float(
            counts.loc[0] / n_rows * 100
        ),
        "converted_percentage": float(
            counts.loc[1] / n_rows * 100
        ),
        "negative_positive_ratio": float(
            counts.loc[0] / counts.loc[1]
        ),
        "majority_class_baseline_accuracy": float(
            counts.max() / n_rows
        ),
    }

    save_json("target_distribution.json", target_report)

    print("\n[2] TARGET DISTRIBUTION")
    print(json.dumps(target_report, indent=2))

    # --------------------------------------------------------
    # 3. Column audit
    # --------------------------------------------------------

    audit_rows = []

    for col in raw.columns:

        unique = int(clean[col].nunique(dropna=True))

        distribution = clean[col].value_counts(
            normalize=True,
            dropna=False,
        )

        dominant = (
            float(distribution.iloc[0])
            if not distribution.empty
            else 1.0
        )

        raw_missing = int(raw[col].isna().sum())
        effective_missing = int(clean[col].isna().sum())

        category, reason = classify_feature(
            col, unique, dominant
        )

        audit_rows.append({
            "feature": col,
            "dtype": str(raw[col].dtype),
            "unique_non_null": unique,
            "raw_missing": raw_missing,
            "placeholder_missing": (
                effective_missing - raw_missing
            ),
            "effective_missing": effective_missing,
            "effective_missing_pct": round(
                effective_missing / n_rows * 100, 4
            ),
            "dominant_value_pct": round(
                dominant * 100, 4
            ),
            "feature_category": category,
            "reason": reason,
        })

    audit = pd.DataFrame(audit_rows)

    audit.to_csv(
        OUTPUT / "column_audit.csv",
        index=False,
    )

    audit.sort_values(
        "effective_missing_pct",
        ascending=False,
    ).to_csv(
        OUTPUT / "missing_values.csv",
        index=False,
    )

    audit.loc[
        audit["placeholder_missing"] > 0
    ].to_csv(
        OUTPUT / "placeholder_analysis.csv",
        index=False,
    )

    print("\n[3] FEATURE CLASSIFICATION")

    print(
        audit[
            ["feature", "feature_category",
             "effective_missing_pct"]
        ].to_string(index=False)
    )

    # --------------------------------------------------------
    # 4. Numerical feature audit
    # --------------------------------------------------------

    numerical_rows = []

    for col in clean.select_dtypes(include="number").columns:

        if col in IDENTIFIERS or col == TARGET:
            continue

        series = clean[col].dropna()

        finite = series[
            np.isfinite(series.to_numpy(dtype=float))
        ]

        q1 = finite.quantile(0.25)
        q3 = finite.quantile(0.75)
        iqr = q3 - q1

        outliers = (
            (finite < q1 - 1.5 * iqr)
            | (finite > q3 + 1.5 * iqr)
        )

        numerical_rows.append({
            "feature": col,
            "minimum": finite.min(),
            "maximum": finite.max(),
            "mean": finite.mean(),
            "median": finite.median(),
            "std": finite.std(),
            "q1": q1,
            "q3": q3,
            "negative_values": int((finite < 0).sum()),
            "zero_values": int((finite == 0).sum()),
            "infinite_values": int(len(series) - len(finite)),
            "iqr_outliers": int(outliers.sum()),
        })

    numerical = pd.DataFrame(numerical_rows)

    numerical.to_csv(
        OUTPUT / "numerical_summary.csv",
        index=False,
    )

    print("\n[4] NUMERICAL FEATURE AUDIT")
    print(numerical.to_string(index=False))

    # --------------------------------------------------------
    # 5. Categorical feature audit
    # --------------------------------------------------------

    category_rows = []

    for col in clean.columns:

        if col in IDENTIFIERS or col == TARGET:
            continue

        if pd.api.types.is_numeric_dtype(clean[col]):
            continue

        frequencies = clean[col].value_counts(dropna=False)

        for value, count in frequencies.items():

            category_rows.append({
                "feature": col,
                "category": (
                    "<MISSING>" if pd.isna(value)
                    else str(value)
                ),
                "count": int(count),
                "percentage": round(
                    count / n_rows * 100, 4
                ),
            })

    pd.DataFrame(category_rows).to_csv(
        OUTPUT / "categorical_summary.csv",
        index=False,
    )

    # --------------------------------------------------------
    # 6. Duplicate and conflicting label audit
    # --------------------------------------------------------

    duplicate_report = {
        "exact_duplicate_rows": int(
            raw.duplicated().sum()
        ),
        "prospect_id_duplicates": int(
            raw["Prospect ID"].duplicated().sum()
        ),
        "lead_number_duplicates": int(
            raw["Lead Number"].duplicated().sum()
        ),
        "core_feature_patterns": duplicate_feature_analysis(
            clean, CORE_FEATURES
        ),
        "extended_feature_patterns": duplicate_feature_analysis(
            clean, CORE_FEATURES + [
                col for col in EXTENDED_FEATURES
                if col in clean.columns
            ]
        ),
    }

    save_json(
        "duplicate_analysis.json",
        duplicate_report,
    )

    print("\n[5] DUPLICATE FEATURE ANALYSIS")
    print(json.dumps(duplicate_report, indent=2))

    # --------------------------------------------------------
    # 7. Leakage and feature availability audit
    # --------------------------------------------------------

    audit.loc[
        audit["feature_category"] == "QUARANTINE"
    ].to_csv(
        OUTPUT / "leakage_candidates.csv",
        index=False,
    )

    audit[
        ["feature", "feature_category", "reason"]
    ].to_csv(
        OUTPUT / "feature_availability.csv",
        index=False,
    )

    # --------------------------------------------------------
    # 8. Data dictionary
    # --------------------------------------------------------

    with pd.ExcelFile(
        DICTIONARY_PATH,
        engine="openpyxl",
    ) as workbook:

        for i, sheet in enumerate(workbook.sheet_names):

            dictionary = pd.read_excel(
                workbook,
                sheet_name=sheet,
                header=None,
            )

            dictionary.to_csv(
                OUTPUT / f"data_dictionary_sheet_{i + 1}.csv",
                index=False,
                header=False,
            )

    # --------------------------------------------------------
    # 9. Provisional feature contract
    # --------------------------------------------------------

    feature_contract = {
        "contract_version": "0.1.0",
        "status": "provisional",
        "domain": "online_education",
        "target": TARGET,
        "core_model_features": CORE_FEATURES,
        "extended_candidate_features": EXTENDED_FEATURES,
        "quarantined_features": QUARANTINED_FEATURES,
        "business_logic_features": BUSINESS_FEATURES,
        "prediction_time_limitation": (
            "Dataset does not establish timestamps proving "
            "all behavioral features precede conversion."
        ),
    }

    save_json(
        "provisional_feature_contract.json",
        feature_contract,
    )

    # --------------------------------------------------------
    # 10. Consolidated audit report
    # --------------------------------------------------------

    report = [
        "GROWTHPILOT X - DATASET AUDIT REPORT",
        "=" * 80,
        "",
        json.dumps(metadata, indent=2),
        "",
        "TARGET DISTRIBUTION",
        json.dumps(target_report, indent=2),
        "",
        "DUPLICATE ANALYSIS",
        json.dumps(duplicate_report, indent=2),
        "",
        "FEATURE AUDIT",
        audit.to_string(index=False),
        "",
        "NUMERICAL AUDIT",
        numerical.to_string(index=False),
        "",
        "LIMITATIONS",
        "Feature timing is not independently established.",
        "Identical feature patterns are not proof of duplicate customers.",
        "IQR outliers are flagged, not automatically removed.",
        "No training or test-set model selection performed.",
        "Raw dataset remains unchanged.",
    ]

    (OUTPUT / "dataset_audit_report.txt").write_text(
        "\n".join(report),
        encoding="utf-8",
    )

    assert sha256_file(CSV_PATH) == metadata["sha256"]

    print("\n[6] GENERATED AUDIT FILES")

    for file in sorted(OUTPUT.iterdir()):
        if file.is_file():
            print(f"  {file.name}")

    print("\nRAW DATASET INTEGRITY: VERIFIED")
    print("COMPREHENSIVE DATASET AUDIT COMPLETED")
    print("=" * 80)


if __name__ == "__main__":
    main()
