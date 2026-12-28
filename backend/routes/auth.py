"""Authentication, student profile, password management, and settings routes."""

import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Body, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import GeminiService
from ..database import IS_PERSISTENT_DB, get_db
from ..services.auth_service import (
    create_session_token,
    ensure_default_subject,
    hash_password,
    verify_password,
)
from ..services.sample_data_service import load_sample_notes_for_user, seed_demo_analytics
from .deps import get_current_user, revoke_token

router = APIRouter(prefix="/api/auth", tags=["auth"])

SESSION_TTL_DAYS = 7
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,60}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=60)
    name: str = Field(..., min_length=1, max_length=120)
    email: str = ""
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=128)


class SettingsUpdateRequest(BaseModel):
    name: str | None = None
    email: str | None = None
    daily_study_goal_hours: float | None = None
    preferred_theme: str | None = None
    gemini_api_key: str | None = None
    clear_gemini_key: bool = False


class TestGeminiRequest(BaseModel):
    api_key: Optional[str] = None
    model_name: Optional[str] = None


def _session_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=SESSION_TTL_DAYS)


def _user_payload(user: models.User) -> dict:
    gemini = GeminiService(api_key=user.gemini_api_key)
    key_source = "custom" if user.gemini_api_key else ("env" if gemini.is_configured else "none")
    return {
        "id": user.id,
        "username": user.username,
        "name": user.name,
        "email": user.email,
        "role": getattr(user, "role", "student") or "student",
        "daily_study_goal_hours": user.daily_study_goal_hours,
        "preferred_theme": user.preferred_theme,
        "has_custom_gemini_key": bool(user.gemini_api_key),
        "gemini_configured": gemini.is_configured,
        "gemini_key_source": key_source,
        "gemini_model": gemini.model_name,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _issue_session(db: Session, user: models.User) -> dict:
    """Create a fresh signed session token, ensure default subject, and return auth payload (new students start at zero)."""
    user.role = getattr(user, "role", "student") or "student"
    exp = _session_expiry()
    token = create_session_token(
        user.id, user.username, user.name, user.email, expires_at=exp, role=user.role
    )
    user.session_token = token
    user.session_expires_at = exp
    db.commit()
    db.refresh(user)
    ensure_default_subject(db, user.id)
    return {"token": token, "user": _user_payload(user)}


def _create_student_user(
    db: Session,
    username: str,
    name: str,
    email: str,
    password: str,
) -> models.User:
    """Insert a new student user row and flush to obtain its primary key."""
    user = models.User(
        username=username,
        name=name,
        email=email or f"{username}@studybuddy.local",
        role="student",
        is_active=True,
        password_hash=hash_password(password),
        session_token="pending",
        session_expires_at=_session_expiry(),
        daily_study_goal_hours=2.0,
        preferred_theme="light",
    )
    db.add(user)
    db.flush()
    return user


@router.post("/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    username = payload.username.strip().lower()
    if not USERNAME_RE.match(username):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username must be 3-60 characters using only letters, numbers, '.', '_', or '-'.",
        )
    email = payload.email.strip()
    if email and not EMAIL_RE.match(email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email address format.")

    existing = db.query(models.User).filter(models.User.username == username).first()
    if existing:
        if not IS_PERSISTENT_DB and existing.password_hash == "__ephemeral__":
            existing.name = payload.name.strip()
            if email:
                existing.email = email
            existing.password_hash = hash_password(payload.password)
            return _issue_session(db, existing)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists.")

    user = _create_student_user(db, username, payload.name.strip(), email, payload.password)
    return _issue_session(db, user)


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    username = payload.username.strip().lower()
    user = db.query(models.User).filter(models.User.username == username).first()
    if not user or user.password_hash == "__ephemeral__":
        if not IS_PERSISTENT_DB and username != "admin":
            # On ephemeral Vercel containers (no Postgres configured), allow seamless Sign In
            # activation when the container has not yet stored a password hash for this student username.
            if not USERNAME_RE.match(username):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Username must be 3-60 characters using only letters, numbers, '.', '_', or '-'.",
                )
            if len(payload.password) < 6:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Password must be at least 6 characters long.",
                )
            if user is None:
                user = _create_student_user(
                    db,
                    username,
                    (payload.username.strip() or username)[:120],
                    f"{username}@studybuddy.local",
                    payload.password,
                )
            else:
                user.password_hash = hash_password(payload.password)
                user.is_active = True
            return _issue_session(db, user)

        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is currently disabled.",
        )

    return _issue_session(db, user)


@router.post("/logout")
def logout(
    authorization: Optional[str] = Header(default=None),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if authorization and authorization.lower().startswith("bearer "):
        revoke_token(authorization.split(" ", 1)[1].strip())
    if user.session_token:
        revoke_token(user.session_token)
    user.session_token = None
    user.session_expires_at = None
    db.commit()
    return {"status": "logged_out"}


@router.get("/me")
def get_me(user: models.User = Depends(get_current_user)):
    return {"user": _user_payload(user)}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="New password must differ from current password.")

    if user.session_token:
        revoke_token(user.session_token)
    user.password_hash = hash_password(payload.new_password)
    exp = _session_expiry()
    new_token = create_session_token(
        user.id, user.username, user.name, user.email, expires_at=exp
    )
    user.session_token = new_token
    user.session_expires_at = exp
    db.commit()
    db.refresh(user)
    return {"status": "password_updated", "token": new_token, "user": _user_payload(user)}


@router.put("/settings")
def update_settings(
    payload: SettingsUpdateRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.name is not None:
        clean_name = payload.name.strip()
        if not clean_name:
            raise HTTPException(status_code=400, detail="Name cannot be empty.")
        user.name = clean_name[:120]
    if payload.email is not None:
        clean_email = payload.email.strip()
        if clean_email and not EMAIL_RE.match(clean_email):
            raise HTTPException(status_code=400, detail="Invalid email address format.")
        user.email = clean_email
    if payload.daily_study_goal_hours is not None:
        user.daily_study_goal_hours = max(0.5, min(16.0, float(payload.daily_study_goal_hours)))
    if payload.preferred_theme in {"light", "dark"}:
        user.preferred_theme = payload.preferred_theme
    if payload.clear_gemini_key:
        user.gemini_api_key = None
    elif payload.gemini_api_key is not None:
        cleaned = payload.gemini_api_key.strip()
        user.gemini_api_key = cleaned if cleaned else None

    db.commit()
    db.refresh(user)
    return {"user": _user_payload(user)}


@router.post("/test-gemini")
def test_gemini(
    payload: Optional[TestGeminiRequest] = Body(default=None),
    user: models.User = Depends(get_current_user),
):
    candidate_key = payload.api_key.strip() if payload and payload.api_key else None
    candidate_model = payload.model_name.strip() if payload and payload.model_name else None
    gemini = GeminiService(api_key=candidate_key or user.gemini_api_key, model_name=candidate_model)
    return gemini.test_connection()


@router.post("/load-samples")
def load_samples(
    include_demo_analytics: bool = False,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if include_demo_analytics:
        return seed_demo_analytics(db, user.id)
    added = load_sample_notes_for_user(db, user.id)
    return {"status": "ok", "added_documents": added}
