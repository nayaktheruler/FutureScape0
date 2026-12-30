from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import AuthContext, get_auth_context, get_current_user, record_audit
from app.core.errors import api_error
from app.core.rbac import ROLE_DEFINITIONS, ROLE_PERMISSIONS
from app.core.security import generate_opaque_token, sha256_hex
from app.models.entities import Invitation, Organization, OrganizationMember, Subscription, User


router = APIRouter(prefix="/organizations", tags=["organizations"])


class OrgCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    industry: str = Field(default="General SME", max_length=100)
    company_size: str = Field(default="11-50", max_length=50)
    currency: str = Field(default="USD", max_length=10)
    timezone: str = Field(default="UTC", max_length=64)
    default_horizon_months: int = Field(default=12, ge=1, le=60)


class OrgUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    industry: Optional[str] = Field(default=None, max_length=100)
    company_size: Optional[str] = Field(default=None, max_length=50)
    currency: Optional[str] = Field(default=None, max_length=10)
    timezone: Optional[str] = Field(default=None, max_length=64)
    default_horizon_months: Optional[int] = Field(default=None, ge=1, le=60)
    retention_days: Optional[int] = Field(default=None, ge=30, le=3650)
    ai_external_consent: Optional[bool] = None
    ai_redact_pii: Optional[bool] = None
    require_mfa_admins: Optional[bool] = None
    feature_flags: Optional[Dict[str, Any]] = None


class InviteRequest(BaseModel):
    email: EmailStr
    role: str = Field(default="analyst")


class AcceptInviteRequest(BaseModel):
    token: str = Field(min_length=8)


class RoleUpdateRequest(BaseModel):
    role: str


@router.get("/roles")
def list_roles():
    return {"roles": ROLE_DEFINITIONS}


@router.post("", status_code=201)
def create_organization(
    payload: OrgCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-")[:40] or "org"
    org = Organization(
        name=payload.name.strip(),
        slug=f"{slug}-{uuid.uuid4().hex[:6]}",
        industry=payload.industry,
        company_size=payload.company_size,
        currency=payload.currency.upper()[:10],
        timezone=payload.timezone,
        default_horizon_months=payload.default_horizon_months,
        is_demo=False,
    )
    db.add(org)
    db.flush()
    db.add(OrganizationMember(organization_id=org.id, user_id=user.id, role="owner", is_active=True))
    db.add(Subscription(organization_id=org.id, plan="starter", status="active"))
    record_audit(
        db,
        organization_id=org.id,
        action="organization.created",
        entity_type="organization",
        entity_id=org.id,
        actor=user,
        metadata={"name": org.name},
        request=request,
    )
    db.commit()
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "industry": org.industry,
        "company_size": org.company_size,
        "currency": org.currency,
        "timezone": org.timezone,
        "default_horizon_months": org.default_horizon_months,
        "is_demo": org.is_demo,
        "role": "owner",
    }


@router.get("/current")
def get_current_organization(ctx: AuthContext = Depends(get_auth_context)):
    org = ctx.organization
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "industry": org.industry,
        "company_size": org.company_size,
        "currency": org.currency,
        "timezone": org.timezone,
        "default_horizon_months": org.default_horizon_months,
        "is_demo": org.is_demo,
        "retention_days": org.retention_days,
        "ai_external_consent": org.ai_external_consent,
        "ai_redact_pii": org.ai_redact_pii,
        "require_mfa_admins": org.require_mfa_admins,
        "feature_flags": org.feature_flags_json or {},
        "my_role": ctx.role,
        "my_permissions": sorted(ROLE_PERMISSIONS.get(ctx.role, set())),
    }


@router.get("/{org_id}")
def get_organization_by_id(org_id: str, ctx: AuthContext = Depends(get_auth_context)):
    if org_id != ctx.org_id:
        raise api_error(403, "TENANT_ACCESS_DENIED", "Cross-tenant organization access is denied.")
    return get_current_organization(ctx)


@router.patch("/current")
def update_current_organization(
    payload: OrgUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("org:write")
    org = ctx.organization
    changed = {}
    for field in ("name", "industry", "company_size", "currency", "timezone", "default_horizon_months", "retention_days", "ai_external_consent", "ai_redact_pii", "require_mfa_admins"):
        val = getattr(payload, field)
        if val is not None:
            setattr(org, field, val)
            changed[field] = val
    if payload.feature_flags is not None:
        org.feature_flags_json = payload.feature_flags
        changed["feature_flags"] = payload.feature_flags
    record_audit(
        db,
        organization_id=org.id,
        action="organization.updated",
        entity_type="organization",
        entity_id=org.id,
        actor=ctx.user,
        metadata={"changed": changed},
        request=request,
    )
    db.commit()
    return get_current_organization(ctx)


@router.get("/current/members")
def list_members(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("member:read")
    rows = (
        db.query(OrganizationMember, User)
        .join(User, User.id == OrganizationMember.user_id)
        .filter(OrganizationMember.organization_id == ctx.org_id)
        .order_by(OrganizationMember.joined_at.asc())
        .all()
    )
    return {
        "members": [
            {
                "id": m.id,
                "user_id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": m.role,
                "is_active": m.is_active,
                "mfa_enabled": u.mfa_enabled,
                "joined_at": m.joined_at.isoformat(),
            }
            for m, u in rows
        ]
    }


@router.patch("/current/members/{member_id}")
def update_member_role(
    member_id: str,
    payload: RoleUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("member:write")
    if payload.role not in ROLE_PERMISSIONS:
        raise api_error(400, "INVALID_ROLE", f"Unknown role '{payload.role}'.")
    member = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.id == member_id, OrganizationMember.organization_id == ctx.org_id)
        .first()
    )
    if not member:
        raise api_error(404, "MEMBER_NOT_FOUND", "Member not found in this organization.")
    if payload.role == "owner" and ctx.role != "owner":
        raise api_error(403, "OWNER_REQUIRED", "Only an Owner can assign the Owner role.")
    old_role = member.role
    member.role = payload.role
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="member.role_updated",
        entity_type="organization_member",
        entity_id=member.id,
        actor=ctx.user,
        metadata={"old_role": old_role, "new_role": payload.role, "target_user_id": member.user_id},
        request=request,
    )
    db.commit()
    return {"id": member.id, "role": member.role}


@router.get("/current/invitations")
def list_invitations(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ctx.require("member:read")
    invs = (
        db.query(Invitation)
        .filter(Invitation.organization_id == ctx.org_id)
        .order_by(Invitation.created_at.desc())
        .all()
    )
    return {
        "invitations": [
            {
                "id": i.id,
                "email": i.email,
                "role": i.role,
                "status": i.status,
                "expires_at": i.expires_at.isoformat(),
                "created_at": i.created_at.isoformat(),
            }
            for i in invs
        ]
    }


@router.post("/current/invitations", status_code=201)
def create_invitation(
    payload: InviteRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    ctx.require("member:invite")
    if payload.role not in ROLE_PERMISSIONS:
        raise api_error(400, "INVALID_ROLE", f"Unknown role '{payload.role}'.")
    if payload.role == "owner" and ctx.role != "owner":
        raise api_error(403, "OWNER_REQUIRED", "Only an Owner can invite another Owner.")

    raw_token = generate_opaque_token("inv")
    inv = Invitation(
        organization_id=ctx.org_id,
        email=payload.email.lower().strip(),
        role=payload.role,
        token_hash=sha256_hex(raw_token),
        status="pending",
        invited_by_user_id=ctx.user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(inv)
    record_audit(
        db,
        organization_id=ctx.org_id,
        action="member.invited",
        entity_type="invitation",
        entity_id=inv.id,
        actor=ctx.user,
        metadata={"email": inv.email, "role": inv.role},
        request=request,
    )
    db.commit()
    return {
        "id": inv.id,
        "email": inv.email,
        "role": inv.role,
        "status": inv.status,
        "invite_token": raw_token,
        "expires_at": inv.expires_at.isoformat(),
    }


@router.post("/invitations/accept")
def accept_invitation(
    payload: AcceptInviteRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    h = sha256_hex(payload.token.strip())
    inv = db.query(Invitation).filter(Invitation.token_hash == h).first()
    if not inv or inv.status != "pending":
        raise api_error(400, "INVALID_INVITATION", "Invitation token is invalid or already used.")
    exp = inv.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        inv.status = "expired"
        db.commit()
        raise api_error(400, "INVITATION_EXPIRED", "This invitation has expired.")
    if inv.email.lower() != user.email.lower():
        raise api_error(403, "INVITATION_EMAIL_MISMATCH", "This invitation was issued for a different email address.")

    existing = (
        db.query(OrganizationMember)
        .filter(OrganizationMember.organization_id == inv.organization_id, OrganizationMember.user_id == user.id)
        .first()
    )
    if existing:
        existing.is_active = True
        existing.role = inv.role
    else:
        db.add(OrganizationMember(organization_id=inv.organization_id, user_id=user.id, role=inv.role, is_active=True))

    inv.status = "accepted"
    inv.accepted_at = datetime.now(timezone.utc)
    record_audit(
        db,
        organization_id=inv.organization_id,
        action="member.invitation_accepted",
        entity_type="invitation",
        entity_id=inv.id,
        actor=user,
        metadata={"role": inv.role},
        request=request,
    )
    db.commit()
    return {"organization_id": inv.organization_id, "role": inv.role, "status": "accepted"}
