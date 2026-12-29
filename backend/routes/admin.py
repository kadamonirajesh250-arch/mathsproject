"""Admin routes: platform analytics, student management, activity/update monitoring, quiz marks, and note distribution."""

import csv
import io
import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from .. import models
from ..database import UPLOADS_DIR, get_db
from ..services.adaptive_service import get_weak_topics_summary
from ..services.auth_service import ensure_default_subject, hash_password
from ..services.sample_data_service import seed_sample_cohort_for_admin
from ..services.pdf_service import (
    NoExtractableTextError,
    extract_chapters_and_topics,
    extract_text_from_pdf_bytes,
    safe_upload_path,
    sanitize_filename,
    sync_document_topics,
)
from .deps import get_admin_user

router = APIRouter(prefix="/api/admin", tags=["admin"])

MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,60}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class CreateStudentRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=60)
    name: str = Field(..., min_length=1, max_length=120)
    email: str = ""
    password: str = Field(..., min_length=6, max_length=128)


class UpdateStudentStatusRequest(BaseModel):
    is_active: bool


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=6, max_length=128)


def _safe_json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _latest_student_updates(
    db: Session,
    user_map: Dict[int, models.User],
    student_ids: List[int],
    limit: int = 25,
) -> List[dict]:
    """Collect recent documents, notebooks, study plans, AI notes, and quiz updates across given students."""
    if not student_ids:
        return []

    subj_names = {
        s.id: s.name
        for s in db.query(models.Subject).filter(models.Subject.user_id.in_(student_ids)).all()
    }
    quiz_map = {
        q.id: q
        for q in db.query(models.Quiz).filter(models.Quiz.user_id.in_(student_ids)).all()
    }

    updates: List[dict] = []

    docs = (
        db.query(models.Document)
        .filter(models.Document.user_id.in_(student_ids))
        .order_by(models.Document.created_at.desc())
        .limit(limit)
        .all()
    )
    for d in docs:
        stu = user_map.get(d.user_id)
        updates.append(
            {
                "id": f"doc-{d.id}",
                "student_id": d.user_id,
                "student_name": stu.name if stu else "Student",
                "username": stu.username if stu else "",
                "item_type": d.file_type.upper(),
                "category": "document",
                "title": d.title,
                "subject_name": subj_names.get(d.subject_id, "General"),
                "detail": f"{d.page_count} page(s), {d.word_count} words",
                "timestamp": d.created_at.isoformat(),
            }
        )

    notebooks = (
        db.query(models.ConceptNotebook)
        .filter(models.ConceptNotebook.user_id.in_(student_ids))
        .order_by(models.ConceptNotebook.updated_at.desc())
        .limit(limit)
        .all()
    )
    for nb in notebooks:
        stu = user_map.get(nb.user_id)
        refs = _safe_json_loads(nb.refinements_json, [])
        ts = nb.updated_at or nb.created_at
        updates.append(
            {
                "id": f"nb-{nb.id}",
                "student_id": nb.user_id,
                "student_name": stu.name if stu else "Student",
                "username": stu.username if stu else "",
                "item_type": "Notebook",
                "category": "notebook",
                "title": nb.title,
                "subject_name": subj_names.get(nb.subject_id, "General"),
                "detail": f"Topic: {nb.topic} ({len(refs)} refinements)",
                "timestamp": ts.isoformat(),
            }
        )

    quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id.in_(student_ids))
        .order_by(models.QuizResult.completed_at.desc())
        .limit(limit)
        .all()
    )
    for qr in quiz_results:
        stu = user_map.get(qr.user_id)
        qobj = quiz_map.get(qr.quiz_id)
        updates.append(
            {
                "id": f"quiz-{qr.id}",
                "student_id": qr.user_id,
                "student_name": stu.name if stu else "Student",
                "username": stu.username if stu else "",
                "item_type": "Quiz Marks",
                "category": "quiz",
                "title": qobj.title if qobj else f"Quiz #{qr.quiz_id}",
                "subject_name": subj_names.get(qr.subject_id, "Multi-Subject"),
                "detail": f"Scored {qr.correct_answers}/{qr.total_questions} ({qr.score_percent}%)",
                "timestamp": qr.completed_at.isoformat(),
            }
        )

    plans = (
        db.query(models.StudyPlan)
        .filter(models.StudyPlan.user_id.in_(student_ids))
        .order_by(models.StudyPlan.created_at.desc())
        .limit(limit)
        .all()
    )
    for pl in plans:
        stu = user_map.get(pl.user_id)
        tasks = _safe_json_loads(pl.tasks_json, [])
        done_cnt = sum(1 for t in tasks if isinstance(t, dict) and t.get("status") == "completed")
        updates.append(
            {
                "id": f"plan-{pl.id}",
                "student_id": pl.user_id,
                "student_name": stu.name if stu else "Student",
                "username": stu.username if stu else "",
                "item_type": "Study Plan",
                "category": "planner",
                "title": pl.title,
                "subject_name": subj_names.get(pl.subject_id, "Study Plan"),
                "detail": f"Exam {pl.exam_date} • {done_cnt}/{len(tasks)} tasks done",
                "timestamp": pl.created_at.isoformat(),
            }
        )

    notes = (
        db.query(models.Note)
        .filter(models.Note.user_id.in_(student_ids))
        .order_by(models.Note.created_at.desc())
        .limit(limit)
        .all()
    )
    for nt in notes:
        stu = user_map.get(nt.user_id)
        updates.append(
            {
                "id": f"note-{nt.id}",
                "student_id": nt.user_id,
                "student_name": stu.name if stu else "Student",
                "username": stu.username if stu else "",
                "item_type": "AI Summary" if nt.is_ai_generated else "Note",
                "category": "note",
                "title": nt.title,
                "subject_name": subj_names.get(nt.subject_id, "General"),
                "detail": f"Mode: {nt.summary_type}",
                "timestamp": nt.created_at.isoformat(),
            }
        )

    updates.sort(key=lambda item: item["timestamp"], reverse=True)
    return updates[:limit]


def _batch_student_summaries(db: Session, students: List[models.User]) -> List[dict]:
    """Build student summaries using batched aggregate queries instead of per-student loops."""
    if not students:
        return []

    student_ids = [s.id for s in students]

    doc_stats = {
        uid: (int(total or 0), int(pdfs or 0), latest_dt)
        for uid, total, pdfs, latest_dt in (
            db.query(
                models.Document.user_id,
                func.count(models.Document.id),
                func.sum(case((models.Document.file_type == "pdf", 1), else_=0)),
                func.max(models.Document.created_at),
            )
            .filter(models.Document.user_id.in_(student_ids))
            .group_by(models.Document.user_id)
            .all()
        )
    }

    quiz_stats = {
        uid: (int(cnt or 0), round(float(avg or 0.0), 1), round(float(best or 0.0), 1), latest_dt)
        for uid, cnt, avg, best, latest_dt in (
            db.query(
                models.QuizResult.user_id,
                func.count(models.QuizResult.id),
                func.avg(models.QuizResult.score_percent),
                func.max(models.QuizResult.score_percent),
                func.max(models.QuizResult.completed_at),
            )
            .filter(models.QuizResult.user_id.in_(student_ids))
            .group_by(models.QuizResult.user_id)
            .all()
        )
    }

    # Latest quiz result per student for exact latest marks & title
    all_quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id.in_(student_ids))
        .order_by(models.QuizResult.completed_at.desc(), models.QuizResult.id.desc())
        .all()
    )
    quiz_titles = dict(
        db.query(models.Quiz.id, models.Quiz.title)
        .filter(models.Quiz.user_id.in_(student_ids))
        .all()
    )
    latest_quiz_by_uid: Dict[int, dict] = {}
    for qr in all_quiz_results:
        if qr.user_id not in latest_quiz_by_uid:
            latest_quiz_by_uid[qr.user_id] = {
                "score_percent": qr.score_percent,
                "marks": f"{qr.correct_answers}/{qr.total_questions}",
                "title": quiz_titles.get(qr.quiz_id, f"Quiz #{qr.quiz_id}"),
                "completed_at": qr.completed_at,
            }

    session_stats = {
        uid: (round(float(mins or 0.0) / 60.0, 2), latest_dt)
        for uid, mins, latest_dt in (
            db.query(
                models.StudySession.user_id,
                func.sum(models.StudySession.duration_minutes),
                func.max(models.StudySession.started_at),
            )
            .filter(models.StudySession.user_id.in_(student_ids))
            .group_by(models.StudySession.user_id)
            .all()
        )
    }

    flashcard_counts = dict(
        db.query(models.Flashcard.user_id, func.count(models.Flashcard.id))
        .filter(models.Flashcard.user_id.in_(student_ids))
        .group_by(models.Flashcard.user_id)
        .all()
    )

    plan_counts = dict(
        db.query(models.StudyPlan.user_id, func.count(models.StudyPlan.id))
        .filter(models.StudyPlan.user_id.in_(student_ids))
        .group_by(models.StudyPlan.user_id)
        .all()
    )

    notebook_stats = {
        uid: (int(cnt or 0), latest_dt)
        for uid, cnt, latest_dt in (
            db.query(
                models.ConceptNotebook.user_id,
                func.count(models.ConceptNotebook.id),
                func.max(models.ConceptNotebook.updated_at),
            )
            .filter(models.ConceptNotebook.user_id.in_(student_ids))
            .group_by(models.ConceptNotebook.user_id)
            .all()
        )
    }

    topic_stats = {
        uid: (int(studied or 0), int(weak or 0))
        for uid, studied, weak in (
            db.query(
                models.Subject.user_id,
                func.sum(case((models.Topic.total_attempts > 0, 1), else_=0)),
                func.sum(case(((models.Topic.total_attempts > 0) & (models.Topic.accuracy < 75.0), 1), else_=0)),
            )
            .join(models.Topic, models.Topic.subject_id == models.Subject.id)
            .filter(models.Subject.user_id.in_(student_ids))
            .group_by(models.Subject.user_id)
            .all()
        )
    }

    rows: List[dict] = []
    for student in students:
        docs_cnt, pdf_cnt, doc_dt = doc_stats.get(student.id, (0, 0, None))
        quizzes_cnt, avg_score, best_score, quiz_dt = quiz_stats.get(student.id, (0, 0.0, 0.0, None))
        study_hours, sess_dt = session_stats.get(student.id, (0.0, None))
        nb_cnt, nb_dt = notebook_stats.get(student.id, (0, None))
        studied_cnt, weak_cnt = topic_stats.get(student.id, (0, 0))
        latest_q = latest_quiz_by_uid.get(student.id)

        candidates = [
            (dt, label)
            for dt, label in [
                (quiz_dt, f"Quiz: {latest_q['title']} ({latest_q['score_percent']}%)" if latest_q else None),
                (doc_dt, f"Notes/PDF updated ({docs_cnt} total)" if docs_cnt else None),
                (nb_dt, f"Concept Notebook updated ({nb_cnt} total)" if nb_cnt else None),
                (sess_dt, "Study session logged" if sess_dt else None),
            ]
            if dt is not None and label
        ]
        if candidates:
            last_dt, last_summary = max(candidates, key=lambda pair: pair[0])
        else:
            last_dt = student.created_at
            last_summary = "New account (0 activity yet)"

        rows.append(
            {
                "id": student.id,
                "username": student.username,
                "name": student.name,
                "email": student.email or "",
                "role": student.role,
                "is_active": getattr(student, "is_active", True),
                "daily_study_goal_hours": student.daily_study_goal_hours,
                "documents_count": docs_cnt,
                "pdf_count": pdf_cnt,
                "quizzes_attempted": quizzes_cnt,
                "average_score": avg_score,
                "best_score": best_score,
                "latest_quiz_score": latest_q["score_percent"] if latest_q else None,
                "latest_quiz_marks": latest_q["marks"] if latest_q else None,
                "latest_quiz_title": latest_q["title"] if latest_q else None,
                "total_study_hours": study_hours,
                "topics_studied": studied_cnt,
                "weak_topics_count": weak_cnt,
                "flashcards_count": int(flashcard_counts.get(student.id, 0)),
                "study_plans_count": int(plan_counts.get(student.id, 0)),
                "notebooks_count": nb_cnt,
                "gemini_configured": bool(student.gemini_api_key),
                "last_activity_at": last_dt.isoformat() if last_dt else student.created_at.isoformat(),
                "last_update_summary": last_summary,
                "created_at": student.created_at.isoformat(),
            }
        )
    return rows


@router.get("/overview")
def admin_overview(
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    students = (
        db.query(models.User)
        .filter(models.User.role != "admin")
        .order_by(models.User.created_at.desc())
        .all()
    )
    student_rows = _batch_student_summaries(db, students)
    total_docs = sum(r["documents_count"] for r in student_rows)
    total_quizzes = sum(r["quizzes_attempted"] for r in student_rows)
    total_notebooks = sum(r["notebooks_count"] for r in student_rows)
    scored_students = [r["average_score"] for r in student_rows if r["quizzes_attempted"] > 0]
    platform_avg = round(sum(scored_students) / len(scored_students), 1) if scored_students else 0.0
    total_hours = round(sum(r["total_study_hours"] for r in student_rows), 2)
    subjects_count = db.query(models.Subject).count()
    active_students = sum(1 for r in student_rows if r["is_active"])

    subj_dist_rows = (
        db.query(models.Subject.name, func.count(models.Document.id))
        .join(models.Document, models.Document.subject_id == models.Subject.id)
        .group_by(models.Subject.name)
        .order_by(func.count(models.Document.id).desc())
        .limit(8)
        .all()
    )
    subject_distribution = [{"subject": name, "documents": int(cnt)} for name, cnt in subj_dist_rows]

    user_map: Dict[int, models.User] = {s.id: s for s in students}
    student_ids = [s.id for s in students]

    recent_sessions = (
        db.query(models.StudySession)
        .filter(models.StudySession.user_id.in_(student_ids or [0]))
        .order_by(models.StudySession.started_at.desc())
        .limit(15)
        .all()
    )
    recent_activity = [
        {
            "id": sess.id,
            "student_id": sess.user_id,
            "student_name": user_map[sess.user_id].name if sess.user_id in user_map else "Student",
            "username": user_map[sess.user_id].username if sess.user_id in user_map else "",
            "activity_type": sess.activity_type,
            "duration_minutes": sess.duration_minutes,
            "description": sess.notes or sess.activity_type,
            "timestamp": sess.started_at.isoformat(),
        }
        for sess in recent_sessions
    ]

    quiz_map = {
        q.id: q
        for q in db.query(models.Quiz).filter(models.Quiz.user_id.in_(student_ids or [0])).all()
    }
    recent_quiz_rows = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id.in_(student_ids or [0]))
        .order_by(models.QuizResult.completed_at.desc())
        .limit(20)
        .all()
    )
    recent_quiz_results = [
        {
            "result_id": qr.id,
            "quiz_id": qr.quiz_id,
            "student_id": qr.user_id,
            "student_name": user_map[qr.user_id].name if qr.user_id in user_map else "Student",
            "username": user_map[qr.user_id].username if qr.user_id in user_map else "",
            "quiz_title": quiz_map[qr.quiz_id].title if qr.quiz_id in quiz_map else f"Quiz #{qr.quiz_id}",
            "difficulty": quiz_map[qr.quiz_id].difficulty if qr.quiz_id in quiz_map else "Medium",
            "score_percent": qr.score_percent,
            "correct_answers": qr.correct_answers,
            "wrong_answers": qr.wrong_answers,
            "total_questions": qr.total_questions,
            "time_spent_seconds": qr.time_spent_seconds,
            "completed_at": qr.completed_at.isoformat(),
        }
        for qr in recent_quiz_rows
    ]

    recent_updates = _latest_student_updates(db, user_map, student_ids, limit=25)

    attempted_rows = [r for r in student_rows if r["quizzes_attempted"] > 0]
    top_performer = max(attempted_rows, key=lambda r: (r["average_score"], r["best_score"], r["quizzes_attempted"])) if attempted_rows else None
    needs_attention = max(
        student_rows,
        key=lambda r: (
            r["weak_topics_count"],
            (100.0 - r["average_score"]) if r["quizzes_attempted"] > 0 else -1.0,
        ),
    ) if student_rows and (any(r["weak_topics_count"] > 0 for r in student_rows) or attempted_rows) else None
    most_active = max(
        student_rows,
        key=lambda r: (r["documents_count"] + r["notebooks_count"] + r["quizzes_attempted"], r["total_study_hours"]),
    ) if student_rows else None
    newest_student = max(student_rows, key=lambda r: r["created_at"]) if student_rows else None

    return {
        "stats": {
            "total_students": len(student_rows),
            "active_students": active_students,
            "total_documents": total_docs,
            "total_quizzes": total_quizzes,
            "total_notebooks": total_notebooks,
            "platform_average_score": platform_avg,
            "total_study_hours": total_hours,
            "subjects_count": subjects_count,
        },
        "spotlights": {
            "top_performer": top_performer,
            "needs_attention": needs_attention,
            "most_active": most_active,
            "newest_student": newest_student,
        },
        "students": student_rows,
        "subject_distribution": subject_distribution,
        "recent_activity": recent_activity,
        "recent_quiz_results": recent_quiz_results,
        "recent_updates": recent_updates,
    }


@router.post("/load-sample-students")
def admin_load_sample_students(
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Populate realistic showcase student accounts with notes, notebooks, and quiz marks."""
    return seed_sample_cohort_for_admin(db)


@router.post("/students")
def admin_create_student(
    payload: CreateStudentRequest,
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Create a new student account initialized cleanly with zero metrics."""
    username = payload.username.strip().lower()
    if not USERNAME_RE.match(username):
        raise HTTPException(
            status_code=400,
            detail="Username must be 3-60 characters using only letters, numbers, '.', '_', or '-'.",
        )
    email = payload.email.strip()
    if email and not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Invalid email address format.")
    if db.query(models.User).filter(models.User.username == username).first():
        raise HTTPException(status_code=400, detail="Username already exists.")

    student = models.User(
        username=username,
        name=payload.name.strip(),
        email=email or f"{username}@studybuddy.local",
        role="student",
        is_active=True,
        password_hash=hash_password(payload.password),
        daily_study_goal_hours=2.0,
        preferred_theme="light",
    )
    db.add(student)
    db.commit()
    db.refresh(student)
    ensure_default_subject(db, student.id)
    return {"student": _batch_student_summaries(db, [student])[0]}


@router.get("/students/{student_id}")
def admin_student_detail(
    student_id: int,
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    summary = _batch_student_summaries(db, [student])[0]
    subj_map = {s.id: s.name for s in db.query(models.Subject).filter(models.Subject.user_id == student.id).all()}

    docs = (
        db.query(models.Document)
        .filter(models.Document.user_id == student.id)
        .order_by(models.Document.created_at.desc())
        .all()
    )
    notes = (
        db.query(models.Note)
        .filter(models.Note.user_id == student.id)
        .order_by(models.Note.created_at.desc())
        .limit(20)
        .all()
    )
    quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id == student.id)
        .order_by(models.QuizResult.completed_at.desc())
        .limit(25)
        .all()
    )
    quiz_map = {q.id: q for q in db.query(models.Quiz).filter(models.Quiz.user_id == student.id).all()}
    notebooks = (
        db.query(models.ConceptNotebook)
        .filter(models.ConceptNotebook.user_id == student.id)
        .order_by(models.ConceptNotebook.updated_at.desc())
        .limit(20)
        .all()
    )
    plans = (
        db.query(models.StudyPlan)
        .filter(models.StudyPlan.user_id == student.id)
        .order_by(models.StudyPlan.created_at.desc())
        .limit(15)
        .all()
    )
    flashcards = (
        db.query(models.Flashcard)
        .filter(models.Flashcard.user_id == student.id)
        .order_by(models.Flashcard.created_at.desc())
        .all()
    )
    topics = [t for t in get_weak_topics_summary(db, student.id) if t["total_attempts"] > 0]
    sessions = (
        db.query(models.StudySession)
        .filter(models.StudySession.user_id == student.id)
        .order_by(models.StudySession.started_at.desc())
        .limit(15)
        .all()
    )
    recent_updates = _latest_student_updates(db, {student.id: student}, [student.id], limit=25)

    return {
        "student": summary,
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "subject_name": subj_map.get(d.subject_id, "General"),
                "module_name": d.module_name,
                "file_type": d.file_type,
                "topics": _safe_json_loads(d.extracted_topics_json, []),
                "word_count": d.word_count,
                "page_count": d.page_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ],
        "notes": [
            {
                "id": n.id,
                "title": n.title,
                "subject_name": subj_map.get(n.subject_id, "General"),
                "summary_type": n.summary_type,
                "is_ai_generated": n.is_ai_generated,
                "created_at": n.created_at.isoformat(),
            }
            for n in notes
        ],
        "quiz_history": [
            {
                "id": r.id,
                "result_id": r.id,
                "quiz_id": r.quiz_id,
                "title": quiz_map[r.quiz_id].title if r.quiz_id in quiz_map else f"Quiz #{r.quiz_id}",
                "difficulty": quiz_map[r.quiz_id].difficulty if r.quiz_id in quiz_map else "Medium",
                "score_percent": r.score_percent,
                "correct_answers": r.correct_answers,
                "wrong_answers": r.wrong_answers,
                "total_questions": r.total_questions,
                "time_spent_seconds": r.time_spent_seconds,
                "details": _safe_json_loads(r.answers_json, []),
                "completed_at": r.completed_at.isoformat(),
            }
            for r in quiz_results
        ],
        "concept_notebooks": [
            {
                "id": nb.id,
                "title": nb.title,
                "topic": nb.topic,
                "subject_name": subj_map.get(nb.subject_id, "General"),
                "preferences": _safe_json_loads(nb.preferences_json, {}),
                "refinements_count": len(_safe_json_loads(nb.refinements_json, [])),
                "ai_provider": nb.ai_provider,
                "created_at": nb.created_at.isoformat(),
                "updated_at": (nb.updated_at or nb.created_at).isoformat(),
            }
            for nb in notebooks
        ],
        "study_plans": [
            {
                "id": pl.id,
                "title": pl.title,
                "exam_date": pl.exam_date,
                "daily_hours": pl.daily_hours,
                "subjects": _safe_json_loads(pl.subjects_json, []),
                "total_tasks": len(_safe_json_loads(pl.tasks_json, [])),
                "completed_tasks": sum(
                    1
                    for t in _safe_json_loads(pl.tasks_json, [])
                    if isinstance(t, dict) and t.get("status") == "completed"
                ),
                "created_at": pl.created_at.isoformat(),
            }
            for pl in plans
        ],
        "flashcards_summary": {
            "total": len(flashcards),
            "favorites": sum(1 for fc in flashcards if fc.is_favorite),
            "difficult": sum(1 for fc in flashcards if fc.ease_rating == "Difficult"),
            "items": [
                {
                    "id": fc.id,
                    "topic_name": fc.topic_name,
                    "front": fc.front,
                    "difficulty": fc.difficulty,
                    "ease_rating": fc.ease_rating,
                    "is_favorite": fc.is_favorite,
                }
                for fc in flashcards[:15]
            ],
        },
        "topics": topics,
        "recent_sessions": [
            {
                "id": s.id,
                "activity_type": s.activity_type,
                "duration_minutes": s.duration_minutes,
                "description": s.notes or s.activity_type,
                "timestamp": s.started_at.isoformat(),
            }
            for s in sessions
        ],
        "recent_updates": recent_updates,
    }


@router.get("/quiz-results/{result_id}")
def admin_quiz_result_detail(
    result_id: int,
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Inspect exact question-by-question answers and marks for any student's quiz result."""
    qr = db.query(models.QuizResult).filter(models.QuizResult.id == result_id).first()
    if not qr:
        raise HTTPException(status_code=404, detail="Quiz result not found.")
    student = db.query(models.User).filter(models.User.id == qr.user_id).first()
    quiz = db.query(models.Quiz).filter(models.Quiz.id == qr.quiz_id).first()
    return {
        "result": {
            "result_id": qr.id,
            "quiz_id": qr.quiz_id,
            "student_name": student.name if student else "Student",
            "username": student.username if student else "",
            "quiz_title": quiz.title if quiz else f"Quiz #{qr.quiz_id}",
            "difficulty": quiz.difficulty if quiz else "Medium",
            "score_percent": qr.score_percent,
            "correct_answers": qr.correct_answers,
            "wrong_answers": qr.wrong_answers,
            "total_questions": qr.total_questions,
            "time_spent_seconds": qr.time_spent_seconds,
            "completed_at": qr.completed_at.isoformat(),
            "details": _safe_json_loads(qr.answers_json, []),
        }
    }


@router.get("/documents/{doc_id}/file")
def admin_download_student_document(
    doc_id: int,
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Download or view any student's stored PDF or text document."""
    doc = db.query(models.Document).filter(models.Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    dl_name = sanitize_filename(doc.filename or f"{doc.title}.{doc.file_type if doc.file_type == 'pdf' else 'txt'}")
    if getattr(doc, "file_blob", None):
        media = "application/pdf" if doc.file_type == "pdf" else "text/plain; charset=utf-8"
        return Response(
            content=doc.file_blob,
            media_type=media,
            headers={"Content-Disposition": f'inline; filename="{dl_name}"'},
        )
    if doc.file_path and Path(doc.file_path).is_file():
        media = "application/pdf" if doc.file_type == "pdf" else "text/plain"
        return FileResponse(doc.file_path, media_type=media, filename=dl_name)
    return Response(
        content=doc.extracted_text or "",
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'inline; filename="{dl_name}"'},
    )


@router.patch("/students/{student_id}/status")
def update_student_status(
    student_id: int,
    payload: UpdateStudentStatusRequest,
    admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Suspend or reactivate a student account."""
    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    if student.id == admin.id or getattr(student, "role", "student") == "admin":
        raise HTTPException(status_code=400, detail="Administrator accounts cannot be suspended.")

    student.is_active = bool(payload.is_active)
    if not student.is_active:
        student.session_token = None
        student.session_expires_at = None
    db.commit()
    db.refresh(student)
    return {"student": _batch_student_summaries(db, [student])[0]}


@router.post("/students/{student_id}/reset-password")
def reset_student_password(
    student_id: int,
    payload: ResetPasswordRequest,
    admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Reset a student's password and invalidate their active session."""
    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    if student.id == admin.id or getattr(student, "role", "student") == "admin":
        raise HTTPException(status_code=400, detail="Cannot reset an administrator password here.")

    student.password_hash = hash_password(payload.new_password)
    student.session_token = None
    student.session_expires_at = None
    db.commit()
    return {"status": "password_reset", "student_id": student.id}


@router.delete("/students/{student_id}")
def delete_student_account(
    student_id: int,
    admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Delete a student account and clean up unreferenced uploaded files."""
    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    if student.id == admin.id or getattr(student, "role", "student") == "admin":
        raise HTTPException(status_code=400, detail="Administrator accounts cannot be deleted.")

    file_paths = [
        d.file_path
        for d in db.query(models.Document).filter(models.Document.user_id == student.id).all()
        if d.file_path
    ]
    db.delete(student)
    db.commit()

    for fp in set(file_paths):
        if not db.query(models.Document.id).filter(models.Document.file_path == fp).first():
            try:
                p = Path(fp).resolve()
                if str(p).startswith(str(UPLOADS_DIR.resolve())) and p.is_file():
                    p.unlink(missing_ok=True)
            except Exception:
                pass

    return {"status": "deleted", "id": student_id}


@router.get("/export-report")
def export_admin_report(
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Download a CSV summary report of all student accounts, quiz marks, and analytics."""
    students = (
        db.query(models.User)
        .filter(models.User.role != "admin")
        .order_by(models.User.created_at.desc())
        .all()
    )
    rows = _batch_student_summaries(db, students)

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "Student ID",
            "Name",
            "Username",
            "Email",
            "Status",
            "Stored Notes",
            "PDFs",
            "Concept Notebooks",
            "Quizzes Attempted",
            "Average Score (%)",
            "Best Score (%)",
            "Latest Quiz",
            "Latest Marks",
            "Study Hours",
            "Topics Studied",
            "Weak Topics",
            "Flashcards",
            "Study Plans",
            "Last Activity",
            "Last Update Summary",
            "Created At",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r["id"],
                r["name"],
                r["username"],
                r["email"],
                "Active" if r["is_active"] else "Suspended",
                r["documents_count"],
                r["pdf_count"],
                r["notebooks_count"],
                r["quizzes_attempted"],
                r["average_score"],
                r["best_score"],
                r["latest_quiz_title"] or "",
                r["latest_quiz_marks"] or "",
                r["total_study_hours"],
                r["topics_studied"],
                r["weak_topics_count"],
                r["flashcards_count"],
                r["study_plans_count"],
                r["last_activity_at"],
                r["last_update_summary"],
                r["created_at"],
            ]
        )

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="study_buddy_admin_report.csv"'},
    )


@router.post("/upload-note-pdf")
async def admin_upload_note_pdf(
    file: UploadFile = File(...),
    title: str = Form(""),
    subject_name: str = Form("General"),
    module_name: str = Form("General"),
    target_student_id: int | None = Form(None),
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Upload a PDF or TXT note and add it into Notes Library for all students (or one targeted student)."""
    filename = sanitize_filename(file.filename or "study_note.pdf")
    lower = filename.lower()
    if not (lower.endswith(".pdf") or lower.endswith(".txt") or lower.endswith(".md")):
        raise HTTPException(status_code=400, detail="Only PDF (.pdf) and text (.txt, .md) files are supported.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds the 15 MB limit.")

    if lower.endswith(".pdf"):
        try:
            extracted_text, page_count = extract_text_from_pdf_bytes(raw_bytes)
        except NoExtractableTextError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read PDF file: {exc}")
        file_type = "pdf"
    else:
        extracted_text = raw_bytes.decode("utf-8", errors="replace").strip()
        if not extracted_text:
            raise HTTPException(status_code=400, detail="Uploaded text file is empty.")
        page_count = max(1, len(extracted_text) // 1800)
        file_type = "txt"

    saved_path = safe_upload_path(UPLOADS_DIR, f"admin_{uuid.uuid4().hex[:8]}", filename)
    saved_path.write_bytes(raw_bytes)

    doc_title = title.strip() or filename.rsplit(".", 1)[0]
    clean_subj_name = subject_name.strip() or "General"
    category = module_name.strip() or clean_subj_name

    q = db.query(models.User).filter(models.User.role != "admin")
    if target_student_id:
        q = q.filter(models.User.id == target_student_id)
    students = q.all()
    if target_student_id and not students:
        raise HTTPException(status_code=404, detail="Target student not found.")

    for s in students:
        subj = (
            db.query(models.Subject)
            .filter(models.Subject.user_id == s.id, models.Subject.name.ilike(clean_subj_name))
            .first()
        )
        if not subj:
            if clean_subj_name.lower() == "general":
                subj = ensure_default_subject(db, s.id)
            else:
                subj = models.Subject(user_id=s.id, name=clean_subj_name, color="#4f46e5")
                db.add(subj)
                db.flush()

        known_topics = [
            t.name for t in db.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()
        ]
        extracted_meta = extract_chapters_and_topics(extracted_text, known_topics, doc_title=doc_title)
        db.add(
            models.Document(
                user_id=s.id,
                subject_id=subj.id,
                module_name=category,
                title=doc_title,
                filename=filename,
                file_type=file_type,
                file_path=str(saved_path),
                file_blob=raw_bytes,
                extracted_text=extracted_text,
                extracted_chapters_json=json.dumps(extracted_meta["chapters"]),
                extracted_topics_json=json.dumps(extracted_meta["topics"]),
                word_count=len(extracted_text.split()),
                page_count=page_count,
            )
        )
        sync_document_topics(db, subj.id, category, extracted_meta["topics"])
    db.commit()
    return {
        "status": "ok",
        "title": doc_title,
        "students_updated": len(students),
    }
