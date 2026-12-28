"""Shared FastAPI dependencies for authentication, session expiry, and AI client resolution."""

from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import GeminiService
from ..database import IS_PERSISTENT_DB, get_db
from ..services.auth_service import ensure_default_subject, verify_signed_session_token

_REVOKED_TOKENS: set[str] = set()


def revoke_token(raw_token: str) -> None:
    if raw_token:
        _REVOKED_TOKENS.add(raw_token)


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> models.User:
    """Resolve authenticated student from Bearer token or query token, checking expiry and active status."""
    raw_token = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif token:
        raw_token = token.strip()

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )

    if raw_token in _REVOKED_TOKENS:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token. Please sign in again.",
        )

    # First check direct DB token match (works for both legacy and signed tokens on single DB)
    user = db.query(models.User).filter(models.User.session_token == raw_token).first()
    if user:
        if not getattr(user, "is_active", True):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your account is currently disabled.",
            )
        expires_at = getattr(user, "session_expires_at", None)
        if expires_at is not None:
            exp_utc = expires_at.replace(tzinfo=timezone.utc) if expires_at.tzinfo is None else expires_at
            if datetime.now(timezone.utc) > exp_utc:
                user.session_token = None
                user.session_expires_at = None
                db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session expired. Please sign in again.",
                )
        return user

    # Verify stateless HMAC-signed session token (handles multi-container Vercel serverless)
    claims = verify_signed_session_token(raw_token)
    if claims:
        if claims.get("_expired"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired. Please sign in again.",
            )

        if not IS_PERSISTENT_DB:
            uname = str(claims.get("uname") or "").strip().lower()
            existing_user = db.query(models.User).filter(models.User.username == uname).first()
            exp_ts = claims.get("exp")
            exp_dt = (
                datetime.fromtimestamp(float(exp_ts), tz=timezone.utc)
                if isinstance(exp_ts, (int, float))
                else None
            )
            if existing_user:
                if not getattr(existing_user, "is_active", True):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Your account is currently disabled.",
                    )
                if existing_user.session_token != raw_token or existing_user.session_expires_at != exp_dt:
                    existing_user.session_token = raw_token
                    existing_user.session_expires_at = exp_dt
                    try:
                        db.commit()
                        db.refresh(existing_user)
                    except Exception:
                        db.rollback()
                try:
                    ensure_default_subject(db, existing_user.id)
                except Exception:
                    db.rollback()
                return existing_user

            # Materialize user in ephemeral serverless container so requests succeed across cold containers
            token_role = "admin" if claims.get("role") == "admin" else "student"
            new_user = models.User(
                username=uname,
                name=str(claims.get("name") or uname),
                email=str(claims.get("email") or f"{uname}@studybuddy.local"),
                role=token_role,
                is_active=True,
                password_hash="__ephemeral__",
                session_token=raw_token,
                session_expires_at=exp_dt,
                daily_study_goal_hours=2.0,
                preferred_theme="light",
            )
            try:
                db.add(new_user)
                db.commit()
                db.refresh(new_user)
            except IntegrityError:
                db.rollback()
                existing_user = db.query(models.User).filter(models.User.username == uname).first()
                if existing_user:
                    return existing_user
                raise
            try:
                ensure_default_subject(db, new_user.id)
            except Exception:
                db.rollback()
            return new_user

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired session token. Please sign in again.",
    )


def get_admin_user(user: models.User = Depends(get_current_user)) -> models.User:
    """Restrict route access to authenticated administrator accounts."""
    if getattr(user, "role", "student") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return user


def get_gemini_for_user(user: models.User) -> GeminiService:
    return GeminiService(api_key=user.gemini_api_key)
