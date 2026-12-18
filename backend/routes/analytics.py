"""Dashboard metrics, My Progress analytics, Weak Topics, and Power BI CSV export routes."""

from datetime import date, datetime, timedelta, timezone
from typing import Dict, List
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from .. import models
from ..database import EXPORTS_DIR, get_db
from ..services.adaptive_service import get_weak_topics_summary
from ..services.export_service import POWER_BI_README, generate_all_csv_exports
from .deps import get_current_user, get_gemini_for_user

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _compute_streak(sessions: List[models.StudySession], quiz_results: List[models.QuizResult]) -> int:
    active_days = set()
    for s in sessions:
        active_days.add(s.started_at.date())
    for q in quiz_results:
        active_days.add(q.completed_at.date())
    if not active_days:
        return 0

    today = date.today()
    cursor = today if today in active_days else (today - timedelta(days=1))
    if cursor not in active_days:
        return 0

    streak = 0
    while cursor in active_days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _weekly_series(sessions: List[models.StudySession], quiz_results: List[models.QuizResult]) -> List[Dict]:
    today = date.today()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    out = []
    for d in days:
        mins = sum(s.duration_minutes for s in sessions if s.started_at.date() == d)
        day_quizzes = [q.score_percent for q in quiz_results if q.completed_at.date() == d]
        avg_q = round(sum(day_quizzes) / len(day_quizzes), 1) if day_quizzes else 0.0
        out.append(
            {
                "date": d.isoformat(),
                "day": d.strftime("%a"),
                "study_hours": round(mins / 60.0, 2),
                "study_minutes": round(mins, 1),
                "quiz_score": avg_q,
                "quizzes_count": len(day_quizzes),
            }
        )
    return out


@router.get("/dashboard")
def get_dashboard(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs_count = db.query(models.Document).filter(models.Document.user_id == user.id).count()
    subjects = db.query(models.Subject).filter(models.Subject.user_id == user.id).all()
    subj_map = {s.id: s for s in subjects}

    weak_topics = get_weak_topics_summary(db, user.id)
    topics_studied = sum(1 for t in weak_topics if t["total_attempts"] > 0)

    quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id == user.id)
        .order_by(models.QuizResult.completed_at.desc())
        .all()
    )
    quizzes_attempted = len(quiz_results)
    avg_score = round(sum(r.score_percent for r in quiz_results) / quizzes_attempted, 1) if quizzes_attempted else 0.0

    sessions = (
        db.query(models.StudySession)
        .filter(models.StudySession.user_id == user.id)
        .order_by(models.StudySession.started_at.desc())
        .all()
    )
    total_hours = round(sum(s.duration_minutes for s in sessions) / 60.0, 2)
    streak = _compute_streak(sessions, quiz_results)

    # Weakest topics (attempted with lowest accuracy)
    attempted_weak = [t for t in weak_topics if t["total_attempts"] > 0]
    weakest = attempted_weak[:4]

    # Subject / Category performance chart
    module_groups: Dict[str, List[float]] = {}
    for t in attempted_weak:
        label = t.get("subject_name") or t["module_name"] or "General"
        module_groups.setdefault(label[:24], []).append(t["accuracy"])
    subject_perf = [
        {"module": mod, "mastery": round(sum(vals) / len(vals), 1)}
        for mod, vals in module_groups.items()
    ]
    if not subject_perf:
        for s in subjects:
            subject_perf.append({"module": s.name[:24], "mastery": 0.0})

    # Recent activities
    recent_activities = [
        {
            "id": s.id,
            "type": s.activity_type,
            "duration_minutes": s.duration_minutes,
            "description": s.notes or f"Completed {s.activity_type} session",
            "timestamp": s.started_at.isoformat(),
        }
        for s in sessions[:8]
    ]

    # Personalized recommendations
    recommendations: List[Dict] = []
    for wt in weakest[:2]:
        if wt["accuracy"] < 75.0:
            recommendations.append(
                {
                    "title": f"Revise {wt['name']}",
                    "reason": f"Current accuracy is {wt['accuracy']}% ({wt['correct_attempts']}/{wt['total_attempts']}).",
                    "action": "Practice My Weak Topics",
                    "target_tab": "weak-topics",
                }
            )
    if docs_count == 0:
        recommendations.append(
            {
                "title": "Upload Your First Study Notes",
                "reason": "Add PDF or TXT lecture notes to unlock AI summaries and grounded Q&A.",
                "action": "Go to My Notes",
                "target_tab": "notes",
            }
        )
    if quizzes_attempted == 0:
        recommendations.append(
            {
                "title": "Take a Diagnostic AI Quiz",
                "reason": "Complete a quick 5-question quiz so Study Buddy can detect your weak topics.",
                "action": "Start Quiz Practice",
                "target_tab": "quiz",
            }
        )
    if not recommendations:
        recommendations.append(
            {
                "title": "Keep Your Streak Alive with Teach Me Mode",
                "reason": "Explaining concepts in your own words boosts long-term retention.",
                "action": "Open Ask Study Buddy",
                "target_tab": "chat",
            }
        )

    return {
        "kpis": {
            "total_documents": docs_count,
            "topics_studied": topics_studied,
            "quizzes_attempted": quizzes_attempted,
            "average_quiz_score": avg_score,
            "total_study_hours": total_hours,
            "learning_streak": streak,
        },
        "weakest_topics": weakest,
        "recent_activities": recent_activities,
        "weekly_progress": _weekly_series(sessions, quiz_results),
        "subject_performance": subject_perf,
        "recommendations": recommendations,
    }


@router.get("/weak-topics")
def get_weak_topics(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topics = get_weak_topics_summary(db, user.id)
    revisions = (
        db.query(models.RevisionHistory)
        .filter(models.RevisionHistory.user_id == user.id)
        .order_by(models.RevisionHistory.revised_at.desc())
        .limit(20)
        .all()
    )
    topic_names = {t["id"]: t["name"] for t in topics}
    return {
        "topics": topics,
        "recent_revisions": [
            {
                "id": r.id,
                "topic_name": topic_names.get(r.topic_id, "General"),
                "item_type": r.item_type,
                "rating": r.rating,
                "is_correct": r.is_correct,
                "interval_days": r.interval_days,
                "revised_at": r.revised_at.isoformat(),
                "next_revision_at": r.next_revision_at.isoformat() if r.next_revision_at else None,
            }
            for r in revisions
        ],
    }


@router.get("/progress")
def get_progress(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topics = get_weak_topics_summary(db, user.id)
    attempted = [t for t in topics if t["total_attempts"] > 0]
    overall_mastery = round(sum(t["accuracy"] for t in attempted) / len(attempted), 1) if attempted else 0.0

    quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id == user.id)
        .order_by(models.QuizResult.completed_at.asc())
        .all()
    )
    quiz_map = {q.id: q for q in db.query(models.Quiz).filter(models.Quiz.user_id == user.id).all()}
    sessions = db.query(models.StudySession).filter(models.StudySession.user_id == user.id).all()

    total_correct = sum(r.correct_answers for r in quiz_results)
    total_wrong = sum(r.wrong_answers for r in quiz_results)

    # Progress over time
    progress_over_time = [
        {
            "attempt": f"#{idx + 1}",
            "date": r.completed_at.strftime("%Y-%m-%d"),
            "title": quiz_map[r.quiz_id].title if r.quiz_id in quiz_map else f"Quiz {r.quiz_id}",
            "score": r.score_percent,
        }
        for idx, r in enumerate(quiz_results)
    ]

    # Subject-wise mastery
    mod_map: Dict[str, List[float]] = {}
    for t in attempted:
        label = t.get("subject_name") or t["module_name"] or "General"
        mod_map.setdefault(label, []).append(t["accuracy"])
    subject_mastery = [
        {"module": k, "mastery": round(sum(v) / len(v), 1), "topics_count": len(v)}
        for k, v in mod_map.items()
    ]

    # Weekly AI Insight
    weak_names = [t["name"] for t in attempted if t["accuracy"] < 65.0][:3]
    strong_names = [t["name"] for t in sorted(attempted, key=lambda x: x["accuracy"], reverse=True) if t["accuracy"] >= 75.0][:2]
    stats_summary = (
        f"Overall mastery: {overall_mastery}%, Quizzes completed: {len(quiz_results)}, "
        f"Strong topics: {strong_names}, Weak topics: {weak_names}"
    )
    gemini = get_gemini_for_user(user)
    ai_insight_res = gemini.generate_weekly_insight(stats_summary)
    insight_text = ai_insight_res.get("insight")
    if not insight_text:
        if strong_names and weak_names:
            insight_text = f"You have shown strong progress in {', '.join(strong_names)}, while {', '.join(weak_names)} need more revision and targeted practice."
        elif weak_names:
            insight_text = f"Focus your next study sessions on {', '.join(weak_names)} using Practice My Weak Topics and Flashcards."
        elif attempted:
            insight_text = f"Great momentum! Your overall mastery is {overall_mastery}%. Keep testing yourself on upcoming modules."
        else:
            insight_text = "Complete your first quiz or study session to unlock personalized weekly AI insights."

    return {
        "overall_mastery": overall_mastery,
        "total_correct": total_correct,
        "total_incorrect": total_wrong,
        "total_study_hours": round(sum(s.duration_minutes for s in sessions) / 60.0, 2),
        "learning_streak": _compute_streak(sessions, quiz_results),
        "subject_mastery": subject_mastery,
        "topic_accuracy": topics,
        "progress_over_time": progress_over_time,
        "weekly_progress": _weekly_series(sessions, quiz_results),
        "weekly_insight": insight_text,
        "quiz_history": [
            {
                "id": r.id,
                "quiz_id": r.quiz_id,
                "title": quiz_map[r.quiz_id].title if r.quiz_id in quiz_map else f"Quiz #{r.quiz_id}",
                "score_percent": r.score_percent,
                "correct_answers": r.correct_answers,
                "wrong_answers": r.wrong_answers,
                "total_questions": r.total_questions,
                "completed_at": r.completed_at.isoformat(),
            }
            for r in reversed(quiz_results)
        ],
    }


@router.get("/exports")
def prepare_exports(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    files = generate_all_csv_exports(db, user.id)
    return {
        "exports_dir": str(EXPORTS_DIR),
        "files": [
            {"filename": name, "rows": max(0, len(content.strip().splitlines()) - 1)}
            for name, content in files.items()
        ]
        + [{"filename": "README_POWER_BI.md", "rows": None}],
    }


@router.get("/exports/{filename}")
def download_export(
    filename: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    files = generate_all_csv_exports(db, user.id)
    if filename == "README_POWER_BI.md":
        return Response(
            content=POWER_BI_README,
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="README_POWER_BI.md"'},
        )
    if filename not in files:
        raise HTTPException(status_code=404, detail="Export file not found.")
    return Response(
        content=files[filename],
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
