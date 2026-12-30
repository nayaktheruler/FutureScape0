from __future__ import annotations

from typing import Optional

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import api_error, get_correlation_id
from app.core.rbac import has_permission
from app.core.security import decode_access_token
from app.models.entities import AuditEvent, Organization, OrganizationMember, RevokedToken, User


bearer_scheme = HTTPBearer(auto_error=False)


def record_audit(
    db: Session,
    *,
    organization_id: str,
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    actor: Optional[User] = None,
    metadata: Optional[dict] = None,
    request: Optional[Request] = None,
) -> AuditEvent:
    ip = ""
    corr = ""
    if request is not None:
        ip = request.client.host if request.client else ""
        corr = get_correlation_id(request)
    ev = AuditEvent(
        organization_id=organization_id,
        actor_user_id=actor.id if actor else None,
        actor_email=actor.email if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        metadata_json=metadata or {},
        ip_address=ip,
        correlation_id=corr,
    )
    db.add(ev)
    db.flush()
    return ev


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise api_error(401, "AUTH_REQUIRED", "Authentication token is required.")

    token = credentials.credentials
    try:
        payload = decode_access_token(token)
    except Exception:
        raise api_error(401, "INVALID_TOKEN", "Authentication token is invalid or expired.")

    jti = payload.get("jti")
    user_id = payload.get("sub")
    token_version = payload.get("tv")
    if not jti or not user_id:
        raise api_error(401, "INVALID_TOKEN", "Malformed authentication token.")

    revoked = db.query(RevokedToken).filter(RevokedToken.jti == jti).first()
    if revoked is not None:
        raise api_error(401, "TOKEN_REVOKED", "This session has been revoked. Please sign in again.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise api_error(401, "ACCOUNT_DISABLED", "Account not found or disabled.")
    if token_version != user.token_version:
        raise api_error(401, "SESSION_INVALIDATED", "Session invalidated. Please sign in again.")

    return user


class AuthContext:
    def __init__(self, user: User, organization: Organization, membership: OrganizationMember):
        self.user = user
        self.organization = organization
        self.membership = membership
        self.role = membership.role
        self.org_id = organization.id

    def can(self, permission: str) -> bool:
        return has_permission(self.role, permission)

    def require(self, permission: str) -> None:
        if not self.can(permission):
            raise api_error(
                403,
                "PERMISSION_DENIED",
                f"Role '{self.role}' does not have required permission '{permission}'.",
            )


def get_auth_context(
    user: User = Depends(get_current_user),
    x_organization_id: Optional[str] = Header(default=None, alias="X-Organization-Id"),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve organization strictly from database membership.

    Even if a client passes X-Organization-Id, access is granted ONLY if the
    verified user holds an active membership row in that exact organization.
    """
    q = db.query(OrganizationMember).filter(
        OrganizationMember.user_id == user.id,
        OrganizationMember.is_active.is_(True),
    )
    if x_organization_id:
        membership = q.filter(OrganizationMember.organization_id == x_organization_id).first()
        if not membership:
            raise api_error(403, "TENANT_ACCESS_DENIED", "You do not have access to this organization.")
    else:
        membership = q.order_by(OrganizationMember.joined_at.asc()).first()
        if not membership:
            raise api_error(403, "NO_ORGANIZATION", "You do not belong to any organization yet.")

    org = db.query(Organization).filter(Organization.id == membership.organization_id).first()
    if not org:
        raise api_error(404, "ORG_NOT_FOUND", "Organization not found.")

    return AuthContext(user=user, organization=org, membership=membership)
