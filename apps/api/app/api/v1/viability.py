from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, record_audit
from app.core.errors import api_error
from app.core.rate_limit import rate_limiter
from app.core.security import validate_http_url, validate_upload_file
from app.core.storage import storage
from app.engine.ml_pipeline import train_and_evaluate_tabular
from app.engine.viability import (
    evaluate_business_viability,
    extract_document_text,
    generate_viability_pdf,
    infer_business_profile_from_text,
)
from app.models.intelligence_entities import (
    BusinessAnalysis,
    BusinessResearchSource,
    MLModelRecord,
)


router = APIRouter(prefix="/viability", tags=["business-viability"])


def _serialize_analysis(a: BusinessAnalysis, sources: Optional[List[BusinessResearchSource]] = None) -> Dict[str, Any]:
    return {
        "id": a.id,
        "title": a.title,
        "description": a.description,
        "industry": a.industry,
        "business_model": a.business_model,
        "geography": a.geography,
        "customer_segment": a.customer_segment,
        "stage": a.stage,
        "currency": a.currency,
        "inputs": a.inputs_json or {},
        "metrics": a.metrics_json or {},
        "scenarios": a.scenarios_json or {},
        "document_filename": a.document_filename,
        "extracted_doc_summary": a.extracted_doc_summary,
        "injection_flags": a.injection_flags_json or [],
        "viability_score": a.viability_score,
        "assessment_label": a.assessment_label,
        "confidence_level": a.confidence_level,
        "strengths": a.strengths_json or [],
        "weaknesses": a.weaknesses_json or [],
        "risks": a.risks_json or [],
        "missing_info": a.missing_info_json or [],
        "next_steps": a.next_steps_json or [],
        "ml_model_id": a.ml_model_id,
        "ml_prediction": a.ml_prediction_json or {},
        "sources": [
            {
                "id": s.id,
                "source_name": s.source_name,
                "source_url": s.source_url,
                "publication_date": s.publication_date,
                "retrieved_date": s.retrieved_date,
                "finding": s.finding,
                "relevance": s.relevance,
                "evidence_type": s.evidence_type,
                "confidence": s.confidence,
                "limitations": s.limitations,
            }
            for s in (sources or [])
        ],
        "created_at": a.created_at.isoformat(),
    }


class ViabilityCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=220)
    description: str = ""
    industry: Optional[str] = None
    business_model: Optional[str] = None
    geography: Optional[str] = None
    customer_segment: Optional[str] = None
    stage: Optional[str] = None
    currency: str = "INR"
    inputs: Dict[str, Any] = Field(default_factory=dict)
    horizon_months: int = Field(default=18, ge=3, le=60)
    iterations: int = Field(default=1000, ge=100, le=5000)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)


@router.get("/analyses")
def list_analyses(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("project:read")
    rows = (
        db.query(BusinessAnalysis)
        .filter(BusinessAnalysis.organization_id == ctx.org_id)
        .order_by(BusinessAnalysis.created_at.desc())
        .limit(50)
        .all()
    )
    out = []
    for a in rows:
        srcs = db.query(BusinessResearchSource).filter(BusinessResearchSource.analysis_id == a.id).all()
        out.append(_serialize_analysis(a, srcs))
    return {"analyses": out}


@router.post("/analyses", status_code=201)
def create_analysis(
    payload: ViabilityCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("project:write")
    rate_limiter.check(f"viability:{ctx.org_id}", max_requests=30, window_seconds=60)

    inferred = infer_business_profile_from_text(f"{payload.title} {payload.description}")
    eval_res = evaluate_business_viability(
        payload.inputs,
        description=payload.description,
        horizon_months=payload.horizon_months,
        iterations=payload.iterations,
        seed=payload.seed,
    )

    a = BusinessAnalysis(
        organization_id=ctx.org_id,
        title=payload.title.strip(),
        description=payload.description,
        industry=(payload.industry or "").strip() or inferred["industry"],
        business_model=(payload.business_model or "").strip() or inferred["business_model"],
        geography=(payload.geography or "").strip() or inferred["geography"],
        customer_segment=(payload.customer_segment or "").strip() or inferred["customer_segment"],
        stage=(payload.stage or "").strip() or inferred["stage"],
        currency=(payload.currency or "INR").upper()[:10],
        inputs_json=payload.inputs,
        metrics_json=eval_res["metrics"],
        scenarios_json=eval_res["scenarios"],
        viability_score=eval_res["viability_score"],
        assessment_label=eval_res["assessment_label"],
        confidence_level=eval_res["confidence_level"],
        strengths_json=eval_res["strengths"],
        weaknesses_json=eval_res["weaknesses"],
        risks_json=eval_res["risks"],
        missing_info_json=eval_res["missing_info"],
        next_steps_json=eval_res["next_steps"],
        ml_prediction_json={"status": "unavailable", "reason": "No trained & verified ML model selected for this analysis."},
        created_by_user_id=ctx.user.id,
    )
    db.add(a)
    db.flush()

    # Record user-provided baseline provenance explicitly
    db.add(
        BusinessResearchSource(
            organization_id=ctx.org_id,
            analysis_id=a.id,
            source_name="Founder / User-Submitted Inputs",
            retrieved_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            finding=f"Submitted quantitative assumptions for '{a.title}'.",
            relevance="Primary financial input for viability formulas and scenario simulations.",
            evidence_type="user_provided",
            confidence=eval_res["confidence_level"],
            limitations="Requires independent verification against audited statements or actual cohort data.",
        )
    )
    record_audit(db, organization_id=ctx.org_id, action="viability.created", entity_type="business_analysis", entity_id=a.id, actor=ctx.user, request=request)
    db.commit()
    srcs = db.query(BusinessResearchSource).filter(BusinessResearchSource.analysis_id == a.id).all()
    return _serialize_analysis(a, srcs)


@router.post("/analyses/{analysis_id}/upload-doc")
async def upload_analysis_document(
    analysis_id: str,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Upload PDF/CSV/XLSX business plan or financials, validate, extract text, and detect prompt injections."""
    ctx.require("dataset:write")
    rate_limiter.check(f"viability_doc:{ctx.org_id}", max_requests=20, window_seconds=300)
    a = db.query(BusinessAnalysis).filter(BusinessAnalysis.id == analysis_id, BusinessAnalysis.organization_id == ctx.org_id).first()
    if not a:
        raise api_error(404, "ANALYSIS_NOT_FOUND", "Business analysis not found.")

    filename = file.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("pdf", "csv", "xlsx"):
        raise api_error(400, "INVALID_FORMAT", "Only .pdf, .csv, and .xlsx files are accepted.")

    content = await file.read()
    max_bytes = get_settings().max_upload_bytes
    if len(content) == 0 or len(content) > max_bytes:
        raise api_error(400, "INVALID_FILE_SIZE", f"File must be non-empty and under {get_settings().MAX_UPLOAD_MB} MB.")
    if ext == "pdf":
        if not content.startswith(b"%PDF"):
            raise api_error(400, "INVALID_SIGNATURE", "File does not have a valid PDF signature.")
    else:
        ok, err_msg, _ = validate_upload_file(filename, content, max_bytes)
        if not ok:
            raise api_error(400, "INVALID_UPLOAD", err_msg)

    try:
        extracted, flags = extract_document_text(filename, content)
    except Exception as exc:
        raise api_error(400, "EXTRACTION_FAILED", f"Could not extract document text: {exc.__class__.__name__}")

    mime = "application/pdf" if ext == "pdf" else ("text/csv" if ext == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    key = storage.put_bytes(ctx.org_id, "viability_docs", ext, content, project_id=a.id, content_type=mime)

    a.document_storage_key = key
    a.document_filename = filename[:250]
    a.extracted_doc_summary = extracted[:3000]
    a.injection_flags_json = flags

    # Auto-enrich unknown profile fields strictly if currently Unknown
    inferred = infer_business_profile_from_text(extracted)
    for field in ("industry", "business_model", "geography", "customer_segment", "stage"):
        if getattr(a, field) == "Unknown" and inferred[field] != "Unknown":
            setattr(a, field, inferred[field])

    db.add(
        BusinessResearchSource(
            organization_id=ctx.org_id,
            analysis_id=a.id,
            source_name=f"Uploaded Document: {filename[:120]}",
            retrieved_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            finding=f"Extracted {len(extracted)} characters from {ext.upper()} document." + (f" ({len(flags)} injection pattern(s) flagged & isolated.)" if flags else ""),
            relevance="Supporting pitch deck, plan, or financial statement.",
            evidence_type="user_provided",
            confidence="medium",
            limitations="Automated text extraction; verify tables and figures manually.",
        )
    )
    db.commit()
    return {
        "analysis_id": a.id,
        "filename": a.document_filename,
        "extracted_chars": len(extracted),
        "injection_flags": flags,
        "updated_profile": {
            "industry": a.industry,
            "business_model": a.business_model,
            "geography": a.geography,
            "customer_segment": a.customer_segment,
            "stage": a.stage,
        },
    }


class ResearchSourceRequest(BaseModel):
    source_name: str = Field(min_length=2, max_length=200)
    source_url: str = ""
    publication_date: Optional[str] = None
    finding: str = Field(min_length=2, max_length=2000)
    relevance: str = ""
    evidence_type: str = Field(default="verified", pattern="^(verified|user_provided|model_estimate|assumption)$")
    confidence: str = Field(default="medium", pattern="^(low|medium|high)$")
    limitations: str = ""


@router.post("/analyses/{analysis_id}/sources", status_code=201)
def add_research_source(
    analysis_id: str,
    payload: ResearchSourceRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("project:write")
    ok_url, url_err = validate_http_url(payload.source_url, allow_empty=True)
    if not ok_url:
        raise api_error(400, "INVALID_URL", url_err)
    a = db.query(BusinessAnalysis).filter(BusinessAnalysis.id == analysis_id, BusinessAnalysis.organization_id == ctx.org_id).first()
    if not a:
        raise api_error(404, "ANALYSIS_NOT_FOUND", "Business analysis not found.")
    s = BusinessResearchSource(
        organization_id=ctx.org_id,
        analysis_id=a.id,
        source_name=payload.source_name.strip(),
        source_url=payload.source_url.strip(),
        publication_date=payload.publication_date,
        retrieved_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        finding=payload.finding.strip(),
        relevance=payload.relevance,
        evidence_type=payload.evidence_type,
        confidence=payload.confidence,
        limitations=payload.limitations,
    )
    db.add(s)
    db.commit()
    return {"id": s.id, "retrieved_date": s.retrieved_date}


@router.get("/analyses/{analysis_id}/export-pdf")
def export_viability_report(analysis_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("report:export")
    a = db.query(BusinessAnalysis).filter(BusinessAnalysis.id == analysis_id, BusinessAnalysis.organization_id == ctx.org_id).first()
    if not a:
        raise api_error(404, "ANALYSIS_NOT_FOUND", "Business analysis not found.")
    srcs = db.query(BusinessResearchSource).filter(BusinessResearchSource.analysis_id == a.id).all()
    data = _serialize_analysis(a, srcs)
    pdf = generate_viability_pdf(data, data["sources"])
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="futurescape-viability-{a.id[:8]}.pdf"'},
    )


# ---------------------------------------------------------------------------
# Genuine ML Training & Evaluation Registry (scikit-learn)
# ---------------------------------------------------------------------------
@router.get("/ml/models")
def list_ml_models(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("model:read")
    rows = db.query(MLModelRecord).filter(MLModelRecord.organization_id == ctx.org_id).order_by(MLModelRecord.created_at.desc()).all()
    return {
        "models": [
            {
                "id": m.id,
                "name": m.name,
                "task_type": m.task_type,
                "algorithm": m.algorithm,
                "target_column": m.target_column,
                "feature_columns": m.feature_columns_json,
                "dataset_name": m.dataset_name,
                "dataset_license": m.dataset_license,
                "row_count": m.row_count,
                "split_strategy": m.split_strategy,
                "random_seed": m.random_seed,
                "class_balance": m.class_balance_json,
                "metrics": m.metrics_json,
                "baseline_metrics": m.baseline_metrics_json,
                "feature_importance": m.feature_importance_json,
                "warnings": m.warnings_json,
                "limitations": m.limitations,
                "status": m.status,
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ]
    }


@router.post("/ml/train", status_code=201)
async def train_ml_model(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(...),
    target_column: str = Form(...),
    task_type: str = Form(default="classification"),
    algorithm: str = Form(default="random_forest"),
    dataset_license: str = Form(default="customer_owned"),
    training_consent: bool = Form(default=False),
    random_seed: int = Form(default=42),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Train & evaluate a genuine scikit-learn model on a user-uploaded labelled CSV/XLSX dataset."""
    ctx.require("model:write")
    rate_limiter.check(f"ml_train:{ctx.org_id}", max_requests=10, window_seconds=300)
    if not training_consent:
        raise api_error(400, "CONSENT_REQUIRED", "Explicit consent confirming you are authorized to train on this dataset is required.")

    content = await file.read()
    fname = file.filename or "dataset.csv"
    ok, err_msg, ext = validate_upload_file(fname, content, get_settings().max_upload_bytes)
    if not ok:
        raise api_error(400, "INVALID_UPLOAD", err_msg)
    if ext == "xlsx":
        df = pd.read_excel(io.BytesIO(content), engine="openpyxl")
    else:
        df = pd.read_csv(io.BytesIO(content))

    result, artifact_bytes = train_and_evaluate_tabular(
        df,
        target_column=target_column.strip(),
        task_type=task_type,
        algorithm=algorithm,
        random_seed=random_seed,
    )

    art_key = None
    if artifact_bytes is not None:
        art_key = storage.put_bytes(ctx.org_id, "ml_models", "joblib", artifact_bytes, content_type="application/octet-stream")

    rec = MLModelRecord(
        organization_id=ctx.org_id,
        name=name.strip()[:180],
        task_type=task_type,
        algorithm=result.get("algorithm", algorithm),
        target_column=target_column.strip(),
        feature_columns_json=result.get("feature_columns", []),
        dataset_name=fname[:200],
        dataset_license=dataset_license[:120],
        row_count=result.get("row_count", len(df)),
        split_strategy=result.get("split_strategy", "none"),
        random_seed=random_seed,
        class_balance_json=result.get("class_balance", {}),
        metrics_json=result.get("metrics", {}),
        baseline_metrics_json=result.get("baseline_metrics", {}),
        feature_importance_json=result.get("feature_importance", []),
        warnings_json=result.get("warnings", []),
        limitations=result.get("limitations", ""),
        artifact_key=art_key,
        status=result.get("status", "failed"),
        training_consent_confirmed=True,
        created_by_user_id=ctx.user.id,
    )
    db.add(rec)
    record_audit(db, organization_id=ctx.org_id, action="ml_model.trained", entity_type="ml_model", entity_id=rec.id, actor=ctx.user, metadata={"status": rec.status, "algorithm": rec.algorithm}, request=request)
    db.commit()
    return {"id": rec.id, **result}
