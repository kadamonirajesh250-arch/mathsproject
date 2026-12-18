"""Ask Study Buddy chatbot and Teach Me Mode routes (grounded across stored notes)."""

import json
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services.retrieval_service import retrieve_relevant_sections
from .deps import get_current_user, get_gemini_for_user

router = APIRouter(prefix="/api/chat", tags=["chat"])


class AskChatRequest(BaseModel):
    message: str
    mode: str = "simple"  # simple | exam
    session_id: str = "default"
    document_ids: List[int] = []


class TeachStartRequest(BaseModel):
    topic_name: str
    subject_id: Optional[int] = None
    document_ids: List[int] = []


class TeachEvaluateRequest(BaseModel):
    teach_session_id: int
    student_explanation: str


@router.post("/ask")
def ask_study_buddy(
    payload: AskChatRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    question = payload.message.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    mode = "exam" if payload.mode == "exam" else "simple"
    docs_q = db.query(models.Document).filter(models.Document.user_id == user.id)
    if payload.document_ids:
        docs_q = docs_q.filter(models.Document.id.in_(payload.document_ids))
    docs = docs_q.all()
    retrieved = retrieve_relevant_sections(question, docs, top_k=4)

    past = (
        db.query(models.ChatMessage)
        .filter(models.ChatMessage.user_id == user.id, models.ChatMessage.session_id == payload.session_id)
        .order_by(models.ChatMessage.created_at.asc())
        .all()
    )
    history = [{"role": m.role, "message": m.message} for m in past[-8:]]

    gemini = get_gemini_for_user(user)
    ai_res = gemini.answer_question(
        question=question,
        retrieved_sections=retrieved,
        mode=mode,
        history=history,
    )

    sources_summary = [
        {
            "document_id": s["document_id"],
            "document_title": s["document_title"],
            "module_name": s["module_name"],
            "section": s["section"],
            "snippet": s["content"][:220] + ("..." if len(s["content"]) > 220 else ""),
            "score": s["score"],
        }
        for s in retrieved
    ]

    user_msg = models.ChatMessage(
        user_id=user.id,
        session_id=payload.session_id,
        role="user",
        mode=mode,
        message=question,
        sources_json="[]",
        beyond_notes=False,
    )
    assistant_msg = models.ChatMessage(
        user_id=user.id,
        session_id=payload.session_id,
        role="assistant",
        mode=mode,
        message=ai_res["answer"],
        sources_json=json.dumps(sources_summary),
        beyond_notes=bool(ai_res.get("beyond_notes")),
    )
    db.add(user_msg)
    db.add(assistant_msg)

    subj = db.query(models.Subject).filter(models.Subject.user_id == user.id).first()
    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=subj.id if subj else None,
            activity_type="assistant",
            duration_minutes=10.0,
            notes=f"Asked Study Buddy ({mode}): {question[:80]}",
        )
    )
    db.commit()
    db.refresh(assistant_msg)

    return {
        "reply": {
            "id": assistant_msg.id,
            "role": "assistant",
            "mode": mode,
            "message": assistant_msg.message,
            "sources": sources_summary,
            "beyond_notes": assistant_msg.beyond_notes,
            "ai_provider": ai_res.get("ai_provider", "gemini"),
            "ai_error": ai_res.get("ai_error"),
            "created_at": assistant_msg.created_at.isoformat(),
        }
    }


@router.get("/history")
def get_chat_history(
    session_id: str = "default",
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    msgs = (
        db.query(models.ChatMessage)
        .filter(models.ChatMessage.user_id == user.id, models.ChatMessage.session_id == session_id)
        .order_by(models.ChatMessage.created_at.asc())
        .all()
    )
    return {
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "mode": m.mode,
                "message": m.message,
                "sources": json.loads(m.sources_json or "[]"),
                "beyond_notes": m.beyond_notes,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ]
    }


@router.delete("/history")
def clear_chat_history(
    session_id: str = "default",
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(models.ChatMessage).filter(
        models.ChatMessage.user_id == user.id, models.ChatMessage.session_id == session_id
    ).delete()
    db.commit()
    return {"status": "cleared"}


@router.post("/teach/start")
def start_teach_me(
    payload: TeachStartRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic_name = payload.topic_name.strip()
    if not topic_name:
        raise HTTPException(status_code=400, detail="Topic name is required.")

    docs_q = db.query(models.Document).filter(models.Document.user_id == user.id)
    if payload.document_ids:
        docs_q = docs_q.filter(models.Document.id.in_(payload.document_ids))
    docs = docs_q.all()
    retrieved = retrieve_relevant_sections(topic_name, docs, top_k=3)
    notes_context = "\n\n".join(f"[{s['document_title']} - {s['section']}]\n{s['content']}" for s in retrieved)

    gemini = get_gemini_for_user(user)
    res = gemini.teach_me_explain(topic_name, notes_context)

    subj = db.query(models.Subject).filter(models.Subject.user_id == user.id).first()
    session = models.TeachSession(
        user_id=user.id,
        subject_id=payload.subject_id or (subj.id if subj else None),
        topic_name=topic_name,
        status="explained",
        ai_explanation=res["explanation"],
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return {
        "session": {
            "id": session.id,
            "topic_name": session.topic_name,
            "status": session.status,
            "ai_explanation": session.ai_explanation,
            "ai_provider": res.get("ai_provider"),
            "ai_error": res.get("ai_error"),
        }
    }


@router.post("/teach/evaluate")
def evaluate_teach_me(
    payload: TeachEvaluateRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = (
        db.query(models.TeachSession)
        .filter(models.TeachSession.id == payload.teach_session_id, models.TeachSession.user_id == user.id)
        .first()
    )
    if not session:
        raise HTTPException(status_code=404, detail="Teach Me session not found.")
    if not payload.student_explanation.strip():
        raise HTTPException(status_code=400, detail="Please write your explanation first.")

    gemini = get_gemini_for_user(user)
    eval_res = gemini.teach_me_evaluate(
        topic_name=session.topic_name,
        ai_explanation=session.ai_explanation,
        student_explanation=payload.student_explanation.strip(),
    )

    session.student_explanation = payload.student_explanation.strip()
    session.status = "evaluated"
    session.score = float(eval_res.get("score", 70))
    session.follow_up_question = eval_res.get("follow_up_question", "")
    session.evaluation_json = json.dumps(eval_res)
    session.updated_at = datetime.now(timezone.utc)

    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=session.subject_id,
            activity_type="teach_me",
            duration_minutes=15.0,
            notes=f"Teach Me Mode on {session.topic_name} (score: {session.score}%)",
        )
    )
    db.commit()
    db.refresh(session)
    return {
        "evaluation": eval_res,
        "session_id": session.id,
    }


@router.get("/teach/history")
def list_teach_sessions(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = (
        db.query(models.TeachSession)
        .filter(models.TeachSession.user_id == user.id)
        .order_by(models.TeachSession.created_at.desc())
        .limit(15)
        .all()
    )
    return {
        "sessions": [
            {
                "id": s.id,
                "topic_name": s.topic_name,
                "status": s.status,
                "ai_explanation": s.ai_explanation,
                "student_explanation": s.student_explanation,
                "evaluation": json.loads(s.evaluation_json or "{}"),
                "follow_up_question": s.follow_up_question,
                "score": s.score,
                "created_at": s.created_at.isoformat(),
            }
            for s in sessions
        ]
    }
