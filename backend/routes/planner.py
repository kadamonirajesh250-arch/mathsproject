"""Study Planner routes: generate day-by-day timetables, track & auto-reschedule sessions."""

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..services.adaptive_service import get_weak_topics_summary
from ..services.planner_service import generate_study_tasks, reschedule_missed_tasks
from .deps import get_current_user

router = APIRouter(prefix="/api/planner", tags=["planner"])


class GeneratePlanRequest(BaseModel):
    title: str = "AI Exam Study Plan"
    exam_date: str
    subjects_or_modules: List[str] = []
    topics: List[Any] = []
    daily_hours: float = 2.0
    preferences: Dict[str, Any] = {}


class TaskStatusRequest(BaseModel):
    status: str  # pending, completed, missed


def _serialize_plan(plan: models.StudyPlan) -> dict:
    tasks = json.loads(plan.tasks_json or "[]")
    today_str = date.today().isoformat()
    completed = sum(1 for t in tasks if t.get("status") == "completed")
    pending = sum(1 for t in tasks if t.get("status") == "pending")
    overdue = sum(
        1
        for t in tasks
        if t.get("status") != "completed" and (t.get("date", today_str) < today_str or t.get("status") == "missed")
    )
    return {
        "id": plan.id,
        "title": plan.title,
        "exam_date": plan.exam_date,
        "daily_hours": plan.daily_hours,
        "subjects": json.loads(plan.subjects_json or "[]"),
        "preferences": json.loads(plan.preferences_json or "{}"),
        "tasks": tasks,
        "stats": {
            "total": len(tasks),
            "completed": completed,
            "pending": pending,
            "overdue": overdue,
        },
        "created_at": plan.created_at.isoformat(),
    }


@router.get("/plans")
def list_plans(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plans = (
        db.query(models.StudyPlan)
        .filter(models.StudyPlan.user_id == user.id)
        .order_by(models.StudyPlan.created_at.desc())
        .all()
    )
    return {"plans": [_serialize_plan(p) for p in plans]}


@router.post("/generate")
def create_study_plan(
    payload: GeneratePlanRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    weak_summary = get_weak_topics_summary(db, user.id)
    weak_names = {
        t["name"]
        for t in weak_summary
        if t["total_attempts"] > 0 and t["accuracy"] < 70.0
    }

    tasks = generate_study_tasks(
        exam_date_str=payload.exam_date,
        subjects_or_modules=payload.subjects_or_modules,
        topics=payload.topics,
        daily_hours=max(0.5, min(14.0, payload.daily_hours)),
        preferences=payload.preferences,
        weak_topic_names=weak_names,
    )

    subj = db.query(models.Subject).filter(models.Subject.user_id == user.id).first()
    plan = models.StudyPlan(
        user_id=user.id,
        subject_id=subj.id if subj else None,
        title=payload.title.strip() or "AI Study Plan",
        exam_date=payload.exam_date,
        daily_hours=payload.daily_hours,
        subjects_json=json.dumps(payload.subjects_or_modules),
        preferences_json=json.dumps(payload.preferences),
        tasks_json=json.dumps(tasks),
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return {"plan": _serialize_plan(plan)}


@router.patch("/plans/{plan_id}/tasks/{task_id}")
def update_task_status(
    plan_id: int,
    task_id: str,
    payload: TaskStatusRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = (
        db.query(models.StudyPlan)
        .filter(models.StudyPlan.id == plan_id, models.StudyPlan.user_id == user.id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found.")

    tasks = json.loads(plan.tasks_json or "[]")
    target = None
    for t in tasks:
        if t.get("id") == task_id:
            target = t
            break
    if not target:
        raise HTTPException(status_code=404, detail="Task not found.")

    new_status = payload.status if payload.status in {"pending", "completed", "missed"} else "pending"
    prev_status = target.get("status")
    target["status"] = new_status
    if new_status == "completed":
        target["completed_at"] = datetime.now(timezone.utc).isoformat()
        if prev_status != "completed":
            db.add(
                models.StudySession(
                    user_id=user.id,
                    subject_id=plan.subject_id,
                    activity_type="study_plan",
                    duration_minutes=float(target.get("duration_minutes", 45)),
                    notes=f"Completed planned session: {target.get('topic')}",
                )
            )
    else:
        target["completed_at"] = None

    plan.tasks_json = json.dumps(tasks)
    db.commit()
    db.refresh(plan)
    return {"plan": _serialize_plan(plan)}


@router.post("/plans/{plan_id}/reschedule")
def reschedule_plan(
    plan_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = (
        db.query(models.StudyPlan)
        .filter(models.StudyPlan.id == plan_id, models.StudyPlan.user_id == user.id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found.")

    tasks = json.loads(plan.tasks_json or "[]")
    updated_tasks, count = reschedule_missed_tasks(tasks, plan.daily_hours)
    plan.tasks_json = json.dumps(updated_tasks)
    db.commit()
    db.refresh(plan)
    return {"plan": _serialize_plan(plan), "rescheduled_count": count}


@router.delete("/plans/{plan_id}")
def delete_plan(
    plan_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = (
        db.query(models.StudyPlan)
        .filter(models.StudyPlan.id == plan_id, models.StudyPlan.user_id == user.id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found.")
    db.delete(plan)
    db.commit()
    return {"status": "deleted"}
