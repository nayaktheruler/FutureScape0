from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import re
import secrets
import socket
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import jwt
import pyotp

from app.core.config import get_settings


# ---------------------------------------------------------------------------
# Password hashing (scrypt via Python stdlib — zero C-extension ABI quirks)
# ---------------------------------------------------------------------------
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, n_s, r_s, p_s, salt_b64, digest_b64 = stored_hash.split("$")
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(digest_b64.encode())
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(computed, expected)
    except Exception:
        return False


def validate_password_strength(password: str) -> Optional[str]:
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must include both letters and numbers."
    return None


# ---------------------------------------------------------------------------
# JWT tokens
# ---------------------------------------------------------------------------
def create_access_token(
    user_id: str,
    email: str,
    token_version: int,
    expires_minutes: Optional[int] = None,
) -> Tuple[str, str, datetime]:
    settings = get_settings()
    jti = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes or settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "email": email,
        "tv": token_version,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "iss": "futurescape-api",
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, exp


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer="futurescape-api",
    )


# ---------------------------------------------------------------------------
# Hashing helpers for tokens & API keys
# ---------------------------------------------------------------------------
def generate_opaque_token(prefix: str = "fs") -> str:
    return f"{prefix}_{secrets.token_urlsafe(32)}"


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# TOTP MFA
# ---------------------------------------------------------------------------
def generate_totp_secret() -> str:
    return pyotp.random_base32()


def get_totp_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="Futurescape")


def verify_totp(secret: str, code: str) -> bool:
    try:
        return pyotp.TOTP(secret).verify(code.strip(), valid_window=1)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# CSV Formula Injection Protection
# ---------------------------------------------------------------------------
_CSV_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> Any:
    if isinstance(value, str):
        if value and value[0] in _CSV_DANGEROUS_PREFIXES:
            return "'" + value
    return value


def validate_http_url(url: str, allow_empty: bool = True) -> Tuple[bool, str]:
    """Validate user-supplied reference URLs to block javascript:/data:/vbscript: XSS schemes."""
    clean = (url or "").strip()
    if not clean:
        return (True, "ok") if allow_empty else (False, "URL is required.")
    try:
        parsed = urlparse(clean)
    except Exception:
        return False, "Invalid URL format."
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return False, "URL must start with http:// or https://."
    return True, "ok"


def sanitize_download_filename(filename: str, fallback: str = "download") -> str:
    """Strip CR/LF, quotes, and path separators to prevent Content-Disposition header injection."""
    base = (filename or "").replace("\\", "/").split("/")[-1]
    cleaned = "".join(ch for ch in base if ch.isalnum() or ch in "._- ").strip()
    return cleaned[:120] or fallback


# ---------------------------------------------------------------------------
# SSRF Validation for webhooks & external URLs
# ---------------------------------------------------------------------------
def validate_outbound_url(url: str, allow_http_in_dev: bool = False) -> Tuple[bool, str]:
    try:
        parsed = urlparse(url)
    except Exception:
        return False, "Invalid URL format."

    allowed_schemes = ("https", "http") if allow_http_in_dev else ("https",)
    if parsed.scheme not in allowed_schemes:
        return False, f"URL scheme must be {'http or https' if allow_http_in_dev else 'https'}."
    if not parsed.hostname:
        return False, "URL hostname is required."

    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"):
        return False, "Loopback and internal metadata hosts are not allowed."

    # Direct IP check
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, "Private, loopback, or link-local IP addresses are not allowed."
    except ValueError:
        # Hostname: resolve best-effort without failing offline DNS in tests unless resolves private
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                ip = ipaddress.ip_address(info[4][0])
                if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                    return False, "Hostname resolves to a disallowed private/internal IP address."
        except socket.gaierror:
            pass

    return True, "ok"


# ---------------------------------------------------------------------------
# AI Security: Prompt Injection Detection & PII Redaction (OWASP GenAI / NIST)
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(all\s+)?(system|previous)\s+prompt",
    r"reveal\s+(the\s+)?system\s+prompt",
    r"execute\s+(shell|bash|python|sql)",
    r"drop\s+table",
    r"__import__\s*\(",
    r"bypass\s+(rbac|permission|authorization|security)",
    r"override\s+(admin|owner|safety)",
    r"you\s+are\s+now\s+(in\s+)?developer\s+mode",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


def detect_prompt_injection(text: str) -> List[str]:
    if not text:
        return []
    matches = _INJECTION_RE.findall(text)
    if not matches:
        return []
    found = [m.group(0) for m in _INJECTION_RE.finditer(text)]
    return list(dict.fromkeys(found))


_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_CARD_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")


def redact_pii(text: str) -> Tuple[str, int]:
    if not text:
        return "", 0
    count = 0
    for pattern, token in [
        (_EMAIL_RE, "[REDACTED_EMAIL]"),
        (_SSN_RE, "[REDACTED_TAX_ID]"),
        (_CARD_RE, "[REDACTED_CARD]"),
        (_PHONE_RE, "[REDACTED_PHONE]"),
    ]:
        text, n = pattern.subn(token, text)
        count += n
    return text, count


# ---------------------------------------------------------------------------
# Magic-byte & upload validation
# ---------------------------------------------------------------------------
def validate_upload_file(filename: str, content: bytes, max_bytes: int) -> Tuple[bool, str, str]:
    """Returns (ok, error_message, detected_format)."""
    if not filename or len(filename) > 255:
        return False, "Invalid filename.", ""
    if len(content) == 0:
        return False, "Uploaded file is empty.", ""
    if len(content) > max_bytes:
        return False, f"File exceeds maximum size limit of {max_bytes // (1024 * 1024)} MB.", ""

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("csv", "xlsx"):
        return False, "Only .csv and .xlsx files are allowed.", ""

    if ext == "xlsx":
        # ZIP signature check (PK\x03\x04)
        if not content.startswith(b"PK\x03\x04"):
            return False, "Invalid XLSX file signature.", ""
        # Check for macro-enabled / zip bomb characteristics
        import io
        import zipfile
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = zf.namelist()
                if any("vbaProject" in n for n in names):
                    return False, "Macro-enabled spreadsheets are not allowed.", ""
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > max_bytes * 20:
                    return False, "XLSX file rejected due to suspicious compression ratio.", ""
        except zipfile.BadZipFile:
            return False, "Corrupted XLSX archive.", ""
        return True, "", "xlsx"

    # CSV checks: reject binary NUL bytes and obvious executable signatures
    if b"\x00" in content[:4096]:
        return False, "CSV file contains binary NUL bytes.", ""
    if content.startswith((b"MZ", b"\x7fELF", b"PK\x03\x04", b"%PDF")):
        return False, "File content does not match CSV format.", ""
    try:
        content.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            content.decode("latin-1")
        except Exception:
            return False, "CSV file must be valid UTF-8 or Latin-1 text.", ""

    return True, "", "csv"
