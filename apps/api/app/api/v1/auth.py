from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.deps import bearer_scheme, get_current_user, record_audit
from app.core.errors import api_error
from app.core.rate_limit import rate_limiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_token,
    generate_totp_secret,
    get_totp_uri,
    hash_password,
    sha256_hex,
    validate_password_strength,
    verify_password,
    verify_totp,
)
from app.models.entities import Organization, OrganizationMember, RevokedToken, Subscription, User


router = APIRouter(prefix="/auth", tags=["auth"])


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return f"{slug[:40] or 'org'}-{uuid.uuid4().hex[:6]}"


def _serialize_memberships(db: Session, user_id: str):
    rows = (
        db.query(OrganizationMember, Organization)
        .join(Organization, Organization.id == OrganizationMember.organization_id)
        .filter(OrganizationMember.user_id == user_id, OrganizationMember.is_active.is_(True))
        .all()
    )
    return [
        {
            "organization_id": org.id,
            "organization_name": org.name,
            "slug": org.slug,
            "role": m.role,
            "currency": org.currency,
            "is_demo": org.is_demo,
            "industry": org.industry,
        }
        for m, org in rows
    ]


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    organization_name: Optional[str] = Field(default=None, max_length=160)
    industry: Optional[str] = Field(default="General SME", max_length=100)
    currency: Optional[str] = Field(default="USD", max_length=10)

    @field_validator("email", "full_name", mode="before")
    @classmethod
    def _strip_text(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("organization_name", mode="before")
    @classmethod
    def _strip_optional(cls, v):
        if isinstance(v, str):
            s = v.strip()
            return s or None
        return v


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    totp_code: Optional[str] = Field(default=None, max_length=10)


class FirebaseLoginRequest(BaseModel):
    id_token: str = Field(min_length=10)
    full_name: Optional[str] = Field(default=None, max_length=120)
    organization_name: Optional[str] = Field(default=None, max_length=160)
    currency: Optional[str] = Field(default="USD", max_length=10)


class MfaVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=10)


class ResetPasswordRequest(BaseModel):
    email: EmailStr


class ResetConfirmRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/signup", status_code=201)
def signup(payload: SignupRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"signup:{client_ip}", max_requests=20, window_seconds=300)

    pw_err = validate_password_strength(payload.password)
    if pw_err:
        raise api_error(400, "WEAK_PASSWORD", pw_err)

    email_norm = payload.email.lower().strip()
    if db.query(User).filter(User.email == email_norm).first():
        raise api_error(409, "EMAIL_EXISTS", "An account with this email already exists.")

    verify_token = generate_opaque_token("ver")
    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        email_verified=False,
        email_verification_token_hash=sha256_hex(verify_token),
        is_active=True,
    )
    db.add(user)
    db.flush()

    memberships = []
    if payload.organization_name and payload.organization_name.strip():
        org = Organization(
            name=payload.organization_name.strip(),
            slug=_slugify(payload.organization_name),
            industry=payload.industry or "General SME",
            currency=(payload.currency or "USD").upper()[:10],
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
        db.flush()
        memberships = _serialize_memberships(db, user.id)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "EMAIL_EXISTS", "An account with this email already exists.")
    token, _, exp = create_access_token(user.id, user.email, user.token_version)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": exp.isoformat(),
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
            "mfa_enabled": user.mfa_enabled,
        },
        "memberships": memberships,
        "verification_token_dev_only": verify_token if not get_settings().is_production else None,
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"login:{client_ip}", max_requests=40, window_seconds=300)

    email_norm = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email_norm).first()
    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise api_error(401, "INVALID_CREDENTIALS", "Invalid email or password.")
    if not user.is_active:
        raise api_error(403, "ACCOUNT_DISABLED", "This account has been disabled.")

    if user.mfa_enabled:
        if not payload.totp_code or not user.mfa_secret or not verify_totp(user.mfa_secret, payload.totp_code):
            raise api_error(401, "MFA_REQUIRED", "Valid 6-digit MFA code is required.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    token, _, exp = create_access_token(user.id, user.email, user.token_version)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": exp.isoformat(),
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
            "mfa_enabled": user.mfa_enabled,
        },
        "memberships": _serialize_memberships(db, user.id),
    }


@router.post("/demo-session")
def demo_session(request: Request, db: Session = Depends(get_db)):
    """Sign into the isolated, explicitly labeled synthetic demo tenant."""
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"demo:{client_ip}", max_requests=30, window_seconds=300)

    user = db.query(User).filter(User.email == "demo@futurescape.local").first()
    if not user:
        raise api_error(404, "DEMO_UNAVAILABLE", "Synthetic demo tenant is not initialized.")
    token, _, exp = create_access_token(user.id, user.email, user.token_version)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": exp.isoformat(),
        "is_synthetic_demo": True,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
            "mfa_enabled": user.mfa_enabled,
        },
        "memberships": _serialize_memberships(db, user.id),
    }


@router.post("/firebase")
def firebase_login(payload: FirebaseLoginRequest, request: Request, db: Session = Depends(get_db)):
    """Verify a real Firebase ID token cryptographically (Email, Google, or Phone OTP).

    Uses Firebase Admin SDK with service account credentials when FIREBASE_CREDENTIALS_PATH
    is provided, or official Google Auth RS256 public-certificate verification using
    FIREBASE_PROJECT_ID when running without a service-account JSON file.
    """
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"firebase:{client_ip}", max_requests=40, window_seconds=300)

    settings = get_settings()
    project_id = (settings.FIREBASE_PROJECT_ID or "").strip()
    cred_path = (settings.FIREBASE_CREDENTIALS_PATH or "").strip()
    if not project_id:
        raise api_error(
            501,
            "FIREBASE_NOT_CONFIGURED",
            "Firebase Authentication is not configured. Set FIREBASE_PROJECT_ID in .env.",
        )

    decoded = None
    verification_mode = "google_public_certs"
    try:
        if cred_path:
            import firebase_admin
            from firebase_admin import auth as fb_auth, credentials

            if not firebase_admin._apps:
                cred = credentials.Certificate(cred_path)
                firebase_admin.initialize_app(cred, {"projectId": project_id})
            decoded = fb_auth.verify_id_token(payload.id_token, check_revoked=True)
            verification_mode = "firebase_admin_sdk"
        else:
            from google.auth.transport import requests as google_requests
            from google.oauth2 import id_token as google_id_token

            decoded = google_id_token.verify_firebase_token(
                payload.id_token,
                google_requests.Request(),
                audience=project_id,
            )
    except Exception as exc:
        raise api_error(401, "FIREBASE_INVALID_TOKEN", f"Firebase token verification failed: {exc.__class__.__name__}")

    if not decoded:
        raise api_error(401, "FIREBASE_INVALID_TOKEN", "Could not decode verified Firebase ID token.")

    # Defense-in-depth validation of audience and issuer claims
    expected_issuer = f"https://securetoken.google.com/{project_id}"
    token_aud = decoded.get("aud")
    token_iss = decoded.get("iss")
    if token_aud is not None and token_aud != project_id:
        raise api_error(401, "FIREBASE_INVALID_AUDIENCE", "Firebase token audience does not match this project.")
    if token_iss is not None and token_iss != expected_issuer:
        raise api_error(401, "FIREBASE_INVALID_ISSUER", "Firebase token issuer is invalid for this project.")

    uid = decoded.get("uid") or decoded.get("user_id") or decoded.get("sub")
    if not uid:
        raise api_error(401, "FIREBASE_MISSING_CLAIMS", "Verified Firebase token missing user UID.")

    raw_email = (decoded.get("email") or "").lower().strip()
    phone = (decoded.get("phone_number") or "").strip()
    if not raw_email:
        if phone:
            digits = re.sub(r"[^0-9]", "", phone)
            raw_email = f"phone_{digits}@phone.futurescape.local"
        else:
            raise api_error(401, "FIREBASE_MISSING_CLAIMS", "Verified Firebase token has neither email nor phone number.")

    display_name = (
        (payload.full_name or "").strip()
        or (decoded.get("name") or "").strip()
        or (phone if phone and "@phone.futurescape.local" in raw_email else raw_email.split("@")[0])
    )
    email_verified = bool(decoded.get("email_verified", bool(phone)))
    auth_method = "phone_otp" if phone and "@phone.futurescape.local" in raw_email else "firebase"

    user = db.query(User).filter(User.firebase_uid == uid).first()
    if not user:
        user = db.query(User).filter(User.email == raw_email).first()
        if user and user.firebase_uid and user.firebase_uid != uid:
            raise api_error(
                409,
                "ACCOUNT_LINK_CONFLICT",
                "This account is already linked to a different Firebase identity.",
            )

    if not user:
        user = User(
            email=raw_email,
            full_name=display_name[:120],
            firebase_uid=uid,
            email_verified=email_verified,
            is_active=True,
        )
        db.add(user)
        db.flush()
    else:
        if not user.is_active:
            raise api_error(403, "ACCOUNT_DISABLED", "This account has been disabled.")
        user.firebase_uid = uid
        user.email_verified = user.email_verified or email_verified
        if payload.full_name and payload.full_name.strip():
            user.full_name = payload.full_name.strip()[:120]

    # Create organization if requested and user doesn't have one yet
    existing_memberships = _serialize_memberships(db, user.id)
    if payload.organization_name and payload.organization_name.strip() and len(existing_memberships) == 0:
        org = Organization(
            name=payload.organization_name.strip()[:160],
            slug=_slugify(payload.organization_name),
            industry="General SME",
            currency=(payload.currency or "USD").upper()[:10],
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
            metadata={"auth_provider": auth_method, "verification_mode": verification_mode},
            request=request,
        )
        db.flush()
        existing_memberships = _serialize_memberships(db, user.id)
    elif len(existing_memberships) > 0:
        record_audit(
            db,
            organization_id=existing_memberships[0]["organization_id"],
            action="auth.firebase_login",
            entity_type="user",
            entity_id=user.id,
            actor=user,
            metadata={"auth_provider": auth_method, "verification_mode": verification_mode},
            request=request,
        )

    user.last_login_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise api_error(409, "ACCOUNT_CONFLICT", "Account creation conflicted with a concurrent request. Please retry.")

    token, _, exp = create_access_token(user.id, user.email, user.token_version)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": exp.isoformat(),
        "verification_mode": verification_mode,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
            "mfa_enabled": user.mfa_enabled,
            "firebase_uid": user.firebase_uid,
            "phone_number": phone or None,
        },
        "memberships": existing_memberships,
    }


@router.post("/logout")
def logout(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if credentials and credentials.credentials:
        try:
            payload = decode_access_token(credentials.credentials)
            jti = payload.get("jti")
            exp_ts = payload.get("exp")
            if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
                db.add(
                    RevokedToken(
                        jti=jti,
                        user_id=user.id,
                        expires_at=datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else datetime.now(timezone.utc) + timedelta(hours=2),
                    )
                )
                db.commit()
        except Exception:
            pass
    return {"status": "logged_out"}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
            "mfa_enabled": user.mfa_enabled,
            "created_at": user.created_at.isoformat(),
        },
        "memberships": _serialize_memberships(db, user.id),
    }


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = generate_totp_secret()
    user.mfa_secret = secret
    db.commit()
    return {"secret": secret, "otpauth_uri": get_totp_uri(secret, user.email)}


@router.post("/mfa/enable")
def mfa_enable(payload: MfaVerifyRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.mfa_secret or not verify_totp(user.mfa_secret, payload.code):
        raise api_error(400, "INVALID_MFA_CODE", "Invalid TOTP verification code.")
    user.mfa_enabled = True
    db.commit()
    return {"mfa_enabled": True}


@router.post("/verify-email")
def verify_email(token: str, db: Session = Depends(get_db)):
    h = sha256_hex(token)
    user = db.query(User).filter(User.email_verification_token_hash == h).first()
    if not user:
        raise api_error(400, "INVALID_VERIFICATION_TOKEN", "Invalid or expired verification token.")
    user.email_verified = True
    user.email_verification_token_hash = None
    db.commit()
    return {"email_verified": True}


@router.post("/password-reset/request")
def password_reset_request(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"pwreset:{client_ip}", max_requests=10, window_seconds=300)
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    reset_tok = None
    if user:
        reset_tok = generate_opaque_token("rst")
        user.password_reset_token_hash = sha256_hex(reset_tok)
        user.password_reset_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        db.commit()
    # Always return generic message to avoid user enumeration
    resp = {"message": "If an account exists for that email, a password reset link has been issued."}
    if reset_tok and not get_settings().is_production:
        resp["reset_token_dev_only"] = reset_tok
    return resp


@router.post("/password-reset/confirm")
def password_reset_confirm(payload: ResetConfirmRequest, db: Session = Depends(get_db)):
    pw_err = validate_password_strength(payload.new_password)
    if pw_err:
        raise api_error(400, "WEAK_PASSWORD", pw_err)
    user = db.query(User).filter(User.password_reset_token_hash == sha256_hex(payload.token)).first()
    exp = user.password_reset_expires_at if user else None
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if not user or not exp or exp < datetime.now(timezone.utc):
        raise api_error(400, "INVALID_RESET_TOKEN", "Password reset token is invalid or expired.")
    user.password_hash = hash_password(payload.new_password)
    user.password_reset_token_hash = None
    user.password_reset_expires_at = None
    user.token_version += 1  # invalidate all prior sessions
    db.commit()
    return {"status": "password_updated"}


@router.delete("/account")
def delete_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.is_active = False
    user.token_version += 1
    db.commit()
    return {"status": "account_disabled"}
