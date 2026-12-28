"""Starter multi-subject PDF documents and demo analytics loader."""

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import GeminiService
from ..database import UPLOADS_DIR
from .adaptive_service import compute_revision_status, get_or_create_topic
from .auth_service import ensure_default_subject
from .pdf_service import (
    build_text_pdf_bytes,
    extract_chapters_and_topics,
    extract_text_from_pdf_bytes,
    safe_upload_path,
    sync_document_topics,
)

VERSATILE_SAMPLE_NOTES = [
    {
        "subject": "Physics",
        "color": "#0d9488",
        "module_name": "Classical Mechanics",
        "title": "Classical Mechanics & Newton's Laws",
        "sections": [
            (
                "Newton's Three Laws of Motion",
                [
                    "First Law (Inertia): An object remains at rest or in uniform straight-line motion unless acted upon by a net external force.",
                    "Second Law (F = ma): Net force equals mass multiplied by acceleration, determining how velocity changes over time.",
                    "Third Law (Action-Reaction): Every force exerted by body A on body B produces an equal and opposite force from body B on body A.",
                ],
            ),
            (
                "Work, Energy & Conservation Laws",
                [
                    "Kinetic Energy is KE = (1/2)mv^2 and Gravitational Potential Energy near Earth is PE = mgh.",
                    "Conservation of Mechanical Energy: Without non-conservative forces like friction, total mechanical energy KE + PE stays constant.",
                    "Conservation of Linear Momentum: Total momentum p = mv of an isolated system remains conserved during collisions.",
                ],
            ),
        ],
    },
    {
        "subject": "Computer Science",
        "color": "#0284c7",
        "module_name": "Algorithms & Search",
        "title": "Graph Search & A* Algorithms",
        "sections": [
            (
                "Uninformed Search Strategies",
                [
                    "Breadth-First Search (BFS): Uses a FIFO queue to explore nodes level by level. BFS is complete and optimal when all step costs are equal.",
                    "Depth-First Search (DFS): Uses a LIFO stack to expand the deepest unvisited node first with O(bm) space complexity.",
                    "Uniform Cost Search (UCS): Expands the node with the lowest cumulative path cost g(n) using a priority queue.",
                ],
            ),
            (
                "Heuristic & A* Search",
                [
                    "A* Search: Evaluates nodes using f(n) = g(n) + h(n), combining exact path cost g(n) and estimated heuristic h(n).",
                    "Admissible Heuristic: Never overestimates the true cost to reach the goal, guaranteeing optimal paths in tree search.",
                ],
            ),
        ],
    },
    {
        "subject": "Biology",
        "color": "#16a34a",
        "module_name": "Cell Biology",
        "title": "Photosynthesis & Cellular Respiration",
        "sections": [
            (
                "Light Reactions & Calvin Cycle",
                [
                    "Photosynthesis converts light energy, carbon dioxide, and water into glucose and oxygen inside chloroplasts where chlorophyll absorbs red and blue light.",
                    "Light-Dependent Reactions occur in the thylakoid membranes and produce ATP, NADPH, and oxygen.",
                    "Calvin Cycle occurs in the stroma and fixes carbon dioxide into glucose using ATP and NADPH.",
                ],
            ),
            (
                "Cellular Respiration",
                [
                    "Cellular Respiration breaks down glucose in mitochondria via glycolysis, the Krebs cycle, and the electron transport chain to produce ATP.",
                ],
            ),
        ],
    },
    {
        "subject": "Physics",
        "color": "#0d9488",
        "module_name": "Thermodynamics",
        "title": "Laws of Thermodynamics & Heat Engines",
        "sections": [
            (
                "First & Second Laws of Thermodynamics",
                [
                    "First Law of Thermodynamics: Energy cannot be created or destroyed, only transformed; Delta U = Q - W.",
                    "Second Law of Thermodynamics: Heat flows spontaneously from hotter to colder bodies, and entropy of an isolated system never decreases.",
                ],
            ),
            (
                "Carnot Efficiency & Entropy",
                [
                    "Carnot Efficiency: Maximum theoretical efficiency of a heat engine between hot reservoir T_H and cold reservoir T_C is 1 - (T_C / T_H).",
                    "Entropy measures microscopic disorder or unavailable thermal energy in a thermodynamic system.",
                ],
            ),
        ],
    },
    {
        "subject": "Mathematics",
        "color": "#4f46e5",
        "module_name": "Linear Algebra",
        "title": "Eigenvalues, Eigenvectors & Matrix Rank",
        "sections": [
            (
                "Eigenvalues & Characteristic Polynomial",
                [
                    "An eigenvector v of square matrix A satisfies A v = lambda v, where lambda is the scalar eigenvalue.",
                    "Characteristic Equation: Eigenvalues are found by solving det(A - lambda I) = 0.",
                ],
            ),
            (
                "Matrix Rank & Linear Independence",
                [
                    "Matrix Rank equals the dimension of the column space (number of linearly independent rows or columns).",
                    "Rank-Nullity Theorem: rank(A) + nullity(A) equals the total number of columns in matrix A.",
                ],
            ),
        ],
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
    """Load versatile multi-subject starter PDF documents into a student's library."""
    ensure_default_subject(db, user_id)
    existing_titles = {
        d.title for d in db.query(models.Document).filter(models.Document.user_id == user_id).all()
    }

    added = 0
    for spec in VERSATILE_SAMPLE_NOTES:
        if spec["title"] in existing_titles:
            continue
        subj = _get_or_create_subject(db, user_id, spec["subject"], spec["color"])
        pdf_bytes = build_text_pdf_bytes(spec["title"], spec["sections"])
        extracted_text, page_count = extract_text_from_pdf_bytes(pdf_bytes)
        extracted = extract_chapters_and_topics(extracted_text, doc_title=spec["title"])

        slug = re.sub(r"[^A-Za-z0-9\-]+", "_", spec["title"]).strip("_")[:50] or "starter_notes"
        pdf_filename = f"{slug}.pdf"
        saved_path = safe_upload_path(UPLOADS_DIR, f"{user_id}_{uuid.uuid4().hex[:8]}", pdf_filename)
        saved_path.write_bytes(pdf_bytes)

        doc = models.Document(
            user_id=user_id,
            subject_id=subj.id,
            module_name=spec["module_name"],
            title=spec["title"],
            filename=pdf_filename,
            file_type="pdf",
            file_path=str(saved_path),
            file_blob=pdf_bytes,
            extracted_text=extracted_text,
            extracted_chapters_json=json.dumps(extracted["chapters"]),
            extracted_topics_json=json.dumps(extracted["topics"]),
            word_count=len(extracted_text.split()),
            page_count=page_count,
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
