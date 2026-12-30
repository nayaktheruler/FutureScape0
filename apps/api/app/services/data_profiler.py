from __future__ import annotations

import io
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from app.core.security import detect_prompt_injection


def load_dataframe_from_bytes(
    content: bytes,
    detected_format: str,
    max_rows: int = 50000,
    max_cols: int = 100,
) -> pd.DataFrame:
    if detected_format == "xlsx":
        df = pd.read_excel(io.BytesIO(content), engine="openpyxl", nrows=max_rows + 1)
    else:
        try:
            df = pd.read_csv(io.BytesIO(content), encoding="utf-8-sig", nrows=max_rows + 1)
        except UnicodeDecodeError:
            df = pd.read_csv(io.BytesIO(content), encoding="latin-1", nrows=max_rows + 1)

    if len(df) > max_rows:
        raise ValueError(f"Dataset exceeds maximum row limit of {max_rows:,} rows.")
    if len(df.columns) > max_cols:
        raise ValueError(f"Dataset exceeds maximum column limit of {max_cols} columns.")
    if len(df.columns) == 0:
        raise ValueError("Uploaded file contains no columns.")

    # Normalize column names safely
    df.columns = [str(c).strip() or f"col_{i}" for i, c in enumerate(df.columns)]
    return df


def profile_dataframe(df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Generate comprehensive data quality profile, column schema, and preview rows."""
    warnings: List[Dict[str, Any]] = []
    recommendations: List[str] = []
    injection_flags: List[str] = []
    missing_values: Dict[str, int] = {}
    outliers: Dict[str, Any] = {}
    summary_stats: Dict[str, Any] = {}
    columns_meta: List[Dict[str, Any]] = []

    duplicate_rows = int(df.duplicated().sum())
    if duplicate_rows > 0:
        warnings.append(
            {
                "severity": "warning",
                "code": "DUPLICATE_ROWS",
                "message": f"Detected {duplicate_rows} duplicate row(s).",
            }
        )
        recommendations.append("Review and deduplicate repeated rows before using data for calibration.")

    total_cells = max(1, len(df) * len(df.columns))
    total_missing = 0

    for col in df.columns:
        series = df[col]
        null_cnt = int(series.isna().sum())
        missing_values[col] = null_cnt
        total_missing += null_cnt

        col_dtype = str(series.dtype)
        inferred_type = "text"
        if pd.api.types.is_numeric_dtype(series):
            inferred_type = "numeric"
            clean = series.dropna().astype(float)
            if len(clean) > 0:
                q1 = float(np.percentile(clean, 25))
                q3 = float(np.percentile(clean, 75))
                iqr = q3 - q1
                lo_fence = q1 - 1.5 * iqr
                hi_fence = q3 + 1.5 * iqr
                out_cnt = int(((clean < lo_fence) | (clean > hi_fence)).sum()) if iqr > 0 else 0
                if out_cnt > 0:
                    outliers[col] = {
                        "count": out_cnt,
                        "lower_fence": round(lo_fence, 2),
                        "upper_fence": round(hi_fence, 2),
                    }
                    warnings.append(
                        {
                            "severity": "info",
                            "code": "OUTLIERS_DETECTED",
                            "column": col,
                            "message": f"Column '{col}' has {out_cnt} statistical outlier(s) (IQR method).",
                        }
                    )
                summary_stats[col] = {
                    "min": round(float(clean.min()), 4),
                    "max": round(float(clean.max()), 4),
                    "mean": round(float(clean.mean()), 4),
                    "median": round(float(clean.median()), 4),
                    "std": round(float(clean.std()), 4) if len(clean) > 1 else 0.0,
                }
        else:
            # Check date parsing hints and prompt injection in text columns
            sample_vals = series.dropna().astype(str).head(50)
            if len(sample_vals) > 0:
                lower_col = col.lower()
                if any(tok in lower_col for tok in ("date", "month", "period", "time")):
                    parsed = pd.to_datetime(sample_vals, errors="coerce", format="mixed")
                    invalid_dates = int(parsed.isna().sum())
                    if invalid_dates == 0:
                        inferred_type = "date"
                    elif invalid_dates < len(sample_vals):
                        inferred_type = "date_mixed"
                        warnings.append(
                            {
                                "severity": "warning",
                                "code": "INVALID_DATES",
                                "column": col,
                                "message": f"Column '{col}' contains {invalid_dates} unparseable date value(s) in preview sample.",
                            }
                        )
                # Detect suspicious prompt injection strings inside uploaded cells
                for txt in sample_vals:
                    flags = detect_prompt_injection(txt)
                    for fl in flags:
                        if fl not in injection_flags:
                            injection_flags.append(fl)

        if null_cnt > 0:
            pct = null_cnt / max(1, len(df)) * 100.0
            warnings.append(
                {
                    "severity": "warning" if pct > 10 else "info",
                    "code": "MISSING_VALUES",
                    "column": col,
                    "message": f"Column '{col}' has {null_cnt} missing value(s) ({pct:.1f}%).",
                }
            )
            recommendations.append(f"Confirm missing-data policy for '{col}' ({null_cnt} missing).")

        # Suspicious column hints (e.g. PII)
        lcol = col.lower()
        if any(p in lcol for p in ("email", "phone", "ssn", "tax_id", "password", "card_number")):
            warnings.append(
                {
                    "severity": "warning",
                    "code": "SENSITIVE_PII_COLUMN",
                    "column": col,
                    "message": f"Column '{col}' may contain sensitive PII. Exclude or redact before external AI processing.",
                }
            )

        columns_meta.append(
            {
                "name": col,
                "dtype": col_dtype,
                "inferred_type": inferred_type,
                "missing_count": null_cnt,
                "unique_count": int(series.nunique(dropna=True)),
            }
        )

    if injection_flags:
        warnings.append(
            {
                "severity": "high",
                "code": "PROMPT_INJECTION_CONTENT",
                "message": "Uploaded text contains instruction-like patterns that will be isolated from AI prompts.",
            }
        )
        recommendations.append("Review flagged text cells; Futurescape treats uploaded data strictly as untrusted input.")

    # Compute quality score (0-100)
    missing_penalty = (total_missing / total_cells) * 45.0
    dupe_penalty = min(20.0, (duplicate_rows / max(1, len(df))) * 30.0)
    outlier_penalty = min(15.0, len(outliers) * 3.0)
    injection_penalty = 15.0 if injection_flags else 0.0
    score = max(0.0, min(100.0, 100.0 - missing_penalty - dupe_penalty - outlier_penalty - injection_penalty))

    if not recommendations:
        recommendations.append("Data looks clean. Confirm column mapping to bind it to your simulation model.")

    # Build JSON-safe preview rows (first 15)
    preview_df = df.head(15).copy()
    preview_rows: List[Dict[str, Any]] = []
    for _, row in preview_df.iterrows():
        rec: Dict[str, Any] = {}
        for col in preview_df.columns:
            val = row[col]
            if pd.isna(val):
                rec[col] = None
            elif isinstance(val, (np.integer,)):
                rec[col] = int(val)
            elif isinstance(val, (np.floating,)):
                rec[col] = round(float(val), 4)
            else:
                rec[col] = str(val)
        preview_rows.append(rec)

    profile = {
        "quality_score": round(score, 1),
        "missing_values": missing_values,
        "duplicate_rows": duplicate_rows,
        "outliers": outliers,
        "warnings": warnings,
        "recommendations": recommendations,
        "summary_stats": summary_stats,
        "injection_flags": injection_flags,
    }
    return profile, columns_meta, preview_rows


def infer_model_defaults_from_df(df: pd.DataFrame, mapping: Dict[str, str]) -> Dict[str, float]:
    """Derive observed parameter baselines from a confirmed dataset mapping."""
    inferred: Dict[str, float] = {}
    for target_param, col in mapping.items():
        if col in df.columns:
            num = pd.to_numeric(df[col], errors="coerce").dropna()
            if len(num) > 0:
                if target_param in ("starting_customers", "starting_cash"):
                    inferred[target_param] = round(float(num.iloc[-1]), 2)
                else:
                    inferred[target_param] = round(float(num.mean()), 4)
    return inferred
