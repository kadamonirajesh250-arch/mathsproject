"""Admin routes: platform analytics, student management, activity monitoring, reporting, and note distribution."""

import csv
import io
import json
import re
import uuid
from pathlib import Path
from typing import Dict, List
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from .. import models
from ..database import UPLOADS_DIR, get_db
from ..services.adaptive_service import get_weak_topics_summary
from ..services.auth_service import ensure_default_subject, hash_password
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


def _batch_student_summaries(db: Session, students: List[models.User]) -> List[dict]:
    """Build student summaries using batched aggregate queries instead of per-student N+1 loops."""
    if not students:
        return []

    student_ids = [s.id for s in students]

    doc_stats = {
        uid: (int(total or 0), int(pdfs or 0))
        for uid, total, pdfs in (
            db.query(
                models.Document.user_id,
                func.count(models.Document.id),
                func.sum(case((models.Document.file_type == "pdf", 1), else_=0)),
            )
            .filter(models.Document.user_id.in_(student_ids))
            .group_by(models.Document.user_id)
            .all()
        )
    }

    quiz_stats = {
        uid: (int(cnt or 0), round(float(avg or 0.0), 1))
        for uid, cnt, avg in (
            db.query(
                models.QuizResult.user_id,
                func.count(models.QuizResult.id),
                func.avg(models.QuizResult.score_percent),
            )
            .filter(models.QuizResult.user_id.in_(student_ids))
            .group_by(models.QuizResult.user_id)
            .all()
        )
    }

    session_mins = {
        uid: round(float(mins or 0.0) / 60.0, 2)
        for uid, mins in (
            db.query(
                models.StudySession.user_id,
                func.sum(models.StudySession.duration_minutes),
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

    notebook_counts = dict(
        db.query(models.ConceptNotebook.user_id, func.count(models.ConceptNotebook.id))
        .filter(models.ConceptNotebook.user_id.in_(student_ids))
        .group_by(models.ConceptNotebook.user_id)
        .all()
    )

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
        docs_cnt, pdf_cnt = doc_stats.get(student.id, (0, 0))
        quizzes_cnt, avg_score = quiz_stats.get(student.id, (0, 0.0))
        studied_cnt, weak_cnt = topic_stats.get(student.id, (0, 0))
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
                "total_study_hours": session_mins.get(student.id, 0.0),
                "topics_studied": studied_cnt,
                "weak_topics_count": weak_cnt,
                "flashcards_count": int(flashcard_counts.get(student.id, 0)),
                "study_plans_count": int(plan_counts.get(student.id, 0)),
                "notebooks_count": int(notebook_counts.get(student.id, 0)),
                "gemini_configured": bool(student.gemini_api_key),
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
    recent_sessions = (
        db.query(models.StudySession)
        .filter(models.StudySession.user_id.in_([s.id for s in students] or [0]))
        .order_by(models.StudySession.started_at.desc())
        .limit(12)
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

    return {
        "stats": {
            "total_students": len(student_rows),
            "active_students": active_students,
            "total_documents": total_docs,
            "total_quizzes": total_quizzes,
            "platform_average_score": platform_avg,
            "total_study_hours": total_hours,
            "subjects_count": subjects_count,
        },
        "students": student_rows,
        "subject_distribution": subject_distribution,
        "recent_activity": recent_activity,
    }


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
    docs = (
        db.query(models.Document)
        .filter(models.Document.user_id == student.id)
        .order_by(models.Document.created_at.desc())
        .all()
    )
    subj_map = {s.id: s.name for s in db.query(models.Subject).filter(models.Subject.user_id == student.id).all()}
    quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id == student.id)
        .order_by(models.QuizResult.completed_at.desc())
        .limit(15)
        .all()
    )
    quiz_map = {q.id: q for q in db.query(models.Quiz).filter(models.Quiz.user_id == student.id).all()}
    topics = [t for t in get_weak_topics_summary(db, student.id) if t["total_attempts"] > 0]
    sessions = (
        db.query(models.StudySession)
        .filter(models.StudySession.user_id == student.id)
        .order_by(models.StudySession.started_at.desc())
        .limit(10)
        .all()
    )

    return {
        "student": summary,
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "subject_name": subj_map.get(d.subject_id, "General"),
                "module_name": d.module_name,
                "file_type": d.file_type,
                "word_count": d.word_count,
                "page_count": d.page_count,
                "created_at": d.created_at.isoformat(),
            }
            for d in docs
        ],
        "quiz_history": [
            {
                "id": r.id,
                "title": quiz_map[r.quiz_id].title if r.quiz_id in quiz_map else f"Quiz #{r.quiz_id}",
                "score_percent": r.score_percent,
                "correct_answers": r.correct_answers,
                "total_questions": r.total_questions,
                "completed_at": r.completed_at.isoformat(),
            }
            for r in quiz_results
        ],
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
    }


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
    """Download a CSV summary report of all student accounts and analytics."""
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
            "Quizzes Attempted",
            "Average Score (%)",
            "Study Hours",
            "Topics Studied",
            "Weak Topics",
            "Flashcards",
            "Study Plans",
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
                r["quizzes_attempted"],
                r["average_score"],
                r["total_study_hours"],
                r["topics_studied"],
                r["weak_topics_count"],
                r["flashcards_count"],
                r["study_plans_count"],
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
