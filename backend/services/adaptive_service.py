"""Adaptive learning, weak topic detection, and spaced-repetition service."""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def compute_revision_status(total_attempts: int, accuracy: float) -> str:
    if total_attempts == 0:
        return "New"
    if accuracy < 50.0:
        return "Critical"
    if accuracy < 75.0:
        return "Needs Review"
    return "Mastered"


def get_or_create_topic(
    db: Session,
    subject_id: int,
    topic_name: str,
    module_name: str = "General",
) -> models.Topic:
    clean_name = (topic_name or "General").strip()
    topic = (
        db.query(models.Topic)
        .filter(models.Topic.subject_id == subject_id, models.Topic.name.ilike(clean_name))
        .first()
    )
    if not topic:
        topic = models.Topic(
            subject_id=subject_id,
            module_name=module_name or "General",
            name=clean_name,
            revision_status="New",
        )
        db.add(topic)
        db.flush()
    return topic


def record_question_outcome(
    db: Session,
    user_id: int,
    subject_id: Optional[int],
    question: models.Question,
    is_correct: bool,
) -> None:
    now = utcnow()
    question.attempts += 1
    question.last_revised_at = now

    if is_correct:
        question.correct_count += 1
        question.interval_days = min(30, max(1, question.interval_days * 2))
        question.next_revision_at = now + timedelta(days=question.interval_days)
    else:
        question.incorrect_count += 1
        question.interval_days = 1
        # Repeat incorrectly answered questions sooner (1 hour cooldown)
        question.next_revision_at = now + timedelta(hours=1)

    topic = question.topic
    if not topic and subject_id:
        topic = get_or_create_topic(db, subject_id, question.topic_name)
        question.topic_id = topic.id

    if topic:
        topic.total_attempts += 1
        if is_correct:
            topic.correct_attempts += 1
        else:
            topic.incorrect_attempts += 1
        topic.accuracy = round((topic.correct_attempts / topic.total_attempts) * 100.0, 1)
        topic.revision_status = compute_revision_status(topic.total_attempts, topic.accuracy)
        topic.last_revised_at = now
        topic.next_revision_at = (
            now + timedelta(days=1) if topic.accuracy < 60 else now + timedelta(days=4)
        )

    db.add(
        models.RevisionHistory(
            user_id=user_id,
            topic_id=topic.id if topic else None,
            item_type="question",
            item_id=question.id,
            rating="Correct" if is_correct else "Incorrect",
            is_correct=is_correct,
            interval_days=question.interval_days,
            revised_at=now,
            next_revision_at=question.next_revision_at,
        )
    )


def record_flashcard_review(
    db: Session,
    user_id: int,
    card: models.Flashcard,
    ease_rating: str,
) -> models.Flashcard:
    now = utcnow()
    normalized = ease_rating.strip().capitalize()
    if normalized not in {"Easy", "Medium", "Difficult"}:
        normalized = "Medium"

    card.ease_rating = normalized
    card.attempts += 1
    card.last_revised_at = now

    if normalized == "Difficult":
        card.incorrect_count += 1
        card.interval_days = 1
        card.next_revision_at = now + timedelta(hours=2)
        is_correct = False
    elif normalized == "Medium":
        card.correct_count += 1
        card.interval_days = 3
        card.next_revision_at = now + timedelta(days=3)
        is_correct = True
    else:
        card.correct_count += 1
        card.interval_days = min(30, max(7, card.interval_days * 2))
        card.next_revision_at = now + timedelta(days=card.interval_days)
        is_correct = True

    db.add(
        models.RevisionHistory(
            user_id=user_id,
            topic_id=card.topic_id,
            item_type="flashcard",
            item_id=card.id,
            rating=normalized,
            is_correct=is_correct,
            interval_days=card.interval_days,
            revised_at=now,
            next_revision_at=card.next_revision_at,
        )
    )
    db.commit()
    db.refresh(card)
    return card


def get_weak_topics_summary(db: Session, user_id: int) -> List[Dict]:
    """Return weak and attempted topics with mastery scores, missed question counts, and revision trends (batched queries)."""
    subjects = db.query(models.Subject).filter(models.Subject.user_id == user_id).all()
    subject_map = {s.id: s for s in subjects}
    subject_ids = list(subject_map.keys())
    if not subject_ids:
        return []

    topics = (
        db.query(models.Topic)
        .filter(models.Topic.subject_id.in_(subject_ids))
        .all()
    )
    if not topics:
        return []

    topic_ids = [t.id for t in topics]

    # Batch query 1: missed question counts per topic_id
    missed_counts: Dict[int, int] = dict(
        db.query(models.Question.topic_id, func.count(models.Question.id))
        .filter(
            models.Question.topic_id.in_(topic_ids),
            models.Question.incorrect_count > 0,
        )
        .group_by(models.Question.topic_id)
        .all()
    )

    # Batch query 2: revision history grouped in memory by topic_id
    all_revisions = (
        db.query(models.RevisionHistory)
        .filter(
            models.RevisionHistory.user_id == user_id,
            models.RevisionHistory.topic_id.in_(topic_ids),
        )
        .order_by(models.RevisionHistory.revised_at.asc())
        .all()
    )
    revisions_by_topic: Dict[int, List[models.RevisionHistory]] = {}
    for rev in all_revisions:
        if rev.topic_id is not None:
            revisions_by_topic.setdefault(rev.topic_id, []).append(rev)

    now = utcnow()
    results: List[Dict] = []
    for t in topics:
        due_questions = int(missed_counts.get(t.id, 0))
        revisions = revisions_by_topic.get(t.id, [])
        improvement_delta = 0.0
        if len(revisions) >= 4:
            mid = len(revisions) // 2
            first_half = sum(1 for r in revisions[:mid] if r.is_correct) / mid * 100
            second_half = sum(1 for r in revisions[mid:] if r.is_correct) / (len(revisions) - mid) * 100
            improvement_delta = round(second_half - first_half, 1)

        is_due = bool(t.next_revision_at and t.next_revision_at.replace(tzinfo=timezone.utc) <= now)
        results.append(
            {
                "id": t.id,
                "subject_id": t.subject_id,
                "subject_name": subject_map[t.subject_id].name,
                "module_name": t.module_name,
                "name": t.name,
                "total_attempts": t.total_attempts,
                "correct_attempts": t.correct_attempts,
                "incorrect_attempts": t.incorrect_attempts,
                "accuracy": t.accuracy,
                "mastery_score": t.accuracy,
                "revision_status": t.revision_status,
                "missed_questions_count": due_questions,
                "improvement_delta": improvement_delta,
                "is_due_for_revision": is_due,
                "last_revised_at": t.last_revised_at.isoformat() if t.last_revised_at else None,
                "next_revision_at": t.next_revision_at.isoformat() if t.next_revision_at else None,
            }
        )

    # Sort weak attempted topics first (Critical/Needs Review), then New, then Mastered
    def sort_key(item: Dict):
        if item["total_attempts"] == 0:
            return (2, 100.0, item["module_name"])
        if item["accuracy"] < 75.0:
            return (0, item["accuracy"], -item["incorrect_attempts"])
        return (1, item["accuracy"], item["module_name"])

    results.sort(key=sort_key)
    return results
