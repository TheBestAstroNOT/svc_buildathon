from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from lightgbm import LGBMClassifier
from catboost import CatBoostClassifier
from xgboost import XGBClassifier

from .config import RANDOM_STATE
from .preprocessing import build_preprocessor


CANDIDATES = [

    {
        "name": "dummy_prior",
        "family": "Dummy",
        "params": {},
    },

    {
        "name": "logistic_c01",
        "family": "LogisticRegression",
        "params": {"C": 0.1},
    },

    {
        "name": "logistic_c1",
        "family": "LogisticRegression",
        "params": {"C": 1.0},
    },

    {
        "name": "logistic_c10",
        "family": "LogisticRegression",
        "params": {"C": 10.0},
    },

    {
        "name": "lightgbm_regularized",
        "family": "LightGBM",
        "params": {
            "n_estimators": 200,
            "learning_rate": 0.05,
            "num_leaves": 15,
            "max_depth": 5,
            "min_child_samples": 30,
            "reg_lambda": 2.0,
        },
    },

    {
        "name": "lightgbm_extended",
        "family": "LightGBM",
        "params": {
            "n_estimators": 350,
            "learning_rate": 0.04,
            "num_leaves": 31,
            "max_depth": 7,
            "min_child_samples": 25,
            "reg_lambda": 3.0,
        },
    },

    {
        "name": "catboost_depth4",
        "family": "CatBoost",
        "params": {
            "iterations": 300,
            "depth": 4,
            "learning_rate": 0.05,
            "l2_leaf_reg": 5.0,
        },
    },

    {
        "name": "catboost_depth6",
        "family": "CatBoost",
        "params": {
            "iterations": 400,
            "depth": 6,
            "learning_rate": 0.04,
            "l2_leaf_reg": 8.0,
        },
    },

    {
        "name": "xgboost_depth3",
        "family": "XGBoost",
        "params": {
            "n_estimators": 250,
            "max_depth": 3,
            "learning_rate": 0.05,
            "min_child_weight": 5,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "reg_lambda": 3.0,
        },
    },

    {
        "name": "xgboost_depth5",
        "family": "XGBoost",
        "params": {
            "n_estimators": 350,
            "max_depth": 5,
            "learning_rate": 0.04,
            "min_child_weight": 8,
            "subsample": 0.85,
            "colsample_bytree": 0.85,
            "reg_lambda": 5.0,
        },
    },
]


def build_model(candidate):

    family = candidate["family"]
    params = candidate["params"].copy()

    scale_numeric = (
        family == "LogisticRegression"
    )

    preprocessor = build_preprocessor(
        scale_numeric=scale_numeric
    )

    if family == "Dummy":

        estimator = DummyClassifier(
            strategy="prior",
            random_state=RANDOM_STATE,
        )

    elif family == "LogisticRegression":

        estimator = LogisticRegression(
            max_iter=2000,
            solver="lbfgs",
            random_state=RANDOM_STATE,
            **params,
        )

    elif family == "LightGBM":

        estimator = LGBMClassifier(
            objective="binary",
            random_state=RANDOM_STATE,
            n_jobs=4,
            verbosity=-1,
            **params,
        )

    elif family == "CatBoost":

        estimator = CatBoostClassifier(
            loss_function="Logloss",
            random_seed=RANDOM_STATE,
            thread_count=4,
            task_type="CPU",
            verbose=False,
            allow_writing_files=False,
            **params,
        )

    elif family == "XGBoost":

        estimator = XGBClassifier(
            objective="binary:logistic",
            eval_metric="logloss",
            tree_method="hist",
            random_state=RANDOM_STATE,
            n_jobs=4,
            device="cpu",
            **params,
        )

    else:

        raise ValueError(
            f"Unsupported model family: {family}"
        )

    return Pipeline([
        ("preprocessor", preprocessor),
        ("estimator", estimator),
    ])
