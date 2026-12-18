"""Admin routes: view all students, inspect progress, and push study PDFs across subjects."""

import json
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from .. import models
from ..database import UPLOADS_DIR, get_db
from ..services.adaptive_service import get_weak_topics_summary
from ..services.auth_service import ensure_default_subject
from ..services.pdf_service import (
    NoExtractableTextError,
    extract_chapters_and_topics,
    extract_text_from_pdf_bytes,
    sync_document_topics,
)
from .deps import get_admin_user

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _student_summary(db: Session, student: models.User) -> dict:
    docs = db.query(models.Document).filter(models.Document.user_id == student.id).all()
    pdf_docs = sum(1 for d in docs if d.file_type == "pdf")
    quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id == student.id)
        .order_by(models.QuizResult.completed_at.desc())
        .all()
    )
    avg_score = (
        round(sum(r.score_percent for r in quiz_results) / len(quiz_results), 1)
        if quiz_results
        else 0.0
    )
    sessions = db.query(models.StudySession).filter(models.StudySession.user_id == student.id).all()
    total_hours = round(sum(s.duration_minutes for s in sessions) / 60.0, 2)
    flashcards_count = db.query(models.Flashcard).filter(models.Flashcard.user_id == student.id).count()
    plans_count = db.query(models.StudyPlan).filter(models.StudyPlan.user_id == student.id).count()

    topics_summary = get_weak_topics_summary(db, student.id)
    attempted_topics = [t for t in topics_summary if t["total_attempts"] > 0]
    weak_topics = [t for t in attempted_topics if t["accuracy"] < 75.0]

    return {
        "id": student.id,
        "username": student.username,
        "name": student.name,
        "email": student.email or "",
        "role": student.role,
        "daily_study_goal_hours": student.daily_study_goal_hours,
        "documents_count": len(docs),
        "pdf_count": pdf_docs,
        "quizzes_attempted": len(quiz_results),
        "average_score": avg_score,
        "total_study_hours": total_hours,
        "topics_studied": len(attempted_topics),
        "weak_topics_count": len(weak_topics),
        "flashcards_count": flashcards_count,
        "study_plans_count": plans_count,
        "gemini_configured": bool(student.gemini_api_key),
        "created_at": student.created_at.isoformat(),
    }


@router.get("/overview")
def admin_overview(
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    students = (
        db.query(models.User)
        .filter(models.User.role != "admin")
        .order_by(models.User.created_at.asc())
        .all()
    )
    student_rows = [_student_summary(db, s) for s in students]
    total_docs = sum(r["documents_count"] for r in student_rows)
    total_quizzes = sum(r["quizzes_attempted"] for r in student_rows)
    scored_students = [r["average_score"] for r in student_rows if r["quizzes_attempted"] > 0]
    platform_avg = round(sum(scored_students) / len(scored_students), 1) if scored_students else 0.0
    total_hours = round(sum(r["total_study_hours"] for r in student_rows), 2)
    subjects_count = db.query(models.Subject).count()

    return {
        "stats": {
            "total_students": len(student_rows),
            "total_documents": total_docs,
            "total_quizzes": total_quizzes,
            "platform_average_score": platform_avg,
            "total_study_hours": total_hours,
            "subjects_count": subjects_count,
        },
        "students": student_rows,
    }


@router.get("/students/{student_id}")
def admin_student_detail(
    student_id: int,
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    student = db.query(models.User).filter(models.User.id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")

    summary = _student_summary(db, student)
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


@router.post("/upload-note-pdf")
async def admin_upload_note_pdf(
    file: UploadFile = File(...),
    title: str = Form(""),
    subject_name: str = Form("General"),
    module_name: str = Form("General"),
    _admin: models.User = Depends(get_admin_user),
    db: Session = Depends(get_db),
):
    """Upload a PDF or TXT note and add it into Notes Library for all students."""
    filename = file.filename or "study_note.pdf"
    lower = filename.lower()
    if not (lower.endswith(".pdf") or lower.endswith(".txt") or lower.endswith(".md")):
        raise HTTPException(status_code=400, detail="Only PDF (.pdf) and text (.txt, .md) files are supported.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    if lower.endswith(".pdf"):
        try:
            extracted_text, page_count = extract_text_from_pdf_bytes(raw_bytes)
        except NoExtractableTextError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read PDF file: {exc}")
        file_type = "pdf"
    else:
        extracted_text = raw_bytes.decode("utf-8", errors="replace").strip()
        if not extracted_text:
            raise HTTPException(status_code=400, detail="Uploaded text file is empty.")
        page_count = max(1, len(extracted_text) // 1800)
        file_type = "txt"

    saved_name = f"admin_{uuid.uuid4().hex[:8]}_{filename}"
    saved_path = UPLOADS_DIR / saved_name
    saved_path.write_bytes(raw_bytes)

    doc_title = title.strip() or filename.rsplit(".", 1)[0]
    clean_subj_name = subject_name.strip() or "General"
    category = module_name.strip() or clean_subj_name

    students = db.query(models.User).filter(models.User.role != "admin").all()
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
