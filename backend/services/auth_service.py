"""Simple student authentication and account initialization helpers."""

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from .. import models


def _session_secret() -> bytes:
    raw = (
        os.getenv("SESSION_SECRET")
        or os.getenv("VERCEL_PROJECT_ID")
        or "studybuddy-default-session-secret-v1"
    )
    return hashlib.sha256(raw.encode("utf-8")).digest()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt$hash string."""
    if not stored_hash or "$" not in stored_hash:
        return False
    salt, expected = stored_hash.split("$", 1)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return hmac.compare_digest(dk.hex(), expected)


def create_session_token(
    user_id: Optional[int] = None,
    username: Optional[str] = None,
    name: Optional[str] = None,
    email: Optional[str] = None,
    role: str = "learner",
    expires_at: Optional[datetime] = None,
) -> str:
    if user_id is None or not username:
        return secrets.token_urlsafe(32)
    exp_ts = int((expires_at or datetime.now(timezone.utc)).timestamp())
    clean_role = "educator" if role == "educator" else "learner"
    payload = {
        "uid": int(user_id),
        "uname": username,
        "name": name or username,
        "email": email or "",
        "role": clean_role,
        "exp": exp_ts,
        "jti": secrets.token_hex(8),
    }
    encoded = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = _b64url_encode(hmac.new(_session_secret(), encoded.encode("ascii"), hashlib.sha256).digest())
    return f"sb1.{encoded}.{sig}"


def verify_signed_session_token(raw_token: str) -> Optional[Dict[str, Any]]:
    """Verify an sb1.<payload>.<sig> token and return its claims if valid and unexpired."""
    if not raw_token or not raw_token.startswith("sb1."):
        return None
    parts = raw_token.split(".")
    if len(parts) != 3:
        return None
    _, encoded, sig = parts
    expected_sig = _b64url_encode(hmac.new(_session_secret(), encoded.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected_sig):
        return None
    try:
        claims = json.loads(_b64url_decode(encoded).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(claims, dict) or not claims.get("uname"):
        return None
    exp_ts = claims.get("exp")
    if isinstance(exp_ts, (int, float)) and datetime.now(timezone.utc).timestamp() > float(exp_ts):
        claims["_expired"] = True
    return claims


def ensure_default_subject(db: Session, user_id: int) -> models.Subject:
    """Ensure the user has at least one versatile 'General' subject (no hardcoded 10 modules)."""
    subject = (
        db.query(models.Subject)
        .filter(models.Subject.user_id == user_id)
        .order_by(models.Subject.id.asc())
        .first()
    )
    if not subject:
        subject = models.Subject(
            user_id=user_id,
            name="General",
            color="#4f46e5",
            description="General study workspace for notes, PDFs, and topics across any subject.",
        )
        db.add(subject)
        db.commit()
        db.refresh(subject)
    return subject
