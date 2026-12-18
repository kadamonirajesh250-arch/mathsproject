"""Simple student authentication and account initialization helpers."""

import hashlib
import hmac
import secrets
from sqlalchemy.orm import Session

from .. import models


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


def create_session_token() -> str:
    return secrets.token_urlsafe(32)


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
