from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, record_audit
from app.core.errors import api_error
from app.core.rate_limit import rate_limiter
from app.core.security import sanitize_download_filename, validate_upload_file
from app.core.storage import storage
from app.engine.model_templates import get_template, list_templates
from app.engine.simulator import ENGINE_VERSION
from app.engine.validator import validate_model_spec
from app.models.entities import (
    DataQualityReport,
    Dataset,
    DatasetVersion,
    ModelEdge,
    ModelVariable,
    ModelVersion,
    Project,
    SimulationModel,
    UsageRecord,
)
from app.services.data_profiler import infer_model_defaults_from_df, load_dataframe_from_bytes, profile_dataframe


router = APIRouter(tags=["data-and-models"])


def _verify_project(db: Session, org_id: str, project_id: str) -> Project:
    p = db.query(Project).filter(Project.id == project_id, Project.organization_id == org_id).first()
    if not p:
        raise api_error(404, "PROJECT_NOT_FOUND", "Project not found in your organization.")
    return p


# ---------------------------------------------------------------------------
# Datasets & Profiling
# ---------------------------------------------------------------------------
@router.get("/datasets")
def list_all_datasets(
    project_id: Optional[str] = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("dataset:read")
    q = db.query(Dataset).filter(Dataset.organization_id == ctx.org_id)
    if project_id:
        q = q.filter(Dataset.project_id == project_id)
    datasets = q.order_by(Dataset.created_at.desc()).all()
    items = []
    for ds in datasets:
        dv = (
            db.query(DatasetVersion).filter(DatasetVersion.id == ds.latest_version_id).first()
            if ds.latest_version_id
            else None
        )
        rep = (
            db.query(DataQualityReport).filter(DataQualityReport.dataset_version_id == dv.id).first()
            if dv
            else None
        )
        items.append(
            {
                "id": ds.id,
                "project_id": ds.project_id,
                "name": ds.name,
                "description": ds.description,
                "source_type": ds.source_type,
                "is_synthetic": ds.is_synthetic,
                "created_at": ds.created_at.isoformat(),
                "latest_version": {
                    "id": dv.id,
                    "version_number": dv.version_number,
                    "original_filename": dv.original_filename,
                    "detected_format": dv.detected_format,
                    "row_count": dv.row_count,
                    "column_count": dv.column_count,
                    "size_bytes": dv.size_bytes,
                    "columns": dv.columns_json or [],
                    "preview_rows": dv.preview_rows_json or [],
                    "column_mapping": dv.column_mapping_json or {},
                    "confirmed": dv.confirmed,
                    "sha256_checksum": dv.sha256_checksum,
                    "quality": {
                        "score": rep.quality_score,
                        "missing_values": rep.missing_values_json,
                        "duplicate_rows": rep.duplicate_rows,
                        "outliers": rep.outliers_json,
                        "warnings": rep.warnings_json,
                        "recommendations": rep.recommendations_json,
                        "summary_stats": rep.summary_stats_json,
                        "injection_flags": rep.injection_flags_json,
                    }
                    if rep
                    else None,
                }
                if dv
                else None,
            }
        )
    return {"datasets": items}


@router.post("/projects/{project_id}/datasets", status_code=201)
async def upload_dataset(
    project_id: str,
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(default=""),
    description: str = Form(default=""),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("dataset:write")
    rate_limiter.check(f"upload:{ctx.org_id}", max_requests=30, window_seconds=300)
    proj = _verify_project(db, ctx.org_id, project_id)
    settings = get_settings()

    content = await file.read()
    ok, err_msg, detected_fmt = validate_upload_file(file.filename or "", content, settings.max_upload_bytes)
    if not ok:
        raise api_error(400, "INVALID_UPLOAD", err_msg)

    try:
        df = load_dataframe_from_bytes(
            content,
            detected_fmt,
            max_rows=settings.MAX_UPLOAD_ROWS,
            max_cols=settings.MAX_UPLOAD_COLS,
        )
    except Exception as exc:
        raise api_error(400, "DATA_PARSE_ERROR", f"Unable to parse uploaded file: {exc}")

    profile, cols_meta, preview_rows = profile_dataframe(df)
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if detected_fmt == "xlsx" else "text/csv"
    storage_key = storage.put_bytes(
        ctx.org_id,
        "datasets",
        detected_fmt,
        content,
        project_id=proj.id,
        content_type=mime,
    )
    checksum = hashlib.sha256(content).hexdigest()

    ds = Dataset(
        organization_id=ctx.org_id,
        project_id=proj.id,
        name=(name.strip() or (file.filename or "Uploaded Dataset")).replace(".csv", "").replace(".xlsx", "")[:200],
        description=description[:1000],
        source_type="upload",
        is_synthetic=False,
        created_by_user_id=ctx.user.id,
    )
    db.add(ds)
    db.flush()

    dv = DatasetVersion(
        organization_id=ctx.org_id,
        dataset_id=ds.id,
        version_number=1,
        original_filename=(file.filename or "dataset")[:250],
        detected_format=detected_fmt,
        storage_key=storage_key,
        sha256_checksum=checksum,
        size_bytes=len(content),
        row_count=len(df),
        column_count=len(df.columns),
        columns_json=cols_meta,
        preview_rows_json=preview_rows,
        confirmed=False,
    )
    db.add(dv)
    db.flush()
    ds.latest_version_id = dv.id

    rep = DataQualityReport(
        organization_id=ctx.org_id,
        dataset_version_id=dv.id,
        quality_score=profile["quality_score"],
        missing_values_json=profile["missing_values"],
        duplicate_rows=profile["duplicate_rows"],
        outliers_json=profile["outliers"],
        warnings_json=profile["warnings"],
        recommendations_json=profile["recommendations"],
        summary_stats_json=profile["summary_stats"],
        injection_flags_json=profile["injection_flags"],
    )
    db.add(rep)
    db.add(
        UsageRecord(
            organization_id=ctx.org_id,
            category="dataset_bytes",
            quantity=float(len(content)),
            metadata_json={"dataset_id": ds.id},
        )
    )
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="dataset.uploaded",
        entity_type="dataset",
        entity_id=ds.id,
        actor=ctx.user,
        metadata={"filename": dv.original_filename, "rows": dv.row_count, "quality_score": rep.quality_score, "injection_flags": len(rep.injection_flags_json)},
        request=request,
    )
    db.commit()
    return {
        "id": ds.id,
        "version_id": dv.id,
        "name": ds.name,
        "row_count": dv.row_count,
        "column_count": dv.column_count,
        "columns": cols_meta,
        "preview_rows": preview_rows,
        "quality": profile,
        "confirmed": False,
    }


class ConfirmDatasetRequest(BaseModel):
    column_mapping: Dict[str, str] = Field(default_factory=dict)


@router.post("/datasets/{dataset_id}/confirm")
def confirm_dataset(
    dataset_id: str,
    payload: ConfirmDatasetRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("dataset:confirm")
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.organization_id == ctx.org_id).first()
    if not ds or not ds.latest_version_id:
        raise api_error(404, "DATASET_NOT_FOUND", "Dataset not found.")
    dv = db.query(DatasetVersion).filter(DatasetVersion.id == ds.latest_version_id, DatasetVersion.organization_id == ctx.org_id).first()
    dv.column_mapping_json = payload.column_mapping
    dv.confirmed = True
    dv.confirmed_by_user_id = ctx.user.id
    dv.confirmed_at = datetime.now(timezone.utc)

    inferred_defaults: Dict[str, float] = {}
    if payload.column_mapping and storage.exists(dv.storage_key):
        raw = storage.get_bytes(dv.storage_key)
        df = load_dataframe_from_bytes(raw, dv.detected_format)
        inferred_defaults = infer_model_defaults_from_df(df, payload.column_mapping)

    record_audit(
        db,
        organization_id=ctx.org_id,
        action="dataset.confirmed",
        entity_type="dataset_version",
        entity_id=dv.id,
        actor=ctx.user,
        metadata={"mapping": payload.column_mapping, "inferred_defaults": inferred_defaults},
        request=request,
    )
    db.commit()
    return {"dataset_id": ds.id, "version_id": dv.id, "confirmed": True, "inferred_defaults": inferred_defaults}


@router.get("/datasets/{dataset_id}/download")
def download_dataset(
    dataset_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Return a temporary presigned S3 URL (when S3 active) or stream private file bytes safely."""
    ctx.require("dataset:read")
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.organization_id == ctx.org_id).first()
    if not ds or not ds.latest_version_id:
        raise api_error(404, "DATASET_NOT_FOUND", "Dataset not found.")
    dv = db.query(DatasetVersion).filter(DatasetVersion.id == ds.latest_version_id, DatasetVersion.organization_id == ctx.org_id).first()
    if not dv or not storage.verify_key_belongs_to_org(dv.storage_key, ctx.org_id):
        raise api_error(403, "CROSS_ORG_ACCESS_DENIED", "Cross-organization file access is denied.")

    presigned = storage.generate_presigned_download_url(
        dv.storage_key,
        ctx.org_id,
        download_filename=dv.original_filename,
    )
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="dataset.downloaded",
        entity_type="dataset_version",
        entity_id=dv.id,
        actor=ctx.user,
        metadata={"storage_mode": "s3_presigned" if presigned else "local_stream"},
        request=request,
    )
    db.commit()

    if presigned:
        return {"download_url": presigned, "expires_in_seconds": get_settings().AWS_S3_PRESIGN_EXPIRE_SECONDS, "filename": dv.original_filename}

    data = storage.get_bytes(dv.storage_key)
    safe_fn = sanitize_download_filename(dv.original_filename, fallback=f"dataset.{dv.detected_format}")
    media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if dv.detected_format == "xlsx" else "text/csv; charset=utf-8"
    return Response(
        content=data,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{safe_fn}"'},
    )


@router.delete("/datasets/{dataset_id}")
def delete_dataset(
    dataset_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Securely delete dataset records and underlying private storage objects."""
    ctx.require("dataset:write")
    ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.organization_id == ctx.org_id).first()
    if not ds:
        raise api_error(404, "DATASET_NOT_FOUND", "Dataset not found.")
    versions = db.query(DatasetVersion).filter(DatasetVersion.dataset_id == ds.id, DatasetVersion.organization_id == ctx.org_id).all()
    deleted_objects = 0
    for dv in versions:
        if storage.verify_key_belongs_to_org(dv.storage_key, ctx.org_id):
            if storage.delete(dv.storage_key, organization_id=ctx.org_id):
                deleted_objects += 1
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="dataset.deleted",
        entity_type="dataset",
        entity_id=ds.id,
        actor=ctx.user,
        metadata={"name": ds.name, "deleted_objects": deleted_objects},
        request=request,
    )
    db.delete(ds)
    db.commit()
    return {"deleted": True, "deleted_objects": deleted_objects}


# ---------------------------------------------------------------------------
# Models & Templates
# ---------------------------------------------------------------------------
@router.get("/model-templates")
def get_model_templates():
    return {"templates": list_templates()}


def _serialize_model(db: Session, m: SimulationModel) -> Dict[str, Any]:
    versions = (
        db.query(ModelVersion)
        .filter(ModelVersion.model_id == m.id)
        .order_by(ModelVersion.version_number.desc())
        .all()
    )
    active = next((v for v in versions if v.id == m.active_version_id), versions[0] if versions else None)
    variables = []
    edges = []
    if active:
        vs = db.query(ModelVariable).filter(ModelVariable.model_version_id == active.id).order_by(ModelVariable.kind, ModelVariable.variable_key).all()
        es = db.query(ModelEdge).filter(ModelEdge.model_version_id == active.id).all()
        variables = [
            {
                "id": v.id,
                "variable_key": v.variable_key,
                "name": v.name,
                "description": v.description,
                "kind": v.kind,
                "unit": v.unit,
                "source": v.source,
                "default_value": v.default_value,
                "min_value": v.min_value,
                "max_value": v.max_value,
                "missing_policy": v.missing_policy,
                "owner": v.owner,
                "confidence": v.confidence,
                "formula": v.formula,
                "position_x": v.position_x,
                "position_y": v.position_y,
            }
            for v in vs
        ]
        edges = [
            {"id": e.id, "source_key": e.source_key, "target_key": e.target_key, "label": e.label}
            for e in es
        ]
    return {
        "id": m.id,
        "project_id": m.project_id,
        "name": m.name,
        "description": m.description,
        "template_key": m.template_key,
        "domain": m.domain,
        "active_version_id": active.id if active else None,
        "active_version": {
            "id": active.id,
            "version_number": active.version_number,
            "status": active.status,
            "notes": active.notes,
            "engine_version": active.engine_version,
            "horizon_months": active.horizon_months,
            "validation_report": active.validation_report_json or {},
            "limitations": active.limitations_json or [],
            "assumptions_approved": active.assumptions_approved,
            "approved_at": active.approved_at.isoformat() if active.approved_at else None,
            "created_at": active.created_at.isoformat(),
        }
        if active
        else None,
        "versions": [
            {
                "id": v.id,
                "version_number": v.version_number,
                "status": v.status,
                "assumptions_approved": v.assumptions_approved,
                "created_at": v.created_at.isoformat(),
            }
            for v in versions
        ],
        "variables": variables,
        "edges": edges,
        "created_at": m.created_at.isoformat(),
    }


@router.get("/models")
def list_models(
    project_id: Optional[str] = None,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("model:read")
    q = db.query(SimulationModel).filter(SimulationModel.organization_id == ctx.org_id)
    if project_id:
        q = q.filter(SimulationModel.project_id == project_id)
    models = q.order_by(SimulationModel.updated_at.desc()).all()
    return {"models": [_serialize_model(db, m) for m in models]}


class CreateModelRequest(BaseModel):
    name: Optional[str] = None
    template_key: str = "sme_pricing_growth"
    horizon_months: int = Field(default=12, ge=1, le=60)


@router.post("/projects/{project_id}/models", status_code=201)
def create_model(
    project_id: str,
    payload: CreateModelRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("model:write")
    proj = _verify_project(db, ctx.org_id, project_id)
    tpl = get_template(payload.template_key)
    m = SimulationModel(
        organization_id=ctx.org_id,
        project_id=proj.id,
        name=payload.name or tpl["name"],
        description=tpl["description"],
        template_key=tpl["template_key"],
        domain=tpl["domain"],
        created_by_user_id=ctx.user.id,
    )
    db.add(m)
    db.flush()
    val = validate_model_spec(tpl["variables"], tpl["edges"], payload.horizon_months)
    mv = ModelVersion(
        organization_id=ctx.org_id,
        model_id=m.id,
        version_number=1,
        status="draft",
        engine_version=ENGINE_VERSION,
        horizon_months=payload.horizon_months,
        validation_report_json=val,
        limitations_json=tpl["limitations"],
        created_by_user_id=ctx.user.id,
    )
    db.add(mv)
    db.flush()
    m.active_version_id = mv.id
    for v in tpl["variables"]:
        db.add(
            ModelVariable(
                organization_id=ctx.org_id,
                model_version_id=mv.id,
                variable_key=v["variable_key"],
                name=v["name"],
                description=v.get("description", ""),
                kind=v["kind"],
                unit=v.get("unit", ""),
                source=v.get("source", "assumption"),
                default_value=v.get("default_value"),
                min_value=v.get("min_value"),
                max_value=v.get("max_value"),
                confidence=v.get("confidence", "medium"),
                formula=v.get("formula"),
                position_x=v.get("position_x", 0),
                position_y=v.get("position_y", 0),
            )
        )
    for e in tpl["edges"]:
        db.add(
            ModelEdge(
                organization_id=ctx.org_id,
                model_version_id=mv.id,
                source_key=e["source_key"],
                target_key=e["target_key"],
                label=e.get("label", ""),
            )
        )
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="model.created",
        entity_type="model",
        entity_id=m.id,
        actor=ctx.user,
        metadata={"template_key": tpl["template_key"]},
        request=request,
    )
    db.commit()
    return _serialize_model(db, m)


class VariableUpdateRequest(BaseModel):
    default_value: Optional[float] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    formula: Optional[str] = None
    source: Optional[str] = None
    confidence: Optional[str] = None
    unit: Optional[str] = None
    description: Optional[str] = None


@router.patch("/models/{model_id}/variables/{variable_key}")
def update_model_variable(
    model_id: str,
    variable_key: str,
    payload: VariableUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("model:write")
    m = db.query(SimulationModel).filter(SimulationModel.id == model_id, SimulationModel.organization_id == ctx.org_id).first()
    if not m or not m.active_version_id:
        raise api_error(404, "MODEL_NOT_FOUND", "Model not found.")
    mv = db.query(ModelVersion).filter(ModelVersion.id == m.active_version_id).first()
    var = (
        db.query(ModelVariable)
        .filter(ModelVariable.model_version_id == mv.id, ModelVariable.variable_key == variable_key)
        .first()
    )
    if not var:
        raise api_error(404, "VARIABLE_NOT_FOUND", f"Variable '{variable_key}' not found.")

    # If editing a published version, clone into a new draft version to preserve immutability!
    if mv.status == "published":
        latest_num = db.query(ModelVersion).filter(ModelVersion.model_id == m.id).count()
        new_mv = ModelVersion(
            organization_id=ctx.org_id,
            model_id=m.id,
            version_number=latest_num + 1,
            status="draft",
            notes=f"Branched from v{mv.version_number} to update '{variable_key}'.",
            engine_version=ENGINE_VERSION,
            horizon_months=mv.horizon_months,
            limitations_json=mv.limitations_json,
            assumptions_approved=False,
            created_by_user_id=ctx.user.id,
        )
        db.add(new_mv)
        db.flush()
        for old_v in db.query(ModelVariable).filter(ModelVariable.model_version_id == mv.id).all():
            cloned = ModelVariable(
                organization_id=ctx.org_id,
                model_version_id=new_mv.id,
                variable_key=old_v.variable_key,
                name=old_v.name,
                description=old_v.description,
                kind=old_v.kind,
                unit=old_v.unit,
                source=old_v.source,
                default_value=old_v.default_value,
                min_value=old_v.min_value,
                max_value=old_v.max_value,
                missing_policy=old_v.missing_policy,
                owner=old_v.owner,
                confidence=old_v.confidence,
                formula=old_v.formula,
                position_x=old_v.position_x,
                position_y=old_v.position_y,
            )
            db.add(cloned)
        for old_e in db.query(ModelEdge).filter(ModelEdge.model_version_id == mv.id).all():
            db.add(
                ModelEdge(
                    organization_id=ctx.org_id,
                    model_version_id=new_mv.id,
                    source_key=old_e.source_key,
                    target_key=old_e.target_key,
                    label=old_e.label,
                )
            )
        db.flush()
        m.active_version_id = new_mv.id
        mv = new_mv
        var = (
            db.query(ModelVariable)
            .filter(ModelVariable.model_version_id == mv.id, ModelVariable.variable_key == variable_key)
            .first()
        )

    for f in ("default_value", "min_value", "max_value", "formula", "source", "confidence", "unit", "description"):
        val = getattr(payload, f)
        if val is not None:
            setattr(var, f, val)

    db.flush()
    all_vars = db.query(ModelVariable).filter(ModelVariable.model_version_id == mv.id).all()
    all_edges = db.query(ModelEdge).filter(ModelEdge.model_version_id == mv.id).all()
    report = validate_model_spec(
        [
            {
                "variable_key": x.variable_key,
                "default_value": x.default_value,
                "min_value": x.min_value,
                "max_value": x.max_value,
                "unit": x.unit,
                "source": x.source,
                "confidence": x.confidence,
                "formula": x.formula,
            }
            for x in all_vars
        ],
        [{"source_key": e.source_key, "target_key": e.target_key} for e in all_edges],
        mv.horizon_months,
    )
    mv.validation_report_json = report
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="model.variable_updated",
        entity_type="model_version",
        entity_id=mv.id,
        actor=ctx.user,
        metadata={"variable_key": variable_key, "valid": report["valid"]},
        request=request,
    )
    db.commit()
    return {"model": _serialize_model(db, m), "validation": report}


@router.post("/models/{model_id}/validate")
def validate_model_endpoint(
    model_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("model:read")
    m = db.query(SimulationModel).filter(SimulationModel.id == model_id, SimulationModel.organization_id == ctx.org_id).first()
    if not m or not m.active_version_id:
        raise api_error(404, "MODEL_NOT_FOUND", "Model not found.")
    mv = db.query(ModelVersion).filter(ModelVersion.id == m.active_version_id).first()
    all_vars = db.query(ModelVariable).filter(ModelVariable.model_version_id == mv.id).all()
    all_edges = db.query(ModelEdge).filter(ModelEdge.model_version_id == mv.id).all()
    report = validate_model_spec(
        [
            {
                "variable_key": x.variable_key,
                "default_value": x.default_value,
                "min_value": x.min_value,
                "max_value": x.max_value,
                "unit": x.unit,
                "source": x.source,
                "confidence": x.confidence,
                "formula": x.formula,
            }
            for x in all_vars
        ],
        [{"source_key": e.source_key, "target_key": e.target_key} for e in all_edges],
        mv.horizon_months,
    )
    mv.validation_report_json = report
    if report["valid"] and mv.status == "draft":
        mv.status = "validated"
    db.commit()
    return {"model_version_id": mv.id, "validation": report}


@router.post("/models/{model_id}/approve-assumptions")
def approve_model_assumptions(
    model_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("model:publish")
    m = db.query(SimulationModel).filter(SimulationModel.id == model_id, SimulationModel.organization_id == ctx.org_id).first()
    if not m or not m.active_version_id:
        raise api_error(404, "MODEL_NOT_FOUND", "Model not found.")
    mv = db.query(ModelVersion).filter(ModelVersion.id == m.active_version_id).first()
    val = validate_model_endpoint(model_id, ctx, db)["validation"]
    if not val["valid"]:
        raise api_error(400, "MODEL_INVALID", "Cannot publish/approve a model with validation errors.", details=val["errors"])
    mv.assumptions_approved = True
    mv.status = "published"
    mv.approved_by_user_id = ctx.user.id
    mv.approved_at = datetime.now(timezone.utc)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="model.assumptions_approved",
        entity_type="model_version",
        entity_id=mv.id,
        actor=ctx.user,
        metadata={"version_number": mv.version_number},
        request=request,
    )
    db.commit()
    return {"model_version_id": mv.id, "status": mv.status, "assumptions_approved": True}
