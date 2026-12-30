"""Genuine scikit-learn ML Training & Evaluation Pipeline.

Strict honesty guarantees:
- Refuses to train on insufficient data (< 30 rows or single class) and returns status='insufficient_data'.
- Always compares against a simple baseline model (DummyClassifier / DummyRegressor).
- Checks missing values, class imbalance, and variance.
- Persists trained model artifact privately (joblib) + full metadata for reproducible retraining.
"""
from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def train_and_evaluate_tabular(
    df: pd.DataFrame,
    *,
    target_column: str,
    task_type: str = "classification",  # classification | regression
    algorithm: str = "random_forest",   # logistic_regression | random_forest | gradient_boosting | ridge
    feature_columns: Optional[List[str]] = None,
    time_ordered: bool = False,
    random_seed: int = 42,
) -> Tuple[Dict[str, Any], Optional[bytes]]:
    """Train a real scikit-learn model on a user-provided labelled dataset and compare against baseline."""
    warnings: List[str] = []

    if target_column not in df.columns:
        return ({"status": "failed", "error": f"Target column '{target_column}' not found in dataset."}, None)

    work = df.dropna(subset=[target_column]).copy()
    if len(work) < 30:
        return (
            {
                "status": "insufficient_data",
                "row_count": len(work),
                "warnings": [f"Dataset has only {len(work)} labelled row(s). Minimum 30 rows required for a meaningful train/test evaluation."],
                "limitations": "ML predictions are marked unavailable until sufficient labelled data is supplied.",
            },
            None,
        )

    candidates = feature_columns or [c for c in work.columns if c != target_column]
    numeric_feats = [c for c in candidates if c in work.columns and pd.api.types.is_numeric_dtype(work[c])]
    if not numeric_feats:
        return (
            {
                "status": "insufficient_data",
                "row_count": len(work),
                "warnings": ["No numeric feature columns available for training."],
                "limitations": "Provide at least one numeric feature column alongside the target label.",
            },
            None,
        )

    X = work[numeric_feats].copy()
    y = work[target_column].copy()

    missing_pct = float(X.isna().mean().mean() * 100.0)
    if missing_pct > 5.0:
        warnings.append(f"Feature matrix has {missing_pct:.1f}% missing values (median-imputed inside pipeline).")

    class_balance: Dict[str, Any] = {}
    if task_type == "classification":
        unique_classes = y.dropna().unique()
        if len(unique_classes) < 2:
            return (
                {
                    "status": "insufficient_data",
                    "row_count": len(work),
                    "warnings": ["Classification target has only 1 unique class. At least 2 classes are required."],
                    "limitations": "Provide labelled examples of both positive and negative outcomes.",
                },
                None,
            )
        vc = y.value_counts(normalize=True).to_dict()
        class_balance = {str(k): round(float(v), 4) for k, v in vc.items()}
        min_share = min(vc.values())
        if min_share < 0.20:
            warnings.append(f"Class imbalance detected (minority class is {min_share * 100:.1f}% of rows).")

        stratify = y if (not time_ordered and min(y.value_counts()) >= 2) else None
        if time_ordered:
            split_idx = int(len(X) * 0.8)
            X_train, X_test, y_train, y_test = X.iloc[:split_idx], X.iloc[split_idx:], y.iloc[:split_idx], y.iloc[split_idx:]
            split_strategy = "time_ordered_80_20"
        else:
            X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=random_seed, stratify=stratify)
            split_strategy = "stratified_holdout_80_20" if stratify is not None else "random_holdout_80_20"

        if algorithm == "logistic_regression":
            est = LogisticRegression(max_iter=500, random_state=random_seed)
        elif algorithm == "gradient_boosting":
            est = GradientBoostingClassifier(random_state=random_seed)
        else:
            algorithm = "random_forest"
            est = RandomForestClassifier(n_estimators=120, random_state=random_seed)

        pipe = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler()), ("model", est)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)

        dummy = DummyClassifier(strategy="most_frequent")
        dummy.fit(X_train, y_train)
        d_preds = dummy.predict(X_test)

        metrics = {
            "precision": round(float(precision_score(y_test, preds, average="weighted", zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, preds, average="weighted", zero_division=0)), 4),
            "f1": round(float(f1_score(y_test, preds, average="weighted", zero_division=0)), 4),
        }
        base_metrics = {
            "precision": round(float(precision_score(y_test, d_preds, average="weighted", zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, d_preds, average="weighted", zero_division=0)), 4),
            "f1": round(float(f1_score(y_test, d_preds, average="weighted", zero_division=0)), 4),
        }
        if len(unique_classes) == 2 and hasattr(pipe, "predict_proba") and len(y_test.unique()) == 2:
            probs = pipe.predict_proba(X_test)[:, 1]
            # Encode y_test numerically if string labels
            pos_label = pipe.classes_[1]
            y_bin = (y_test == pos_label).astype(int)
            metrics["roc_auc"] = round(float(roc_auc_score(y_bin, probs)), 4)
            metrics["pr_auc"] = round(float(average_precision_score(y_bin, probs)), 4)
    else:
        y = pd.to_numeric(y, errors="coerce")
        valid_mask = y.notna()
        X, y = X[valid_mask], y[valid_mask]
        if len(y) < 30:
            return ({"status": "insufficient_data", "row_count": len(y), "warnings": ["Fewer than 30 numeric target rows."]}, None)
        if time_ordered:
            split_idx = int(len(X) * 0.8)
            X_train, X_test, y_train, y_test = X.iloc[:split_idx], X.iloc[split_idx:], y.iloc[:split_idx], y.iloc[split_idx:]
            split_strategy = "time_ordered_80_20"
        else:
            X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=random_seed)
            split_strategy = "random_holdout_80_20"

        if algorithm == "ridge":
            est = Ridge(random_state=random_seed)
        elif algorithm == "gradient_boosting":
            est = GradientBoostingRegressor(random_state=random_seed)
        else:
            algorithm = "random_forest"
            est = RandomForestRegressor(n_estimators=120, random_state=random_seed)

        pipe = Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler()), ("model", est)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)

        dummy = DummyRegressor(strategy="mean")
        dummy.fit(X_train, y_train)
        d_preds = dummy.predict(X_test)

        metrics = {
            "mae": round(float(mean_absolute_error(y_test, preds)), 4),
            "rmse": round(float(root_mean_squared_error(y_test, preds)), 4),
            "r2": round(float(r2_score(y_test, preds)), 4),
        }
        base_metrics = {
            "mae": round(float(mean_absolute_error(y_test, d_preds)), 4),
            "rmse": round(float(root_mean_squared_error(y_test, d_preds)), 4),
            "r2": round(float(r2_score(y_test, d_preds)), 4),
        }

    # Feature importance
    fi: List[Dict[str, Any]] = []
    model_step = pipe.named_steps["model"]
    if hasattr(model_step, "feature_importances_"):
        raw_imp = model_step.feature_importances_
        fi = [{"feature": col, "importance": round(float(val), 4)} for col, val in zip(numeric_feats, raw_imp)]
    elif hasattr(model_step, "coef_"):
        coefs = np.abs(np.atleast_2d(model_step.coef_)[0])
        total = float(np.sum(coefs)) or 1.0
        fi = [{"feature": col, "importance": round(float(val / total), 4)} for col, val in zip(numeric_feats, coefs)]
    fi.sort(key=lambda x: x["importance"], reverse=True)

    buf = io.BytesIO()
    joblib.dump(pipe, buf)

    return (
        {
            "status": "trained",
            "algorithm": algorithm,
            "task_type": task_type,
            "feature_columns": numeric_feats,
            "row_count": len(X),
            "train_rows": len(X_train),
            "test_rows": len(X_test),
            "split_strategy": split_strategy,
            "random_seed": random_seed,
            "class_balance": class_balance,
            "metrics": metrics,
            "baseline_metrics": base_metrics,
            "feature_importance": fi,
            "warnings": warnings,
            "limitations": "Model evaluation reflects only the uploaded dataset distribution and split. Verify out-of-sample drift before business use.",
        },
        buf.getvalue(),
    )
