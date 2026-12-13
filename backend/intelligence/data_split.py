import hashlib
import json

import numpy as np
import pandas as pd

from sklearn.model_selection import train_test_split

from .config import (
    RANDOM_STATE,
    TRAIN_FRACTION,
    CALIBRATION_FRACTION,
    TEST_FRACTION,
    PROCESSED_DIR,
    METRICS_DIR,
)

from .preprocessing import (
    load_dataset,
    create_feature_groups,
)


def create_stratified_split(X, y):

    indices = np.arange(len(y))

    train_idx, remaining_idx = train_test_split(
        indices,
        train_size=TRAIN_FRACTION,
        random_state=RANDOM_STATE,
        stratify=y,
    )

    relative_test_size = (
        TEST_FRACTION
        / (CALIBRATION_FRACTION + TEST_FRACTION)
    )

    calibration_idx, test_idx = train_test_split(
        remaining_idx,
        test_size=relative_test_size,
        random_state=RANDOM_STATE,
        stratify=y.iloc[remaining_idx],
    )

    partitions = {
        "train": np.sort(train_idx),
        "calibration": np.sort(calibration_idx),
        "test": np.sort(test_idx),
    }

    validate_split(partitions, len(y))

    return partitions


def validate_split(partitions, total_rows):

    train = set(partitions["train"])
    calibration = set(partitions["calibration"])
    test = set(partitions["test"])

    assert not train.intersection(calibration)
    assert not train.intersection(test)
    assert not calibration.intersection(test)

    combined = train | calibration | test

    assert combined == set(range(total_rows))

    return True


def partition_summary(y, indices):

    labels = y.iloc[indices]

    return {
        "rows": int(len(labels)),
        "converted": int((labels == 1).sum()),
        "non_converted": int((labels == 0).sum()),
        "conversion_rate": float(labels.mean()),
    }


def main():

    X, y = load_dataset()

    partitions = create_stratified_split(X, y)

    groups = create_feature_groups(X)

    manifest = pd.DataFrame({
        "row_index": np.arange(len(y)),
        "partition": "",
    })

    summaries = {}

    for name, indices in partitions.items():

        manifest.loc[
            indices,
            "partition"
        ] = name

        summaries[name] = partition_summary(
            y,
            indices,
        )

    # Persist only row indices and partition assignments.
    # Do not expose customer identifiers or raw records.

    manifest_path = (
        PROCESSED_DIR / "split_manifest.csv"
    )

    manifest.to_csv(
        manifest_path,
        index=False,
    )

    group_sets = {
        name: set(groups[indices])
        for name, indices in partitions.items()
    }

    overlap = {
        "train_calibration": len(
            group_sets["train"]
            & group_sets["calibration"]
        ),
        "train_test": len(
            group_sets["train"]
            & group_sets["test"]
        ),
        "calibration_test": len(
            group_sets["calibration"]
            & group_sets["test"]
        ),
    }

    report = {
        "protocol": "stratified_customer_level",
        "random_state": RANDOM_STATE,
        "total_rows": int(len(y)),
        "partitions": summaries,
        "row_index_overlap": False,
        "feature_group_overlap": overlap,
        "manifest_sha256": hashlib.sha256(
            manifest_path.read_bytes()
        ).hexdigest(),
    }

    output_path = (
        METRICS_DIR / "split_summary.json"
    )

    output_path.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )

    print("=" * 70)
    print("GROWTHPILOT X - DATASET PARTITIONING")
    print("=" * 70)

    print(json.dumps(report, indent=2))

    print("\nAll dataset rows preserved.")
    print("No row-index overlap between partitions.")
    print("Final test partition reserved.")
    print("DATASET SPLITTING COMPLETED")


if __name__ == "__main__":
    main()
