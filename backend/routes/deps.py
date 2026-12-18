"""Shared FastAPI dependencies for authentication, session expiry, and AI client resolution."""

from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import GeminiService
from ..database import get_db


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> models.User:
    """Resolve authenticated user from Bearer token or query token, checking expiry and active status."""
    raw_token = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif token:
        raw_token = token.strip()

    if raw_token:
        user = db.query(models.User).filter(models.User.session_token == raw_token).first()
        if user:
            if not getattr(user, "is_active", True):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Your account has been suspended by an administrator.",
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token. Please sign in again.",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required. Please sign in.",
    )


def get_gemini_for_user(user: models.User) -> GeminiService:
    return GeminiService(api_key=user.gemini_api_key)


def get_admin_user(user: models.User = Depends(get_current_user)) -> models.User:
    """Require an authenticated user with admin role."""
    if getattr(user, "role", "student") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required.",
        )
    return user
