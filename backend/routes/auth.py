"""Authentication, student profile, password management, and settings routes."""

import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import GeminiService
from ..database import get_db
from ..services.auth_service import (
    create_session_token,
    ensure_default_subject,
    hash_password,
    verify_password,
)
from ..services.sample_data_service import load_sample_notes_for_user, seed_demo_analytics
from .deps import get_current_user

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
        "role": getattr(user, "role", "student"),
        "is_active": getattr(user, "is_active", True),
        "daily_study_goal_hours": user.daily_study_goal_hours,
        "preferred_theme": user.preferred_theme,
        "has_custom_gemini_key": bool(user.gemini_api_key),
        "gemini_configured": gemini.is_configured,
        "gemini_key_source": key_source,
        "gemini_model": gemini.model_name,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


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
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already exists.")

    token = create_session_token()
    user = models.User(
        username=username,
        name=payload.name.strip(),
        email=email or f"{username}@studybuddy.local",
        is_active=True,
        password_hash=hash_password(payload.password),
        session_token=token,
        session_expires_at=_session_expiry(),
        daily_study_goal_hours=2.0,
        preferred_theme="light",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    ensure_default_subject(db, user.id)
    return {"token": token, "user": _user_payload(user)}


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    username = payload.username.strip().lower()
    user = db.query(models.User).filter(models.User.username == username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been suspended. Please contact an administrator.",
        )

    token = create_session_token()
    user.session_token = token
    user.session_expires_at = _session_expiry()
    db.commit()
    db.refresh(user)
    ensure_default_subject(db, user.id)
    return {"token": token, "user": _user_payload(user)}


@router.post("/demo-login")
def demo_login(db: Session = Depends(get_db)):
    """One-click sign-in as the default demo student account."""
    user = db.query(models.User).filter(models.User.username == "student").first()
    if not user:
        user = models.User(
            username="student",
            name="Alex Student",
            email="student@studybuddy.local",
            role="student",
            is_active=True,
            password_hash=hash_password("studybuddy123"),
            daily_study_goal_hours=2.5,
            preferred_theme="light",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    if not getattr(user, "is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Demo student account is suspended.")

    token = user.session_token or create_session_token()
    user.session_token = token
    user.session_expires_at = _session_expiry()
    db.commit()
    db.refresh(user)
    ensure_default_subject(db, user.id)
    return {"token": token, "user": _user_payload(user)}


@router.post("/admin-login")
def admin_login(db: Session = Depends(get_db)):
    """Sign-in helper for the default Study Buddy admin account."""
    user = db.query(models.User).filter(models.User.username == "admin").first()
    if not user:
        user = models.User(
            username="admin",
            name="Study Buddy Admin",
            email="admin@studybuddy.local",
            role="admin",
            is_active=True,
            password_hash=hash_password("admin123"),
            daily_study_goal_hours=2.0,
            preferred_theme="light",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    token = user.session_token or create_session_token()
    user.session_token = token
    user.session_expires_at = _session_expiry()
    db.commit()
    db.refresh(user)
    ensure_default_subject(db, user.id)
    return {"token": token, "user": _user_payload(user)}


@router.post("/logout")
def logout(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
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

    user.password_hash = hash_password(payload.new_password)
    new_token = create_session_token()
    user.session_token = new_token
    user.session_expires_at = _session_expiry()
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
