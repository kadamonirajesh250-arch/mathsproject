"""Educator Class Quiz Room routes (host live quizzes in class + learner join by code)."""

import csv
import io
import json
import secrets
import string
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services.adaptive_service import get_or_create_topic, record_question_outcome
from ..services.retrieval_service import retrieve_relevant_sections
from .deps import get_current_user, get_gemini_for_user, require_educator
from .quiz import _grade_answer, _serialize_question

router = APIRouter(prefix="/api/educator", tags=["educator"])

JOIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _generate_join_code(db: Session) -> str:
    for _ in range(25):
        code = "".join(secrets.choice(JOIN_ALPHABET) for _ in range(6))
        exists = db.query(models.ClassQuizRoom.id).filter(models.ClassQuizRoom.join_code == code).first()
        if not exists:
            return code
    return "".join(secrets.choice(JOIN_ALPHABET) for _ in range(8))


class CustomQuestionInput(BaseModel):
    question_text: str
    question_type: str = "mcq"  # mcq | true_false | short_answer | fill_blank
    options: List[str] = []
    correct_answer: str
    explanation: str = ""
    topic_name: str = ""


class CreateClassRoomRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    class_name: str = ""
    subject_name: str = "General"
    document_ids: List[int] = []
    topic_names: List[str] = []
    difficulty: str = "Medium"
    question_count: int = Field(default=5, ge=1, le=20)
    question_types: List[str] = ["mcq", "true_false"]
    is_timed: bool = True
    time_limit_seconds: int = 600
    allow_retakes: bool = True
    custom_questions: List[CustomQuestionInput] = []


class UpdateClassRoomRequest(BaseModel):
    title: Optional[str] = None
    class_name: Optional[str] = None
    is_active: Optional[bool] = None
    allow_retakes: Optional[bool] = None


class SubmitClassQuizRequest(BaseModel):
    answers: Dict[str, Any]
    time_spent_seconds: int = 0
    display_name: str = ""


def _serialize_room_summary(room: models.ClassQuizRoom, db: Session) -> dict:
    subs = (
        db.query(models.ClassQuizSubmission)
        .filter(models.ClassQuizSubmission.room_id == room.id)
        .all()
    )
    q_count = db.query(models.Question).filter(models.Question.quiz_id == room.quiz_id).count()
    avg_score = round(sum(s.score_percent for s in subs) / len(subs), 1) if subs else 0.0
    top_score = max((s.score_percent for s in subs), default=0.0)
    return {
        "id": room.id,
        "quiz_id": room.quiz_id,
        "join_code": room.join_code,
        "title": room.title,
        "subject_name": room.subject_name,
        "class_name": room.class_name,
        "is_active": room.is_active,
        "allow_retakes": room.allow_retakes,
        "question_count": q_count,
        "submissions_count": len(subs),
        "average_score": avg_score,
        "top_score": top_score,
        "created_at": room.created_at.isoformat() if room.created_at else None,
    }


@router.get("/rooms")
def list_educator_rooms(
    user: models.User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    rooms = (
        db.query(models.ClassQuizRoom)
        .filter(models.ClassQuizRoom.educator_id == user.id)
        .order_by(models.ClassQuizRoom.created_at.desc())
        .all()
    )
    return {"rooms": [_serialize_room_summary(r, db) for r in rooms]}


@router.post("/rooms")
def create_class_quiz_room(
    payload: CreateClassRoomRequest,
    user: models.User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    selected_docs: List[models.Document] = []
    if payload.document_ids:
        selected_docs = (
            db.query(models.Document)
            .filter(models.Document.user_id == user.id, models.Document.id.in_(payload.document_ids))
            .all()
        )

    clean_topics = [t.strip() for t in payload.topic_names if t and t.strip()]
    subject_name = payload.subject_name.strip() or (
        db.query(models.Subject).filter(models.Subject.id == selected_docs[0].subject_id).first().name
        if selected_docs
        else "General"
    )

    subj = (
        db.query(models.Subject)
        .filter(models.Subject.user_id == user.id, models.Subject.name.ilike(subject_name))
        .first()
    )
    if not subj:
        subj = models.Subject(
            user_id=user.id,
            name=subject_name,
            color="#4f46e5",
            description=f"Class subject workspace for {subject_name}",
        )
        db.add(subj)
        db.flush()

    generated_items: List[Dict[str, Any]] = []
    for cq in payload.custom_questions:
        if not cq.question_text.strip() or not cq.correct_answer.strip():
            continue
        generated_items.append({
            "question_type": cq.question_type,
            "topic_name": cq.topic_name.strip() or (clean_topics[0] if clean_topics else subject_name),
            "difficulty": payload.difficulty,
            "question_text": cq.question_text.strip(),
            "options": cq.options if cq.options else (["True", "False"] if cq.question_type == "true_false" else None),
            "correct_answer": cq.correct_answer.strip(),
            "explanation": cq.explanation.strip() or "Verified by your educator.",
        })

    remaining_needed = max(0, payload.question_count - len(generated_items))
    ai_provider = "educator-custom"
    ai_error = None

    if remaining_needed > 0:
        if not selected_docs and not clean_topics:
            clean_topics = [payload.title.strip()]
        source_parts: List[str] = []
        if selected_docs:
            per_doc = max(2500, 20000 // len(selected_docs))
            query_str = " ".join(clean_topics) or payload.title
            for d in selected_docs:
                matched = retrieve_relevant_sections(query_str, [d], top_k=3) if query_str else []
                excerpt = "\n".join(f"### {s['section']}\n{s['content']}" for s in matched) if matched else d.extracted_text[:per_doc]
                source_parts.append(f"[Document: {d.title}]\n{excerpt[:per_doc]}")

        gemini = get_gemini_for_user(user)
        gen_res = gemini.generate_quiz(
            source_text="\n\n".join(source_parts),
            subject_name=subj.name,
            module_name=payload.class_name.strip() or subj.name,
            topic_name=", ".join(clean_topics[:3]) or payload.title.strip(),
            difficulty=payload.difficulty,
            count=remaining_needed,
            question_types=payload.question_types or ["mcq", "true_false"],
            selected_doc_titles=[d.title for d in selected_docs],
            selected_topics=clean_topics,
        )
        generated_items.extend(gen_res.get("questions", []))
        ai_provider = gen_res.get("ai_provider", "gemini")
        ai_error = gen_res.get("ai_error")

    if not generated_items:
        raise HTTPException(
            status_code=400,
            detail="Could not create questions. Select notes, provide topics, or add custom questions.",
        )

    quiz = models.Quiz(
        user_id=user.id,
        subject_id=subj.id,
        document_id=selected_docs[0].id if len(selected_docs) == 1 else None,
        module_name=payload.class_name.strip() or subj.name,
        topic_name=(", ".join(clean_topics[:3]) or payload.title.strip())[:190],
        title=payload.title.strip(),
        difficulty=payload.difficulty,
        question_count=len(generated_items),
        question_types_json=json.dumps(payload.question_types or ["mcq"]),
        is_timed=payload.is_timed,
        time_limit_seconds=max(60, int(payload.time_limit_seconds)) if payload.is_timed else 0,
        focus_weak_topics=False,
    )
    db.add(quiz)
    db.flush()

    serialized_qs = []
    for item in generated_items:
        t_name = str(item.get("topic_name") or (clean_topics[0] if clean_topics else subj.name)).strip()
        topic_obj = get_or_create_topic(db, subj.id, t_name, payload.class_name.strip() or subj.name)
        opts = item.get("options")
        corr = item.get("correct_answer", "")
        if isinstance(corr, dict):
            corr = json.dumps(corr)
        q = models.Question(
            quiz_id=quiz.id,
            topic_id=topic_obj.id,
            topic_name=t_name,
            question_type=item.get("question_type", "mcq"),
            difficulty=item.get("difficulty", payload.difficulty),
            question_text=str(item.get("question_text", "")),
            options_json=json.dumps(opts) if opts is not None else None,
            correct_answer=str(corr),
            explanation=str(item.get("explanation", "")),
        )
        db.add(q)
        db.flush()
        serialized_qs.append(_serialize_question(q, include_answer=True))

    join_code = _generate_join_code(db)
    room = models.ClassQuizRoom(
        educator_id=user.id,
        quiz_id=quiz.id,
        join_code=join_code,
        title=payload.title.strip(),
        subject_name=subj.name,
        class_name=payload.class_name.strip(),
        is_active=True,
        allow_retakes=payload.allow_retakes,
    )
    db.add(room)
    db.commit()
    db.refresh(room)

    return {
        "room": _serialize_room_summary(room, db),
        "questions": serialized_qs,
        "ai_provider": ai_provider,
        "ai_error": ai_error,
    }


@router.get("/rooms/{room_id}")
def get_class_room_details(
    room_id: int,
    user: models.User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    room = (
        db.query(models.ClassQuizRoom)
        .filter(models.ClassQuizRoom.id == room_id, models.ClassQuizRoom.educator_id == user.id)
        .first()
    )
    if not room:
        raise HTTPException(status_code=404, detail="Class quiz room not found.")

    quiz = db.query(models.Quiz).filter(models.Quiz.id == room.quiz_id).first()
    questions = db.query(models.Question).filter(models.Question.quiz_id == room.quiz_id).order_by(models.Question.id.asc()).all()
    subs = (
        db.query(models.ClassQuizSubmission)
        .filter(models.ClassQuizSubmission.room_id == room.id)
        .order_by(models.ClassQuizSubmission.score_percent.desc(), models.ClassQuizSubmission.time_spent_seconds.asc())
        .all()
    )

    # Aggregate question-wise accuracy from submissions
    q_stats: Dict[int, Dict[str, Any]] = {
        q.id: {"question_id": q.id, "question_text": q.question_text, "topic_name": q.topic_name, "attempts": 0, "correct": 0}
        for q in questions
    }
    submissions_out = []
    for s in subs:
        try:
            ans_list = json.loads(s.answers_json or "[]")
        except json.JSONDecodeError:
            ans_list = []
        for a in ans_list:
            qid = a.get("question_id")
            if qid in q_stats:
                q_stats[qid]["attempts"] += 1
                if a.get("is_correct"):
                    q_stats[qid]["correct"] += 1
        submissions_out.append({
            "id": s.id,
            "student_id": s.student_id,
            "student_name": s.student_name,
            "score_percent": s.score_percent,
            "correct_answers": s.correct_answers,
            "wrong_answers": s.wrong_answers,
            "total_questions": s.total_questions,
            "time_spent_seconds": s.time_spent_seconds,
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
        })

    question_analytics = []
    for st in q_stats.values():
        acc = round((st["correct"] / st["attempts"]) * 100.0, 1) if st["attempts"] else 0.0
        question_analytics.append({**st, "accuracy_percent": acc})

    return {
        "room": _serialize_room_summary(room, db),
        "quiz": {
            "id": quiz.id,
            "difficulty": quiz.difficulty,
            "is_timed": quiz.is_timed,
            "time_limit_seconds": quiz.time_limit_seconds,
        } if quiz else None,
        "questions": [_serialize_question(q, include_answer=True) for q in questions],
        "submissions": submissions_out,
        "question_analytics": question_analytics,
    }


@router.patch("/rooms/{room_id}")
def update_class_room(
    room_id: int,
    payload: UpdateClassRoomRequest,
    user: models.User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    room = (
        db.query(models.ClassQuizRoom)
        .filter(models.ClassQuizRoom.id == room_id, models.ClassQuizRoom.educator_id == user.id)
        .first()
    )
    if not room:
        raise HTTPException(status_code=404, detail="Class quiz room not found.")

    if payload.title is not None and payload.title.strip():
        room.title = payload.title.strip()
    if payload.class_name is not None:
        room.class_name = payload.class_name.strip()
    if payload.is_active is not None:
        room.is_active = bool(payload.is_active)
    if payload.allow_retakes is not None:
        room.allow_retakes = bool(payload.allow_retakes)

    db.commit()
    db.refresh(room)
    return {"room": _serialize_room_summary(room, db)}


@router.delete("/rooms/{room_id}")
def delete_class_room(
    room_id: int,
    user: models.User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    room = (
        db.query(models.ClassQuizRoom)
        .filter(models.ClassQuizRoom.id == room_id, models.ClassQuizRoom.educator_id == user.id)
        .first()
    )
    if not room:
        raise HTTPException(status_code=404, detail="Class quiz room not found.")
    db.delete(room)
    db.commit()
    return {"status": "deleted", "id": room_id}


@router.get("/rooms/{room_id}/export")
def export_class_room_csv(
    room_id: int,
    user: models.User = Depends(require_educator),
    db: Session = Depends(get_db),
):
    room = (
        db.query(models.ClassQuizRoom)
        .filter(models.ClassQuizRoom.id == room_id, models.ClassQuizRoom.educator_id == user.id)
        .first()
    )
    if not room:
        raise HTTPException(status_code=404, detail="Class quiz room not found.")

    subs = (
        db.query(models.ClassQuizSubmission)
        .filter(models.ClassQuizSubmission.room_id == room.id)
        .order_by(models.ClassQuizSubmission.score_percent.desc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Rank", "Student Name", "Score %", "Correct", "Wrong", "Total Questions", "Time Spent (s)", "Submitted At"])
    for idx, s in enumerate(subs, start=1):
        writer.writerow([
            idx,
            s.student_name,
            s.score_percent,
            s.correct_answers,
            s.wrong_answers,
            s.total_questions,
            s.time_spent_seconds,
            s.submitted_at.isoformat() if s.submitted_at else "",
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="class_quiz_{room.join_code}.csv"'},
    )


# ------------------------------------------------------------------
# LEARNER / STUDENT CLASS QUIZ JOIN & SUBMISSION ENDPOINTS
# ------------------------------------------------------------------
@router.get("/join/{join_code}")
def join_class_quiz_by_code(
    join_code: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = join_code.strip().upper()
    room = db.query(models.ClassQuizRoom).filter(models.ClassQuizRoom.join_code == code).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"No class quiz found for code '{code}'.")
    if not room.is_active:
        raise HTTPException(status_code=400, detail="This class quiz session has been closed by the educator.")

    if not room.allow_retakes:
        already = (
            db.query(models.ClassQuizSubmission)
            .filter(models.ClassQuizSubmission.room_id == room.id, models.ClassQuizSubmission.student_id == user.id)
            .first()
        )
        if already:
            raise HTTPException(
                status_code=400,
                detail=f"You already submitted this class quiz (Score: {already.score_percent}%). Retakes are disabled by the educator.",
            )

    quiz = db.query(models.Quiz).filter(models.Quiz.id == room.quiz_id).first()
    questions = (
        db.query(models.Question)
        .filter(models.Question.quiz_id == room.quiz_id)
        .order_by(models.Question.id.asc())
        .all()
    )
    educator = db.query(models.User).filter(models.User.id == room.educator_id).first()
    return {
        "room": {
            "id": room.id,
            "join_code": room.join_code,
            "title": room.title,
            "subject_name": room.subject_name,
            "class_name": room.class_name,
            "educator_name": educator.name if educator else "Educator",
            "is_timed": quiz.is_timed if quiz else False,
            "time_limit_seconds": quiz.time_limit_seconds if quiz else 0,
            "allow_retakes": room.allow_retakes,
        },
        "questions": [_serialize_question(q, include_answer=False) for q in questions],
    }


@router.post("/join/{join_code}/submit")
def submit_class_quiz(
    join_code: str,
    payload: SubmitClassQuizRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    code = join_code.strip().upper()
    room = db.query(models.ClassQuizRoom).filter(models.ClassQuizRoom.join_code == code).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"No class quiz found for code '{code}'.")
    if not room.is_active:
        raise HTTPException(status_code=400, detail="This class quiz session is closed.")

    if not room.allow_retakes:
        already = (
            db.query(models.ClassQuizSubmission)
            .filter(models.ClassQuizSubmission.room_id == room.id, models.ClassQuizSubmission.student_id == user.id)
            .first()
        )
        if already:
            raise HTTPException(status_code=400, detail="Retakes are disabled for this class quiz.")

    questions = (
        db.query(models.Question)
        .filter(models.Question.quiz_id == room.quiz_id)
        .order_by(models.Question.id.asc())
        .all()
    )
    if not questions:
        raise HTTPException(status_code=400, detail="Class quiz has no questions.")

    quiz_obj = db.query(models.Quiz).filter(models.Quiz.id == room.quiz_id).first()
    correct = 0
    details = []
    for q in questions:
        given = payload.answers.get(str(q.id), payload.answers.get(q.id))
        is_ok = _grade_answer(q, given)
        if is_ok:
            correct += 1
        record_question_outcome(
            db=db,
            user_id=user.id,
            subject_id=quiz_obj.subject_id if quiz_obj else None,
            question=q,
            is_correct=is_ok,
        )
        try:
            corr_val = json.loads(q.correct_answer) if q.question_type == "match_following" else q.correct_answer
        except Exception:
            corr_val = q.correct_answer
        details.append({
            "question_id": q.id,
            "question_text": q.question_text,
            "topic_name": q.topic_name,
            "question_type": q.question_type,
            "user_answer": given,
            "correct_answer": corr_val,
            "is_correct": is_ok,
            "explanation": q.explanation,
        })

    total = len(questions)
    wrong = total - correct
    score_percent = round((correct / total) * 100.0, 1)
    student_display = payload.display_name.strip() or user.name

    sub = models.ClassQuizSubmission(
        room_id=room.id,
        student_id=user.id,
        student_name=student_display,
        score_percent=score_percent,
        correct_answers=correct,
        wrong_answers=wrong,
        total_questions=total,
        time_spent_seconds=max(0, int(payload.time_spent_seconds)),
        answers_json=json.dumps(details),
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    all_subs = (
        db.query(models.ClassQuizSubmission)
        .filter(models.ClassQuizSubmission.room_id == room.id)
        .order_by(models.ClassQuizSubmission.score_percent.desc(), models.ClassQuizSubmission.time_spent_seconds.asc())
        .all()
    )
    rank = next((i + 1 for i, item in enumerate(all_subs) if item.id == sub.id), 1)

    return {
        "submission": {
            "id": sub.id,
            "room_title": room.title,
            "join_code": room.join_code,
            "student_name": student_display,
            "score_percent": score_percent,
            "correct_answers": correct,
            "wrong_answers": wrong,
            "total_questions": total,
            "time_spent_seconds": sub.time_spent_seconds,
            "rank": rank,
            "total_participants": len(all_subs),
            "details": details,
        }
    }


@router.get("/my-submissions")
def list_my_class_submissions(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    subs = (
        db.query(models.ClassQuizSubmission)
        .filter(models.ClassQuizSubmission.student_id == user.id)
        .order_by(models.ClassQuizSubmission.submitted_at.desc())
        .limit(50)
        .all()
    )
    room_map = {
        r.id: r
        for r in db.query(models.ClassQuizRoom).all()
    }
    out = []
    for s in subs:
        rm = room_map.get(s.room_id)
        out.append({
            "id": s.id,
            "join_code": rm.join_code if rm else "",
            "title": rm.title if rm else "Class Quiz",
            "subject_name": rm.subject_name if rm else "General",
            "score_percent": s.score_percent,
            "correct_answers": s.correct_answers,
            "total_questions": s.total_questions,
            "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
        })
    return {"submissions": out}
