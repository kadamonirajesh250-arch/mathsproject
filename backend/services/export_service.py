"""Power BI compatible CSV export generator and setup documentation."""

import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List
from sqlalchemy.orm import Session

from .. import models
from ..database import EXPORTS_DIR


POWER_BI_README = """# Study Buddy – Microsoft Power BI Analytics Guide

This folder contains normalized, Power BI Desktop–ready CSV datasets exported directly from Study Buddy's SQLite database.

## Included CSV Datasets

1. **`student_performance.csv`** – Overall student summary metrics (Student ID, Student name, total quizzes, average score, total study hours, mastery percentage, weak topic count).
2. **`quiz_history.csv`** – Granular log of every quiz attempt (Student ID, Student name, Subject, Module, Topic, Quiz date, Total questions, Correct answers, Incorrect answers, Score percentage, Time spent).
3. **`topic_mastery.csv`** – Topic-level adaptive learning metrics (Student ID, Student name, Subject, Module, Topic, Attempts, Correct, Incorrect, Mastery percentage, Revision status, Last revised date).
4. **`study_time.csv`** – Daily aggregated study duration by subject (Student ID, Student name, Study date, Subject, Total minutes, Study hours).
5. **`study_sessions.csv`** – Individual study session records across reading, summaries, quizzes, flashcards, AI chat, and Teach Me mode.

## How to Connect to Microsoft Power BI Desktop

1. Open **Microsoft Power BI Desktop**.
2. Click **Get Data** → **Text/CSV** (or **Folder** to load all 5 CSVs together).
3. Select the CSV files from `study-buddy/exports/` (or download them from **My Progress → Power BI Export**).
4. Click **Load** (or **Transform Data** to confirm date columns are typed as `Date/Time` and percentages as `Decimal Number`).
5. Go to **Model view** and verify relationships on `Student ID` and `Topic` / `Subject`:
   - `student_performance[Student ID]` → `quiz_history[Student ID]` (1-to-Many)
   - `student_performance[Student ID]` → `topic_mastery[Student ID]` (1-to-Many)
   - `student_performance[Student ID]` → `study_sessions[Student ID]` (1-to-Many)

## Recommended Visuals for Your Student Performance Dashboard

- **KPI Cards**: Average `Score percentage`, Overall `Mastery percentage`, Sum of `Study duration (hrs)`.
- **Clustered Bar Chart**: `Topic` vs `Mastery percentage` (from `topic_mastery.csv`), conditionally colored Red (<50%), Amber (50-74%), Green (>=75%).
- **Line Chart**: `Quiz date` vs `Score percentage` (from `quiz_history.csv`) to track exam readiness over time.
- **Matrix / Heatmap**: `Module` × `Topic` showing `Mastery percentage` and `Incorrect answers`.
- **Stacked Column Chart**: `Study date` vs `Study hours` stacked by `Subject` (from `study_time.csv`).
"""


def _write_csv_string(headers: List[str], rows: List[List]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue()


def generate_all_csv_exports(db: Session, user_id: int) -> Dict[str, str]:
    """Build all 5 Power BI CSV payloads and also save them to exports/."""
    user = db.query(models.User).filter(models.User.id == user_id).first()
    student_id = user.id if user else user_id
    student_name = user.name if user else "Student"

    subjects = {s.id: s.name for s in db.query(models.Subject).filter(models.Subject.user_id == student_id).all()}
    topics = {t.id: t for t in db.query(models.Topic).filter(models.Topic.subject_id.in_(list(subjects.keys()) or [0])).all()}
    quizzes = {q.id: q for q in db.query(models.Quiz).filter(models.Quiz.user_id == student_id).all()}
    quiz_results = (
        db.query(models.QuizResult)
        .filter(models.QuizResult.user_id == student_id)
        .order_by(models.QuizResult.completed_at.asc())
        .all()
    )
    study_sessions = (
        db.query(models.StudySession)
        .filter(models.StudySession.user_id == student_id)
        .order_by(models.StudySession.started_at.asc())
        .all()
    )

    total_study_minutes = sum(s.duration_minutes for s in study_sessions)
    avg_score = round(sum(r.score_percent for r in quiz_results) / len(quiz_results), 2) if quiz_results else 0.0
    attempted_topics = [t for t in topics.values() if t.total_attempts > 0]
    overall_mastery = (
        round(sum(t.accuracy for t in attempted_topics) / len(attempted_topics), 2)
        if attempted_topics
        else 0.0
    )
    weak_count = sum(1 for t in attempted_topics if t.accuracy < 60.0)

    # 1. student_performance.csv
    student_perf_csv = _write_csv_string(
        [
            "Student ID",
            "Student name",
            "Total quizzes",
            "Average score percentage",
            "Total study minutes",
            "Total study hours",
            "Mastery percentage",
            "Weak topics count",
            "Exported at",
        ],
        [
            [
                student_id,
                student_name,
                len(quiz_results),
                avg_score,
                round(total_study_minutes, 1),
                round(total_study_minutes / 60.0, 2),
                overall_mastery,
                weak_count,
                datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            ]
        ],
    )

    # 2. quiz_history.csv
    quiz_rows = []
    for r in quiz_results:
        q = quizzes.get(r.quiz_id)
        subj_name = subjects.get(r.subject_id, "General")
        mod_name = (q.module_name if q and q.module_name else "General")
        topic_name = (q.topic_name if q and q.topic_name else "Mixed Topics")
        quiz_rows.append(
            [
                r.id,
                student_id,
                student_name,
                subj_name,
                mod_name,
                topic_name,
                q.title if q else f"Quiz #{r.quiz_id}",
                q.difficulty if q else "Medium",
                r.completed_at.strftime("%Y-%m-%d %H:%M:%S"),
                r.total_questions,
                r.correct_answers,
                r.wrong_answers,
                round(r.score_percent, 2),
                round(r.time_spent_seconds / 60.0, 2),
            ]
        )
    quiz_history_csv = _write_csv_string(
        [
            "Attempt ID",
            "Student ID",
            "Student name",
            "Subject",
            "Module",
            "Topic",
            "Quiz title",
            "Difficulty",
            "Quiz date",
            "Total questions",
            "Correct answers",
            "Incorrect answers",
            "Score percentage",
            "Study duration minutes",
        ],
        quiz_rows,
    )

    # 3. topic_mastery.csv
    topic_rows = []
    for t in topics.values():
        topic_rows.append(
            [
                t.id,
                student_id,
                student_name,
                subjects.get(t.subject_id, "General"),
                t.module_name,
                t.name,
                t.total_attempts,
                t.correct_attempts,
                t.incorrect_attempts,
                round(t.accuracy, 2),
                t.revision_status,
                t.last_revised_at.strftime("%Y-%m-%d %H:%M:%S") if t.last_revised_at else "",
            ]
        )
    topic_mastery_csv = _write_csv_string(
        [
            "Topic ID",
            "Student ID",
            "Student name",
            "Subject",
            "Module",
            "Topic",
            "Total questions",
            "Correct answers",
            "Incorrect answers",
            "Mastery percentage",
            "Revision status",
            "Last revised date",
        ],
        topic_rows,
    )

    # 4. study_time.csv (aggregated by date + subject)
    agg: Dict[tuple, float] = {}
    for s in study_sessions:
        day_str = s.started_at.strftime("%Y-%m-%d")
        subj = subjects.get(s.subject_id, "General")
        agg[(day_str, subj)] = agg.get((day_str, subj), 0.0) + float(s.duration_minutes)

    study_time_rows = [
        [
            student_id,
            student_name,
            day_str,
            subj,
            round(mins, 1),
            round(mins / 60.0, 2),
        ]
        for (day_str, subj), mins in sorted(agg.items())
    ]
    study_time_csv = _write_csv_string(
        [
            "Student ID",
            "Student name",
            "Study date",
            "Subject",
            "Study duration minutes",
            "Study duration hours",
        ],
        study_time_rows,
    )

    # 5. study_sessions.csv
    session_rows = []
    for s in study_sessions:
        t = topics.get(s.topic_id)
        session_rows.append(
            [
                s.id,
                student_id,
                student_name,
                subjects.get(s.subject_id, "General"),
                t.module_name if t else "General",
                t.name if t else "General",
                s.activity_type,
                round(s.duration_minutes, 1),
                s.started_at.strftime("%Y-%m-%d %H:%M:%S"),
                s.notes or "",
            ]
        )
    study_sessions_csv = _write_csv_string(
        [
            "Session ID",
            "Student ID",
            "Student name",
            "Subject",
            "Module",
            "Topic",
            "Activity type",
            "Study duration",
            "Session date",
            "Notes",
        ],
        session_rows,
    )

    files = {
        "student_performance.csv": student_perf_csv,
        "quiz_history.csv": quiz_history_csv,
        "topic_mastery.csv": topic_mastery_csv,
        "study_time.csv": study_time_csv,
        "study_sessions.csv": study_sessions_csv,
    }

    # Persist to exports/ directory for direct Power BI Desktop folder import
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, content in files.items():
        (EXPORTS_DIR / filename).write_text(content, encoding="utf-8")
    (EXPORTS_DIR / "README_POWER_BI.md").write_text(POWER_BI_README, encoding="utf-8")

    return files
