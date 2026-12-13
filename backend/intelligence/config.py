from pathlib import Path

# ============================================================
# GrowthPilot X - Intelligence Engine Configuration
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATASET_PATH = (
    PROJECT_ROOT
    / "datasets"
    / "raw"
    / "Lead Scoring.csv"
)

ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
MODEL_DIR = ARTIFACTS_DIR / "models"
METRICS_DIR = ARTIFACTS_DIR / "metrics"
FIGURES_DIR = ARTIFACTS_DIR / "figures"
PROCESSED_DIR = PROJECT_ROOT / "datasets" / "processed"

RANDOM_STATE = 42
TARGET = "Converted"
MODEL_VERSION = "growthpilot-lead-v1"

EXPECTED_DATASET_SHA256 = (
    "1426dffd94246b8c7f08d1080d9c04115"
    "a0c4b67eadcba1ed9d2fa10d3762802"
)

FEATURE_MAP = {
    "Lead Origin": "lead_origin",
    "Lead Source": "lead_source",
    "TotalVisits": "total_visits",
    "Total Time Spent on Website":
        "total_time_spent_on_website",
    "Page Views Per Visit": "page_views_per_visit",
}

CORE_FEATURES = list(FEATURE_MAP.values())

CATEGORICAL_FEATURES = [
    "lead_origin",
    "lead_source",
]

NUMERICAL_FEATURES = [
    "total_visits",
    "total_time_spent_on_website",
    "page_views_per_visit",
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

MISSING_CATEGORY = "__MISSING__"

TRAIN_FRACTION = 0.70
CALIBRATION_FRACTION = 0.15
TEST_FRACTION = 0.15

for directory in [
    MODEL_DIR,
    METRICS_DIR,
    FIGURES_DIR,
    PROCESSED_DIR,
]:
    directory.mkdir(parents=True, exist_ok=True)
