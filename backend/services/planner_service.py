"""Study planner generator and automatic missed-session rescheduler."""

from datetime import date, datetime, timedelta
from typing import Dict, List
import uuid


def generate_study_tasks(
    exam_date_str: str,
    subjects_or_modules: List[str],
    topics: List[Dict],
    daily_hours: float,
    preferences: Dict,
    weak_topic_names: set[str] | None = None,
) -> List[Dict]:
    """Build a day-by-day study schedule dividing topics into manageable sessions."""
    today = date.today()
    try:
        exam_date = datetime.strptime(exam_date_str[:10], "%Y-%m-%d").date()
    except ValueError:
        exam_date = today + timedelta(days=14)

    total_days = max(1, (exam_date - today).days)
    session_minutes = int(preferences.get("session_minutes", 45))
    session_minutes = max(20, min(120, session_minutes))
    preferred_slot = preferences.get("preferred_time", "Evening (6:00 PM)")
    reminder_enabled = bool(preferences.get("reminders", True))
    weak_set = {w.lower() for w in (weak_topic_names or set())}

    # Prepare topic queue sorted by priority (High / weak first)
    priority_rank = {"High": 0, "Medium": 1, "Low": 2}
    normalized_topics: List[Dict] = []
    for item in topics:
        if isinstance(item, str):
            name = item.strip()
            if not name:
                continue
            prio = "High" if name.lower() in weak_set else "Medium"
            normalized_topics.append(
                {
                    "topic": name,
                    "module": subjects_or_modules[0] if subjects_or_modules else "General",
                    "priority": prio,
                }
            )
        elif isinstance(item, dict):
            name = (item.get("topic") or item.get("name") or "").strip()
            if not name:
                continue
            prio = item.get("priority") or ("High" if name.lower() in weak_set else "Medium")
            normalized_topics.append(
                {
                    "topic": name,
                    "module": item.get("module") or (subjects_or_modules[0] if subjects_or_modules else "General"),
                    "priority": prio if prio in priority_rank else "Medium",
                }
            )

    if not normalized_topics:
        for mod in (subjects_or_modules or ["Artificial Intelligence Revision"]):
            normalized_topics.append({"topic": f"{mod} Review", "module": mod, "priority": "Medium"})

    normalized_topics.sort(key=lambda x: priority_rank.get(x["priority"], 1))

    # Expand high-priority topics into 2 sessions (Learn + Practice/Quiz)
    expanded_sessions: List[Dict] = []
    for t in normalized_topics:
        expanded_sessions.append(
            {
                "topic": t["topic"],
                "module": t["module"],
                "priority": t["priority"],
                "session_focus": "Concept Study & Notes",
            }
        )
        if t["priority"] == "High":
            expanded_sessions.append(
                {
                    "topic": t["topic"],
                    "module": t["module"],
                    "priority": "High",
                    "session_focus": "Weak Topic Practice Quiz & Recall",
                }
            )

    daily_minutes = max(30, int(daily_hours * 60))
    sessions_per_day = max(1, daily_minutes // session_minutes)

    tasks: List[Dict] = []
    day_offset = 0
    day_count_on_current = 0

    for sess in expanded_sessions:
        if day_count_on_current >= sessions_per_day:
            day_offset += 1
            day_count_on_current = 0
        # Reserve last day before exam for final revision if schedule spans multiple days
        if total_days > 2 and day_offset >= total_days - 1:
            day_offset = total_days - 2

        scheduled_date = (today + timedelta(days=day_offset)).isoformat()
        tasks.append(
            {
                "id": uuid.uuid4().hex[:10],
                "date": scheduled_date,
                "time_slot": preferred_slot,
                "module": sess["module"],
                "topic": sess["topic"],
                "session_focus": sess["session_focus"],
                "duration_minutes": session_minutes,
                "priority": sess["priority"],
                "status": "pending",  # pending, completed, missed
                "reminder_enabled": reminder_enabled,
                "rescheduled_from": None,
                "completed_at": None,
            }
        )
        day_count_on_current += 1

    # Add Final Mock Exam & Revision day right before exam_date if space
    final_rev_date = (today + timedelta(days=max(0, total_days - 1))).isoformat()
    tasks.append(
        {
            "id": uuid.uuid4().hex[:10],
            "date": final_rev_date,
            "time_slot": preferred_slot,
            "module": "All Selected Modules",
            "topic": "Timed Practice Exam & Weak Topics Final Revision",
            "session_focus": "Timed Mock Exam",
            "duration_minutes": min(90, daily_minutes),
            "priority": "High",
            "status": "pending",
            "reminder_enabled": reminder_enabled,
            "rescheduled_from": None,
            "completed_at": None,
        }
    )

    return tasks


def reschedule_missed_tasks(tasks: List[Dict], daily_hours: float) -> tuple[List[Dict], int]:
    """Automatically detect past-due pending/missed sessions and reschedule them starting today."""
    today = date.today()
    today_str = today.isoformat()
    daily_minutes = max(30, int(daily_hours * 60))

    # Count already scheduled minutes per upcoming day
    day_load: Dict[str, int] = {}
    overdue: List[Dict] = []

    for task in tasks:
        if task.get("status") == "completed":
            continue
        t_date = task.get("date", today_str)
        if t_date < today_str or task.get("status") == "missed":
            overdue.append(task)
        else:
            day_load[t_date] = day_load.get(t_date, 0) + int(task.get("duration_minutes", 45))

    if not overdue:
        return tasks, 0

    rescheduled_count = 0
    cursor_offset = 0
    for task in overdue:
        dur = int(task.get("duration_minutes", 45))
        while True:
            cand_date = (today + timedelta(days=cursor_offset)).isoformat()
            if day_load.get(cand_date, 0) + dur <= daily_minutes or cursor_offset > 30:
                if not task.get("rescheduled_from"):
                    task["rescheduled_from"] = task.get("date")
                task["date"] = cand_date
                task["status"] = "pending"
                day_load[cand_date] = day_load.get(cand_date, 0) + dur
                rescheduled_count += 1
                break
            cursor_offset += 1

    tasks.sort(key=lambda x: (x.get("date", ""), 0 if x.get("priority") == "High" else 1))
    return tasks, rescheduled_count
