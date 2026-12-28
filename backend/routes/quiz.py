"""Quiz Practice and Adaptive Weak-Topic Quiz routes (multi-document & topic-aware)."""

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services.adaptive_service import (
    get_or_create_topic,
    get_weak_topics_summary,
    record_question_outcome,
)
from ..services.retrieval_service import retrieve_relevant_sections
from .deps import get_current_user, get_gemini_for_user

router = APIRouter(prefix="/api/quiz", tags=["quiz"])


class GenerateQuizRequest(BaseModel):
    subject_id: Optional[int] = None
    document_id: Optional[int] = None
    document_ids: List[int] = []
    module_name: str = ""
    topic_name: str = ""
    topic_names: List[str] = []
    difficulty: str = "Medium"
    question_count: int = 5
    question_types: List[str] = ["mcq", "true_false", "fill_blank"]
    is_timed: bool = False
    time_limit_seconds: int = 300
    focus_weak_topics: bool = False


class SubmitQuizRequest(BaseModel):
    answers: Dict[str, Any]  # question_id (str) -> answer
    time_spent_seconds: int = 0


def _serialize_question(q: models.Question, include_answer: bool = False) -> dict:
    options = None
    if q.options_json:
        try:
            options = json.loads(q.options_json)
        except json.JSONDecodeError:
            options = []
    data = {
        "id": q.id,
        "topic_name": q.topic_name,
        "question_type": q.question_type,
        "difficulty": q.difficulty,
        "question_text": q.question_text,
        "options": options,
    }
    if include_answer:
        try:
            corr = json.loads(q.correct_answer) if q.question_type == "match_following" else q.correct_answer
        except Exception:
            corr = q.correct_answer
        data["correct_answer"] = corr
        data["explanation"] = q.explanation
    return data


def _grade_answer(q: models.Question, user_answer: Any) -> bool:
    if user_answer is None:
        return False

    if q.question_type == "match_following":
        try:
            expected_map = json.loads(q.correct_answer)
        except Exception:
            return False
        if not isinstance(user_answer, dict) or not isinstance(expected_map, dict):
            return False
        if not expected_map:
            return False
        return all(
            str(user_answer.get(k, "")).strip().lower() == str(v).strip().lower()
            for k, v in expected_map.items()
        )

    expected = str(q.correct_answer).strip().lower()
    given = str(user_answer).strip().lower()
    if not given:
        return False

    if q.question_type in {"mcq", "true_false"}:
        return given == expected

    if q.question_type == "fill_blank":
        clean_exp = re.sub(r"[^a-z0-9\s]", "", expected)
        clean_giv = re.sub(r"[^a-z0-9\s]", "", given)
        return clean_giv == clean_exp or (len(clean_exp) > 3 and clean_exp in clean_giv)

    if expected in given or given in expected:
        return True
    exp_tokens = {w for w in re.findall(r"[a-z0-9]+", expected) if len(w) > 2}
    giv_tokens = {w for w in re.findall(r"[a-z0-9]+", given) if len(w) > 2}
    if not exp_tokens:
        return given == expected
    overlap = len(exp_tokens & giv_tokens) / len(exp_tokens)
    return overlap >= 0.5


@router.post("/generate")
def generate_quiz(
    payload: GenerateQuizRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    count = max(1, min(20, int(payload.question_count)))

    # Resolve selected documents (multi-doc document_ids or single document_id)
    selected_ids: List[int] = [int(i) for i in (payload.document_ids or []) if i]
    if payload.document_id and payload.document_id not in selected_ids:
        selected_ids.append(int(payload.document_id))

    selected_docs: List[models.Document] = []
    if selected_ids:
        selected_docs = (
            db.query(models.Document)
            .filter(models.Document.user_id == user.id, models.Document.id.in_(selected_ids))
            .all()
        )
    else:
        docs_q = db.query(models.Document).filter(models.Document.user_id == user.id)
        if payload.subject_id:
            docs_q = docs_q.filter(models.Document.subject_id == payload.subject_id)
        if payload.module_name:
            mod_docs = docs_q.filter(models.Document.module_name == payload.module_name).all()
            selected_docs = mod_docs or docs_q.all()
        else:
            selected_docs = docs_q.order_by(models.Document.created_at.desc()).all()

    subj = None
    if payload.subject_id:
        subj = (
            db.query(models.Subject)
            .filter(models.Subject.id == payload.subject_id, models.Subject.user_id == user.id)
            .first()
        )
    if not subj and selected_docs:
        subj = db.query(models.Subject).filter(models.Subject.id == selected_docs[0].subject_id).first()
    if not subj:
        subj = db.query(models.Subject).filter(models.Subject.user_id == user.id).first()

    # Combine explicit topic_names + topic_name
    selected_topics: List[str] = [t.strip() for t in (payload.topic_names or []) if t and t.strip()]
    if payload.topic_name and payload.topic_name.strip() and payload.topic_name.strip() not in selected_topics:
        selected_topics.append(payload.topic_name.strip())

    # If user selected documents without narrowing topics, gather topics from those documents
    inferred_doc_topics: List[str] = []
    for d in selected_docs:
        for dt in json.loads(d.extracted_topics_json or "[]"):
            if dt and dt not in inferred_doc_topics:
                inferred_doc_topics.append(dt)

    effective_topics = selected_topics or inferred_doc_topics[:10]
    topic_label = ", ".join(selected_topics[:4]) if selected_topics else (
        f"Topics from {len(selected_docs)} selected note(s)" if selected_docs else (payload.module_name.strip() or "Mixed Topics")
    )
    module_label = payload.module_name.strip() or (subj.name if subj else "General")

    if not selected_docs and not selected_topics and not payload.focus_weak_topics:
        raise HTTPException(
            status_code=400,
            detail="Please upload/paste/create at least one note or specify a topic before starting a quiz.",
        )

    # Distribute text budget across ALL selected documents, prioritizing sections matching selected topics
    source_parts: List[str] = []
    if selected_docs:
        per_doc_limit = max(2500, 26000 // max(1, len(selected_docs)))
        query_str = " ".join(selected_topics)
        for d in selected_docs:
            doc_excerpt = ""
            if query_str.strip():
                matched_secs = retrieve_relevant_sections(query_str, [d], top_k=4)
                if matched_secs:
                    doc_excerpt = "\n".join(f"### {s['section']}\n{s['content']}" for s in matched_secs)
            if not doc_excerpt:
                doc_excerpt = d.extracted_text[:per_doc_limit]
            elif len(doc_excerpt) < per_doc_limit // 2:
                doc_excerpt = (doc_excerpt + "\n\n" + d.extracted_text)[:per_doc_limit]
            source_parts.append(f"[Document: {d.title}]\n{doc_excerpt[:per_doc_limit]}")

    weak_topic_names: List[str] = []
    due_missed_questions: List[models.Question] = []

    if payload.focus_weak_topics:
        weak_list = get_weak_topics_summary(db, user.id)
        weak_topic_names = [
            w["name"]
            for w in weak_list
            if w["total_attempts"] > 0 and w["accuracy"] < 75.0
        ][:5]
        if not weak_topic_names:
            weak_topic_names = [w["name"] for w in weak_list[:3]]
        if not selected_topics and weak_topic_names:
            topic_label = ", ".join(weak_topic_names[:3])
            effective_topics = weak_topic_names

        now = datetime.now(timezone.utc)
        user_quiz_ids = [q.id for q in db.query(models.Quiz.id).filter(models.Quiz.user_id == user.id).all()]
        if user_quiz_ids:
            missed_pool = (
                db.query(models.Question)
                .filter(
                    models.Question.quiz_id.in_(user_quiz_ids),
                    models.Question.incorrect_count > 0,
                )
                .order_by(models.Question.next_revision_at.asc())
                .all()
            )
            due_missed_questions = [
                mq for mq in missed_pool
                if not mq.question_text.startswith("Practice question on ")
                and (mq.next_revision_at is None or mq.next_revision_at.replace(tzinfo=timezone.utc) <= now)
            ][: max(1, count // 2)]

    need_new = max(0, count - len(due_missed_questions))
    generated_items: List[Dict[str, Any]] = []
    ai_provider = "spaced-repetition"
    ai_error = None

    if need_new > 0:
        gemini = get_gemini_for_user(user)
        gen_res = gemini.generate_quiz(
            source_text="\n\n".join(source_parts),
            subject_name=subj.name if subj else "General",
            module_name=module_label,
            topic_name=topic_label,
            difficulty=payload.difficulty,
            count=need_new,
            question_types=payload.question_types or ["mcq"],
            weak_topics=weak_topic_names,
            selected_doc_titles=[d.title for d in selected_docs],
            selected_topics=effective_topics,
        )
        generated_items = gen_res.get("questions", [])
        ai_provider = gen_res.get("ai_provider", "gemini")
        ai_error = gen_res.get("ai_error")

    title_prefix = (
        "Weak Topics Revision Quiz"
        if payload.focus_weak_topics
        else (selected_docs[0].title if len(selected_docs) == 1 and not selected_topics else topic_label)
    )
    quiz = models.Quiz(
        user_id=user.id,
        subject_id=subj.id if subj else None,
        document_id=selected_docs[0].id if len(selected_docs) == 1 else None,
        module_name=module_label or "General",
        topic_name=topic_label[:190] or "Mixed Topics",
        title=f"{title_prefix[:180]} ({payload.difficulty})",
        difficulty=payload.difficulty,
        question_count=len(due_missed_questions) + len(generated_items),
        question_types_json=json.dumps(payload.question_types or ["mcq"]),
        is_timed=payload.is_timed,
        time_limit_seconds=payload.time_limit_seconds if payload.is_timed else 0,
        focus_weak_topics=payload.focus_weak_topics,
    )
    db.add(quiz)
    db.flush()

    created_questions: List[models.Question] = []

    for mq in due_missed_questions:
        nq = models.Question(
            quiz_id=quiz.id,
            topic_id=mq.topic_id,
            topic_name=mq.topic_name,
            question_type=mq.question_type,
            difficulty=mq.difficulty,
            question_text=f"[Revision Repeat] {mq.question_text}",
            options_json=mq.options_json,
            correct_answer=mq.correct_answer,
            explanation=mq.explanation,
        )
        db.add(nq)
        created_questions.append(nq)

    for item in generated_items:
        t_name = item.get("topic_name") or (effective_topics[0] if effective_topics else "General")
        topic_obj = get_or_create_topic(db, subj.id, t_name, module_label or "General") if subj else None
        q_type = item.get("question_type", "mcq")
        opts = item.get("options")
        corr = item.get("correct_answer", "")
        if q_type == "match_following" and isinstance(corr, dict):
            corr_str = json.dumps(corr)
        else:
            corr_str = str(corr)

        nq = models.Question(
            quiz_id=quiz.id,
            topic_id=topic_obj.id if topic_obj else None,
            topic_name=topic_obj.name if topic_obj else t_name,
            question_type=q_type,
            difficulty=item.get("difficulty", payload.difficulty),
            question_text=item.get("question_text", "Question"),
            options_json=json.dumps(opts) if opts is not None else "[]",
            correct_answer=corr_str,
            explanation=item.get("explanation", ""),
        )
        db.add(nq)
        created_questions.append(nq)

    quiz.question_count = len(created_questions)
    db.commit()
    db.refresh(quiz)

    return {
        "ai_provider": ai_provider,
        "ai_error": ai_error,
        "selected_documents": [{"id": d.id, "title": d.title} for d in selected_docs],
        "selected_topics": effective_topics,
        "quiz": {
            "id": quiz.id,
            "title": quiz.title,
            "module_name": quiz.module_name,
            "topic_name": quiz.topic_name,
            "difficulty": quiz.difficulty,
            "question_count": quiz.question_count,
            "is_timed": quiz.is_timed,
            "time_limit_seconds": quiz.time_limit_seconds,
            "focus_weak_topics": quiz.focus_weak_topics,
            "questions": [_serialize_question(q, include_answer=False) for q in quiz.questions],
        },
    }


@router.get("/list")
def list_quizzes(
    q: Optional[str] = None,
    difficulty: Optional[str] = None,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id == user.id)
        .order_by(models.QuizResult.completed_at.desc())
        .limit(100)
        .all()
    )
    quiz_map = {
        qz.id: qz for qz in db.query(models.Quiz).filter(models.Quiz.user_id == user.id).all()
    }
    subj_map = {
        s.id: s.name for s in db.query(models.Subject).filter(models.Subject.user_id == user.id).all()
    }

    q_filter = (q or "").strip().lower()
    diff_filter = (difficulty or "").strip().lower()

    history = []
    for r in results:
        qz = quiz_map.get(r.quiz_id)
        title = qz.title if qz else f"Quiz #{r.quiz_id}"
        topic_name = qz.topic_name if qz else "Mixed"
        mod_name = qz.module_name if qz else "General"
        diff = qz.difficulty if qz else "Medium"
        subj_name = subj_map.get(r.subject_id, "General")

        if q_filter and (
            q_filter not in title.lower()
            and q_filter not in (topic_name or "").lower()
            and q_filter not in (subj_name or "").lower()
        ):
            continue
        if diff_filter and diff_filter != "all" and diff.lower() != diff_filter:
            continue

        history.append(
            {
                "result_id": r.id,
                "quiz_id": r.quiz_id,
                "title": title,
                "subject_name": subj_name,
                "module_name": mod_name,
                "topic_name": topic_name,
                "difficulty": diff,
                "score_percent": r.score_percent,
                "correct_answers": r.correct_answers,
                "wrong_answers": r.wrong_answers,
                "total_questions": r.total_questions,
                "time_spent_seconds": r.time_spent_seconds,
                "completed_at": r.completed_at.isoformat(),
            }
        )
    return {"history": history}


@router.get("/results/{result_id}")
def get_quiz_result_detail(
    result_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch full question-by-question review for a past quiz attempt."""
    res = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.id == result_id, models.QuizResult.user_id == user.id)
        .first()
    )
    if not res:
        raise HTTPException(status_code=404, detail="Quiz history entry not found.")

    qz = db.query(models.Quiz).filter(models.Quiz.id == res.quiz_id, models.Quiz.user_id == user.id).first()
    subj = db.query(models.Subject).filter(models.Subject.id == res.subject_id).first() if res.subject_id else None

    try:
        details = json.loads(res.answers_json or "[]")
    except json.JSONDecodeError:
        details = []

    if not details and qz and qz.questions:
        details = [_serialize_question(q, include_answer=True) for q in qz.questions]

    return {
        "result": {
            "id": res.id,
            "result_id": res.id,
            "quiz_id": res.quiz_id,
            "title": qz.title if qz else f"Quiz #{res.quiz_id}",
            "subject_name": subj.name if subj else "General",
            "topic_name": qz.topic_name if qz else "Mixed",
            "difficulty": qz.difficulty if qz else "Medium",
            "score_percent": res.score_percent,
            "correct_answers": res.correct_answers,
            "wrong_answers": res.wrong_answers,
            "total_questions": res.total_questions,
            "time_spent_seconds": res.time_spent_seconds,
            "completed_at": res.completed_at.isoformat(),
            "details": details,
        }
    }


@router.delete("/results/{result_id}")
def delete_quiz_result(
    result_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a quiz attempt from Quiz History."""
    res = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.id == result_id, models.QuizResult.user_id == user.id)
        .first()
    )
    if not res:
        raise HTTPException(status_code=404, detail="Quiz history entry not found.")
    db.delete(res)
    db.commit()
    return {"status": "deleted", "result_id": result_id}


@router.get("/{quiz_id}")
def get_quiz(
    quiz_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quiz = (
        db.query(models.Quiz)
        .filter(models.Quiz.id == quiz_id, models.Quiz.user_id == user.id)
        .first()
    )
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    return {
        "quiz": {
            "id": quiz.id,
            "title": quiz.title,
            "module_name": quiz.module_name,
            "topic_name": quiz.topic_name,
            "difficulty": quiz.difficulty,
            "question_count": quiz.question_count,
            "is_timed": quiz.is_timed,
            "time_limit_seconds": quiz.time_limit_seconds,
            "focus_weak_topics": quiz.focus_weak_topics,
            "questions": [_serialize_question(q, include_answer=False) for q in quiz.questions],
        }
    }


@router.post("/{quiz_id}/submit")
def submit_quiz(
    quiz_id: int,
    payload: SubmitQuizRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quiz = (
        db.query(models.Quiz)
        .filter(models.Quiz.id == quiz_id, models.Quiz.user_id == user.id)
        .first()
    )
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found.")
    if not quiz.questions:
        raise HTTPException(status_code=400, detail="Quiz has no questions.")

    correct_count = 0
    wrong_count = 0
    detailed_answers = []

    for q in quiz.questions:
        given = payload.answers.get(str(q.id))
        is_correct = _grade_answer(q, given)
        if is_correct:
            correct_count += 1
        else:
            wrong_count += 1

        record_question_outcome(
            db=db,
            user_id=user.id,
            subject_id=quiz.subject_id,
            question=q,
            is_correct=is_correct,
        )

        serialized = _serialize_question(q, include_answer=True)
        serialized["user_answer"] = given
        serialized["is_correct"] = is_correct
        detailed_answers.append(serialized)

    total = len(quiz.questions)
    score_percent = round((correct_count / total) * 100.0, 1)

    result = models.QuizResult(
        quiz_id=quiz.id,
        user_id=user.id,
        subject_id=quiz.subject_id,
        score_percent=score_percent,
        correct_answers=correct_count,
        wrong_answers=wrong_count,
        total_questions=total,
        answers_json=json.dumps(detailed_answers),
        time_spent_seconds=max(1, int(payload.time_spent_seconds)),
    )
    db.add(result)

    study_mins = max(5.0, round(payload.time_spent_seconds / 60.0, 1)) if payload.time_spent_seconds else float(total * 2)
    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=quiz.subject_id,
            activity_type="quiz",
            duration_minutes=study_mins,
            notes=f"Completed quiz '{quiz.title}' — Score: {score_percent}% ({correct_count}/{total})",
        )
    )
    db.commit()
    db.refresh(result)

    return {
        "result": {
            "id": result.id,
            "quiz_id": quiz.id,
            "title": quiz.title,
            "score_percent": score_percent,
            "correct_answers": correct_count,
            "wrong_answers": wrong_count,
            "total_questions": total,
            "time_spent_seconds": result.time_spent_seconds,
            "details": detailed_answers,
        }
    }
