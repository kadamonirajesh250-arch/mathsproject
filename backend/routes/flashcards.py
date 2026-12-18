"""Flashcards routes: generation from stored documents/topics, spaced repetition review, favorites, and CSV/JSON export."""

import csv
import io
import json
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services.adaptive_service import get_or_create_topic, record_flashcard_review
from ..services.auth_service import ensure_default_subject
from .deps import get_current_user, get_gemini_for_user

router = APIRouter(prefix="/api/flashcards", tags=["flashcards"])


class GenerateFlashcardsRequest(BaseModel):
    document_id: Optional[int] = None
    document_ids: List[int] = []
    module_name: str = ""
    topic_name: str = ""
    count: int = 6


class CreateFlashcardRequest(BaseModel):
    front: str
    back: str
    topic_name: str = "General"
    module_name: str = "General"
    difficulty: str = "Medium"


class ReviewFlashcardRequest(BaseModel):
    ease_rating: str  # Easy, Medium, Difficult


def _serialize_card(c: models.Flashcard) -> dict:
    now = datetime.now(timezone.utc)
    is_due = True
    if c.next_revision_at:
        is_due = c.next_revision_at.replace(tzinfo=timezone.utc) <= now
    return {
        "id": c.id,
        "subject_id": c.subject_id,
        "document_id": c.document_id,
        "module_name": c.module_name,
        "topic_name": c.topic_name,
        "front": c.front,
        "back": c.back,
        "difficulty": c.difficulty,
        "ease_rating": c.ease_rating,
        "is_favorite": c.is_favorite,
        "attempts": c.attempts,
        "interval_days": c.interval_days,
        "is_due": is_due,
        "next_revision_at": c.next_revision_at.isoformat() if c.next_revision_at else None,
        "created_at": c.created_at.isoformat(),
    }


@router.get("")
def list_flashcards(
    topic: Optional[str] = None,
    favorites_only: bool = False,
    due_only: bool = False,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Flashcard).filter(models.Flashcard.user_id == user.id)
    if topic and topic != "All":
        query = query.filter(models.Flashcard.topic_name.ilike(f"%{topic}%"))
    if favorites_only:
        query = query.filter(models.Flashcard.is_favorite == True)  # noqa: E712

    cards = query.all()
    serialized = [_serialize_card(c) for c in cards]
    if due_only:
        serialized = [c for c in serialized if c["is_due"] or c["ease_rating"] == "Difficult"]

    def sort_key(item: dict):
        diff_rank = 0 if item["ease_rating"] == "Difficult" else (1 if item["is_due"] else 2)
        return (diff_rank, item["interval_days"], -item["id"])

    serialized.sort(key=sort_key)
    return {"flashcards": serialized}


@router.post("/generate")
def generate_flashcards(
    payload: GenerateFlashcardsRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    selected_ids: List[int] = [int(i) for i in (payload.document_ids or []) if i]
    if payload.document_id and payload.document_id not in selected_ids:
        selected_ids.append(int(payload.document_id))

    docs: List[models.Document] = []
    if selected_ids:
        docs = (
            db.query(models.Document)
            .filter(models.Document.user_id == user.id, models.Document.id.in_(selected_ids))
            .all()
        )
    else:
        docs = db.query(models.Document).filter(models.Document.user_id == user.id).all()

    subj = None
    if docs:
        subj = db.query(models.Subject).filter(models.Subject.id == docs[0].subject_id).first()
    if not subj:
        subj = ensure_default_subject(db, user.id)

    per_doc_limit = max(2500, 18000 // max(1, len(docs)))
    source_text = "\n\n".join(f"[{d.title}]\n{d.extracted_text[:per_doc_limit]}" for d in docs)

    topic_name = payload.topic_name.strip()
    if not topic_name and docs:
        first_topics = json.loads(docs[0].extracted_topics_json or "[]")
        topic_name = first_topics[0] if first_topics else docs[0].title
    topic_name = topic_name or "General Study Concepts"
    module_name = payload.module_name.strip() or subj.name

    gemini = get_gemini_for_user(user)
    res = gemini.generate_flashcards(
        source_text=source_text,
        topic_name=topic_name,
        module_name=module_name,
        count=max(2, min(15, payload.count)),
    )

    created = []
    for item in res.get("flashcards", []):
        t_name = item.get("topic_name") or topic_name
        topic_obj = get_or_create_topic(db, subj.id, t_name, module_name)
        card = models.Flashcard(
            user_id=user.id,
            subject_id=subj.id,
            document_id=docs[0].id if len(docs) == 1 else None,
            topic_id=topic_obj.id,
            module_name=module_name,
            topic_name=topic_obj.name,
            front=item.get("front", ""),
            back=item.get("back", ""),
            difficulty=item.get("difficulty", "Medium"),
        )
        db.add(card)
        created.append(card)

    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=subj.id,
            activity_type="flashcards",
            duration_minutes=10.0,
            notes=f"Generated {len(created)} flashcards on {topic_name}",
        )
    )
    db.commit()
    for c in created:
        db.refresh(c)

    return {
        "ai_provider": res.get("ai_provider", "gemini"),
        "ai_error": res.get("ai_error"),
        "flashcards": [_serialize_card(c) for c in created],
    }


@router.post("")
def create_flashcard(
    payload: CreateFlashcardRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    subj = ensure_default_subject(db, user.id)
    topic_obj = get_or_create_topic(db, subj.id, payload.topic_name, payload.module_name)
    card = models.Flashcard(
        user_id=user.id,
        subject_id=subj.id,
        topic_id=topic_obj.id,
        module_name=payload.module_name or subj.name,
        topic_name=topic_obj.name,
        front=payload.front.strip(),
        back=payload.back.strip(),
        difficulty=payload.difficulty,
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return {"flashcard": _serialize_card(card)}


@router.post("/{card_id}/review")
def review_flashcard(
    card_id: int,
    payload: ReviewFlashcardRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    card = (
        db.query(models.Flashcard)
        .filter(models.Flashcard.id == card_id, models.Flashcard.user_id == user.id)
        .first()
    )
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found.")
    updated = record_flashcard_review(db, user.id, card, payload.ease_rating)
    return {"flashcard": _serialize_card(updated)}


@router.post("/{card_id}/favorite")
def toggle_favorite(
    card_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    card = (
        db.query(models.Flashcard)
        .filter(models.Flashcard.id == card_id, models.Flashcard.user_id == user.id)
        .first()
    )
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found.")
    card.is_favorite = not card.is_favorite
    db.commit()
    db.refresh(card)
    return {"flashcard": _serialize_card(card)}


@router.delete("/{card_id}")
def delete_flashcard(
    card_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    card = (
        db.query(models.Flashcard)
        .filter(models.Flashcard.id == card_id, models.Flashcard.user_id == user.id)
        .first()
    )
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found.")
    db.delete(card)
    db.commit()
    return {"status": "deleted"}


@router.get("/export")
def export_flashcards(
    format: str = "csv",
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cards = db.query(models.Flashcard).filter(models.Flashcard.user_id == user.id).all()
    if format == "json":
        payload = json.dumps([_serialize_card(c) for c in cards], indent=2)
        return Response(
            content=payload,
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="study_buddy_flashcards.json"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["ID", "Subject/Category", "Topic", "Difficulty", "Front", "Back", "Ease Rating", "Favorite"])
    for c in cards:
        writer.writerow([c.id, c.module_name, c.topic_name, c.difficulty, c.front, c.back, c.ease_rating or "", c.is_favorite])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="study_buddy_flashcards.csv"'},
    )
