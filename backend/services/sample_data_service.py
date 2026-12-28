"""Optional multi-subject sample study notes and demo analytics loader (explicitly triggered only)."""

import json
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import GeminiService
from .adaptive_service import compute_revision_status, get_or_create_topic
from .auth_service import ensure_default_subject
from .pdf_service import extract_chapters_and_topics, sync_document_topics

VERSATILE_SAMPLE_NOTES = [
    {
        "subject": "Computer Science",
        "color": "#0284c7",
        "module_name": "Algorithms & Search",
        "title": "Graph Search & A* Algorithms",
        "content": (
            "# Graph Search & A* Algorithms\n\n"
            "1. Breadth-First Search (BFS): Uses a FIFO queue to explore nodes level by level. "
            "BFS is complete and optimal when all step costs are equal.\n\n"
            "2. Depth-First Search (DFS): Uses a LIFO stack to expand the deepest unvisited node first. "
            "DFS requires linear space O(bm) where m is maximum depth.\n\n"
            "3. Uniform Cost Search (UCS): Expands the node with the lowest cumulative path cost g(n) using a priority queue.\n\n"
            "4. A* Search: Evaluates nodes using f(n) = g(n) + h(n), combining exact path cost g(n) and heuristic h(n). "
            "An admissible heuristic never overestimates the true cost to reach the goal."
        ),
    },
    {
        "subject": "Biology",
        "color": "#16a34a",
        "module_name": "Cell Biology",
        "title": "Photosynthesis & Cellular Respiration",
        "content": (
            "# Photosynthesis & Cellular Respiration\n\n"
            "1. Photosynthesis: Converts light energy, carbon dioxide, and water into glucose and oxygen inside chloroplasts. "
            "Chlorophyll absorbs red and blue wavelengths of light.\n\n"
            "2. Light-Dependent Reactions: Occur in the thylakoid membranes and produce ATP, NADPH, and oxygen.\n\n"
            "3. Calvin Cycle: Occurs in the stroma and fixes carbon dioxide into glucose using ATP and NADPH.\n\n"
            "4. Cellular Respiration: Breaks down glucose in mitochondria via glycolysis, the Krebs cycle, and the electron transport chain to produce ATP."
        ),
    },
    {
        "subject": "Physics",
        "color": "#0d9488",
        "module_name": "Thermodynamics",
        "title": "Laws of Thermodynamics & Heat Engines",
        "content": (
            "# Laws of Thermodynamics & Heat Engines\n\n"
            "1. First Law of Thermodynamics: Energy cannot be created or destroyed, only transformed; internal energy change equals heat added minus work done (Delta U = Q - W).\n\n"
            "2. Second Law of Thermodynamics: Heat flows spontaneously from hotter to colder bodies, and total entropy of an isolated system never decreases.\n\n"
            "3. Carnot Efficiency: The maximum theoretical efficiency of a heat engine operating between hot reservoir T_H and cold reservoir T_C is 1 - (T_C / T_H).\n\n"
            "4. Entropy: A measure of microscopic disorder or unavailable thermal energy in a thermodynamic system."
        ),
    },
]


def _get_or_create_subject(db: Session, user_id: int, name: str, color: str) -> models.Subject:
    subj = (
        db.query(models.Subject)
        .filter(models.Subject.user_id == user_id, models.Subject.name.ilike(name))
        .first()
    )
    if not subj:
        subj = models.Subject(
            user_id=user_id,
            name=name,
            color=color,
            description=f"Study workspace for {name}",
        )
        db.add(subj)
        db.flush()
    return subj


def load_sample_notes_for_user(db: Session, user_id: int) -> int:
    """Optionally load versatile multi-subject sample notes into a student's library."""
    ensure_default_subject(db, user_id)
    existing_titles = {
        d.title for d in db.query(models.Document).filter(models.Document.user_id == user_id).all()
    }

    added = 0
    for spec in VERSATILE_SAMPLE_NOTES:
        if spec["title"] in existing_titles:
            continue
        subj = _get_or_create_subject(db, user_id, spec["subject"], spec["color"])
        extracted = extract_chapters_and_topics(spec["content"], doc_title=spec["title"])
        doc = models.Document(
            user_id=user_id,
            subject_id=subj.id,
            module_name=spec["module_name"],
            title=spec["title"],
            filename=None,
            file_type="paste",
            file_path=None,
            extracted_text=spec["content"],
            extracted_chapters_json=json.dumps(extracted["chapters"]),
            extracted_topics_json=json.dumps(extracted["topics"]),
            word_count=len(spec["content"].split()),
            page_count=1,
        )
        db.add(doc)
        sync_document_topics(db, subj.id, spec["module_name"], extracted["topics"])
        added += 1

    if added > 0:
        db.commit()
    return added


def seed_demo_analytics(db: Session, user_id: int) -> dict:
    """Seed versatile multi-subject sample notes, quiz attempts, flashcards, and study sessions."""
    load_sample_notes_for_user(db, user_id)
    now = datetime.now(timezone.utc)

    cs = _get_or_create_subject(db, user_id, "Computer Science", "#0284c7")
    bio = _get_or_create_subject(db, user_id, "Biology", "#16a34a")
    phys = _get_or_create_subject(db, user_id, "Physics", "#0d9488")

    topic_stats = [
        (cs.id, "A* Search", "Algorithms & Search", 5, 4, 1),
        (cs.id, "Breadth-First Search (BFS)", "Algorithms & Search", 5, 4, 1),
        (bio.id, "Calvin Cycle", "Cell Biology", 5, 2, 3),
        (phys.id, "Carnot Efficiency", "Thermodynamics", 5, 1, 4),
        (phys.id, "Entropy", "Thermodynamics", 4, 2, 2),
    ]

    for subj_id, name, mod, total, correct, incorrect in topic_stats:
        topic = get_or_create_topic(db, subj_id, name, mod)
        topic.total_attempts = total
        topic.correct_attempts = correct
        topic.incorrect_attempts = incorrect
        topic.accuracy = round((correct / total) * 100.0, 1)
        topic.revision_status = compute_revision_status(total, topic.accuracy)
        topic.last_revised_at = now - timedelta(days=1)
        topic.next_revision_at = now + timedelta(days=1 if topic.accuracy < 60 else 4)

    existing_sessions = db.query(models.StudySession).filter(models.StudySession.user_id == user_id).count()
    if existing_sessions < 3:
        activities = [
            (cs.id, "reading", 45, 5, "Reviewed Graph Search & A* notes"),
            (bio.id, "summary", 30, 4, "Summarized Photosynthesis & Cellular Respiration"),
            (cs.id, "quiz", 25, 3, "Completed Algorithms practice quiz"),
            (phys.id, "flashcards", 20, 2, "Reviewed Thermodynamics flashcards"),
            (phys.id, "assistant", 30, 1, "Asked Study Buddy about Carnot Efficiency"),
        ]
        for subj_id, act, mins, days_ago, note in activities:
            db.add(
                models.StudySession(
                    user_id=user_id,
                    subject_id=subj_id,
                    activity_type=act,
                    duration_minutes=mins,
                    notes=note,
                    started_at=now - timedelta(days=days_ago),
                    created_at=now - timedelta(days=days_ago),
                )
            )

    existing_results = db.query(models.QuizResult).filter(models.QuizResult.user_id == user_id).count()
    if existing_results == 0:
        samples = [
            (cs.id, "Graph Search & A* Quiz", "Algorithms & Search", "A* Search", 80.0, 4, 1, 5, 3),
            (phys.id, "Thermodynamics Check", "Thermodynamics", "Carnot Efficiency", 20.0, 1, 4, 5, 2),
            (bio.id, "Cell Biology Quiz", "Cell Biology", "Calvin Cycle", 40.0, 2, 3, 5, 1),
        ]
        for subj_id, title, mod, topic_n, score, corr, wrong, tot, days_ago in samples:
            quiz = models.Quiz(
                user_id=user_id,
                subject_id=subj_id,
                module_name=mod,
                topic_name=topic_n,
                title=title,
                difficulty="Medium",
                question_count=tot,
                question_types_json='["mcq"]',
            )
            db.add(quiz)
            db.flush()
            q = models.Question(
                quiz_id=quiz.id,
                topic_id=get_or_create_topic(db, subj_id, topic_n, mod).id,
                topic_name=topic_n,
                question_type="mcq",
                difficulty="Medium",
                question_text=f"Practice question on {topic_n}",
                options_json='["Option A", "Option B", "Option C", "Option D"]',
                correct_answer="Option A",
                explanation=f"Core concept review for {topic_n}.",
                attempts=1,
                correct_count=1 if score >= 60 else 0,
                incorrect_count=0 if score >= 60 else 1,
                next_revision_at=now + timedelta(hours=1 if score < 60 else 48),
            )
            db.add(q)
            db.flush()
            db.add(
                models.QuizResult(
                    quiz_id=quiz.id,
                    user_id=user_id,
                    subject_id=subj_id,
                    score_percent=score,
                    correct_answers=corr,
                    wrong_answers=wrong,
                    total_questions=tot,
                    answers_json=json.dumps([]),
                    time_spent_seconds=300,
                    completed_at=now - timedelta(days=days_ago),
                )
            )

    existing_cards = db.query(models.Flashcard).filter(models.Flashcard.user_id == user_id).count()
    if existing_cards == 0:
        starter_cards = [
            (cs.id, "Algorithms & Search", "A* Search", "What is the evaluation function in A* Search?", "f(n) = g(n) + h(n), combining path cost g(n) and admissible heuristic h(n).", "Medium", False),
            (bio.id, "Cell Biology", "Calvin Cycle", "Where in the chloroplast does the Calvin Cycle occur?", "In the stroma, fixing CO2 into glucose using ATP and NADPH.", "Medium", True),
            (phys.id, "Thermodynamics", "Carnot Efficiency", "What is the formula for maximum Carnot efficiency?", "1 - (T_C / T_H), where temperatures are measured in Kelvin.", "Hard", True),
        ]
        for subj_id, mod, topic_n, front, back, diff, fav in starter_cards:
            t = get_or_create_topic(db, subj_id, topic_n, mod)
            db.add(
                models.Flashcard(
                    user_id=user_id,
                    subject_id=subj_id,
                    topic_id=t.id,
                    module_name=mod,
                    topic_name=topic_n,
                    front=front,
                    back=back,
                    difficulty=diff,
                    is_favorite=fav,
                )
            )

    existing_notebooks = db.query(models.ConceptNotebook).filter(models.ConceptNotebook.user_id == user_id).count()
    if existing_notebooks == 0:
        starter_prefs = {
            "real_world_examples": 4,
            "theory_depth": 3,
            "simplicity_level": "simple",
            "learning_style": "analogies",
            "custom_instruction": "Show clear everyday examples alongside key principles.",
        }
        sections = GeminiService()._build_local_notebook(
            topic="Laws of Thermodynamics & Heat Engines",
            subject_name="Physics",
            source_text="First Law of Thermodynamics: Energy cannot be created or destroyed, only transformed. Carnot Efficiency: 1 - (T_C / T_H).",
            preferences=starter_prefs,
        )
        db.add(
            models.ConceptNotebook(
                user_id=user_id,
                subject_id=phys.id,
                title="Thermodynamics — Starter Concept Notebook",
                topic="Laws of Thermodynamics & Heat Engines",
                preferences_json=json.dumps(starter_prefs),
                sections_json=json.dumps(sections),
                refinements_json=json.dumps([]),
                ai_provider="local-fallback",
                created_at=now,
                updated_at=now,
            )
        )

    db.commit()
    return {"status": "ok", "message": "Versatile sample notes and demo analytics loaded."}
