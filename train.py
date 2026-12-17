"""Corrected retraining run for RetainAI.

The archived evaluation in ``models/metrics.json`` came from the notebook run,
where the one-hot encoder and the standard scaler were fitted on the whole
dataset before the train/test split, and the cross-validation loop was not
resampled. This script repeats the same cleaning, the same split, the same
three models and the same hyper-parameters, but fits every preprocessing step
and SMOTE inside the training fold only:

* the IQR caps, the encoder and the scaler are fitted on the training rows;
* SMOTE is applied to the resampled training rows, never to validation or test;
* the 5-fold cross-validation wraps preprocessing, scaling and SMOTE in one
  imbalanced-learn pipeline, so each fold refits them on its own training part.

It writes ``models/metrics_corrected_rerun.json``. It never touches
``models/metrics.json``, so the archived figures and the corrected rerun stay
separate.

Run:  python train.py
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE
from imblearn.pipeline import Pipeline as ImbalancedPipeline
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "Sales_Marketing_Customer_Dataset.csv"
OUT_PATH = ROOT / "models" / "metrics_corrected_rerun.json"

COLUMNS_TO_DROP = [
    "customer_id", "country", "signup_date", "last_purchase_date",
    "acquisition_channel", "email_open_rate", "email_click_rate",
    "coupon_code", "lifetime_value", "payment_method",
]

SEED = 42


class IQRCapper(BaseEstimator, TransformerMixin):
    """Cap numeric outliers at 1.5 IQR, learning the bounds from the fit rows."""

    def __init__(self, columns: list[str]):
        self.columns = columns

    def fit(self, X, y=None):
        frame = X if isinstance(X, pd.DataFrame) else pd.DataFrame(X, columns=self.columns)
        self.feature_names_in_ = list(frame.columns)
        self.bounds_: dict[str, tuple[float, float, float]] = {}
        for col in self.columns:
            q1, q3 = frame[col].quantile(0.25), frame[col].quantile(0.75)
            iqr = q3 - q1
            self.bounds_[col] = (q1 - 1.5 * iqr, q3 + 1.5 * iqr, frame[col].median())
        return self

    def transform(self, X):
        frame = X.copy() if isinstance(X, pd.DataFrame) else pd.DataFrame(X, columns=self.feature_names_in_)
        frame = frame.copy()
        for col, (low, high, median) in self.bounds_.items():
            frame.loc[(frame[col] < low) | (frame[col] > high), col] = median
        return frame


def clean(path: Path) -> pd.DataFrame:
    """The notebook's cleaning steps, unchanged."""
    data = pd.read_csv(path)
    data = data.drop(columns=[c for c in COLUMNS_TO_DROP if c in data.columns])

    data["gender"] = data["gender"].replace("Other", np.nan)
    data["gender"] = data["gender"].fillna(data["gender"].mode()[0])

    data["age"] = data["age"].mask((data["age"] < 18) | (data["age"] > 75))
    data["age"] = data["age"].fillna(data["age"].median())

    data["satisfaction_score"] = data["satisfaction_score"].fillna(data["satisfaction_score"].median())
    data["total_spent"] = data["total_spent"].fillna(data["total_spent"].median())

    data["spend_per_visit"] = data["total_spent"] / (data["total_visits"] + 1e-6)
    data["total_time_spent"] = data["avg_session_time"] * data["total_visits"]
    return data


def build_models(scale_pos_weight: float) -> dict[str, object]:
    """The notebook's three models and hyper-parameters."""
    return {
        "Logistic Regression": LogisticRegression(max_iter=1000, class_weight="balanced"),
        "Random Forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=12,
            min_samples_split=5,
            class_weight="balanced",
            random_state=SEED,
            n_jobs=-1,
        ),
        "XGBoost": XGBClassifier(
            n_estimators=300,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            scale_pos_weight=scale_pos_weight,
            random_state=SEED,
            eval_metric="logloss",
        ),
    }


def make_pipeline(model, string_cols: list[str], numeric_cols: list[str]):
    preprocess = ColumnTransformer(
        [
            ("categorical", OneHotEncoder(drop=None, sparse_output=False, dtype=int, handle_unknown="ignore"), string_cols),
            ("numeric", "passthrough", numeric_cols),
        ]
    )
    steps = [
        ("cap", IQRCapper(numeric_cols)),
        ("encode", preprocess),
        ("scale", StandardScaler()),
        ("smote", SMOTE(random_state=SEED)),
        ("model", model),
    ]
    return ImbalancedPipeline(steps)


def main() -> None:
    data = clean(DATA_PATH)
    X = data.drop(columns=["churn"])
    y = data["churn"].astype(int)
    string_cols = X.select_dtypes(include="object").columns.tolist()
    numeric_cols = [c for c in X.columns if c not in string_cols]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=SEED
    )

    scale_pos_weight = float((y_train == 0).sum()) / float((y_train == 1).sum())

    results: dict[str, dict[str, float]] = {}
    matrices: dict[str, list[list[int]]] = {}

    for name, model in build_models(scale_pos_weight).items():
        pipeline = make_pipeline(model, string_cols, numeric_cols)
        pipeline.fit(X_train, y_train)
        y_pred = pipeline.predict(X_test)
        y_prob = pipeline.predict_proba(X_test)[:, 1]
        results[name] = {
            "Accuracy": float(accuracy_score(y_test, y_pred)),
            "Precision": float(precision_score(y_test, y_pred, zero_division=0)),
            "Recall": float(recall_score(y_test, y_pred, zero_division=0)),
            "F1 Score": float(f1_score(y_test, y_pred, zero_division=0)),
            "ROC-AUC": float(roc_auc_score(y_test, y_prob)),
        }
        matrices[name] = confusion_matrix(y_test, y_pred).tolist()
        print(f"{name}: {results[name]}")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    cv_results = {}
    for name, model in build_models(scale_pos_weight).items():
        pipeline = make_pipeline(model, string_cols, numeric_cols)
        scores = cross_val_score(pipeline, X, y, cv=cv, scoring="roc_auc", n_jobs=-1)
        cv_results[name] = float(scores.mean())
        print(f"CV {name}: {cv_results[name]:.4f}")

    combined = {
        name: {
            "Test ROC-AUC": results[name]["ROC-AUC"],
            "CV ROC-AUC": cv_results[name],
            "Combined_Score": (results[name]["ROC-AUC"] + cv_results[name]) / 2,
            "Gap": abs(results[name]["ROC-AUC"] - cv_results[name]),
        }
        for name in results
    }
    best = max(combined, key=lambda n: combined[n]["Combined_Score"])

    payload = {
        "provenance": {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "script": "train.py",
            "label": "corrected rerun",
            "note": (
                "Preprocessing (IQR caps, one-hot encoder, scaler) and SMOTE are fitted "
                "inside the training fold only. This file is a separate run and must not be "
                "mixed with the archived evaluation in models/metrics.json."
            ),
            "dataset": str(DATA_PATH.relative_to(ROOT)),
            "rows": int(len(data)),
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "features": int(len(numeric_cols) + len(string_cols)),
            "encoded_features": None,
            "random_state": SEED,
            "split": "80/20 stratified, random_state=42",
            "cv": "StratifiedKFold(n_splits=5, shuffle=True, random_state=42), preprocessing and SMOTE refitted per fold",
        },
        "results": results,
        "confusion_matrices": matrices,
        "cv_results": cv_results,
        "combined": combined,
        "best_model": best,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {OUT_PATH}")
    print(f"Best by combined score: {best}")


if __name__ == "__main__":
    main()
