"""Interactive High-Level Concept Notebook routes (adaptive to learner preferences)."""

import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..database import IS_PERSISTENT_DB, get_db
from ..services.pdf_service import build_text_pdf_bytes, safe_content_disposition_filename
from .deps import get_current_user, get_gemini_for_user

router = APIRouter(prefix="/api/notebooks", tags=["notebooks"])


class NotebookPreferences(BaseModel):
    real_world_examples: int = Field(default=4, ge=1, le=5)
    theory_depth: int = Field(default=3, ge=1, le=5)
    simplicity_level: str = "simple"  # eli12 | simple | standard | exam_ready
    learning_style: str = "analogies"  # analogies | step_by_step | visual_mental_model | problem_first
    custom_instruction: str = ""


class CreateNotebookRequest(BaseModel):
    topic: str = Field(..., min_length=1, max_length=255)
    title: str = ""
    subject_id: Optional[int] = None
    subject_name: str = ""
    document_id: Optional[int] = None
    preferences: NotebookPreferences = Field(default_factory=NotebookPreferences)


class RefineNotebookRequest(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=1000)
    preferences: Optional[NotebookPreferences] = None
    topic: str = ""
    title: str = ""
    subject_name: str = ""
    sections: Optional[Dict[str, Any]] = None


class ExportNotebookPdfRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    topic: str = ""
    sections: Dict[str, Any] = Field(default_factory=dict)


def _serialize_notebook(nb: models.ConceptNotebook, subject_name: str = "General") -> dict:
    try:
        prefs = json.loads(nb.preferences_json or "{}")
    except json.JSONDecodeError:
        prefs = {}
    try:
        sections = json.loads(nb.sections_json or "{}")
    except json.JSONDecodeError:
        sections = {}
    try:
        refinements = json.loads(nb.refinements_json or "[]")
    except json.JSONDecodeError:
        refinements = []
    return {
        "id": nb.id,
        "title": nb.title,
        "topic": nb.topic,
        "subject_id": nb.subject_id,
        "subject_name": subject_name,
        "document_id": nb.document_id,
        "preferences": prefs,
        "sections": sections,
        "refinements": refinements,
        "ai_provider": nb.ai_provider,
        "created_at": nb.created_at.isoformat() if nb.created_at else None,
        "updated_at": nb.updated_at.isoformat() if nb.updated_at else None,
    }


def _subject_name_map(db: Session, user_id: int) -> Dict[int, str]:
    return {
        s.id: s.name
        for s in db.query(models.Subject).filter(models.Subject.user_id == user_id).all()
    }


@router.get("")
def list_notebooks(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(models.ConceptNotebook)
        .filter(models.ConceptNotebook.user_id == user.id)
        .order_by(models.ConceptNotebook.updated_at.desc())
        .all()
    )
    subj_map = _subject_name_map(db, user.id)
    return {
        "notebooks": [
            _serialize_notebook(nb, subj_map.get(nb.subject_id, "General"))
            for nb in rows
        ]
    }


@router.post("/generate")
def generate_notebook(
    payload: CreateNotebookRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = payload.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Please enter a topic or concept name.")

    source_text = ""
    subj_id = payload.subject_id
    subj_name = payload.subject_name.strip() or "General"

    if payload.document_id:
        doc = (
            db.query(models.Document)
            .filter(models.Document.id == payload.document_id, models.Document.user_id == user.id)
            .first()
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Selected document was not found.")
        source_text = doc.extracted_text
        if not subj_id:
            subj_id = doc.subject_id

    if subj_id:
        subj = (
            db.query(models.Subject)
            .filter(models.Subject.id == subj_id, models.Subject.user_id == user.id)
            .first()
        )
        if subj:
            subj_name = subj.name

    prefs_dict = payload.preferences.model_dump()
    gemini = get_gemini_for_user(user)
    res = gemini.generate_concept_notebook(
        topic=topic,
        subject_name=subj_name,
        source_text=source_text,
        preferences=prefs_dict,
    )

    title = payload.title.strip() or f"{topic} — Concept Notebook"
    now = datetime.now(timezone.utc)
    nb = models.ConceptNotebook(
        user_id=user.id,
        subject_id=subj_id,
        document_id=payload.document_id,
        title=title,
        topic=topic,
        preferences_json=json.dumps(prefs_dict),
        sections_json=json.dumps(res["sections"]),
        refinements_json=json.dumps(
            [{"instruction": prefs_dict["custom_instruction"], "at": now.isoformat()}]
            if prefs_dict.get("custom_instruction")
            else []
        ),
        ai_provider=res.get("ai_provider", "gemini"),
        created_at=now,
        updated_at=now,
    )
    db.add(nb)
    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=subj_id,
            activity_type="notebook",
            duration_minutes=15.0,
            notes=f"Created Concept Notebook: {title}",
        )
    )
    db.commit()
    db.refresh(nb)

    return {
        "notebook": _serialize_notebook(nb, subj_name),
        "ai_provider": res.get("ai_provider", "gemini"),
        "ai_error": res.get("ai_error"),
    }


@router.get("/{notebook_id}")
def get_notebook(
    notebook_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    nb = (
        db.query(models.ConceptNotebook)
        .filter(models.ConceptNotebook.id == notebook_id, models.ConceptNotebook.user_id == user.id)
        .first()
    )
    if not nb:
        raise HTTPException(status_code=404, detail="Concept notebook not found.")
    subj_map = _subject_name_map(db, user.id)
    return {"notebook": _serialize_notebook(nb, subj_map.get(nb.subject_id, "General"))}


@router.post("/{notebook_id}/refine")
def refine_notebook(
    notebook_id: int,
    payload: RefineNotebookRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    nb = (
        db.query(models.ConceptNotebook)
        .filter(models.ConceptNotebook.id == notebook_id, models.ConceptNotebook.user_id == user.id)
        .first()
    )
    if not nb:
        if not IS_PERSISTENT_DB and payload.topic.strip():
            # Recover notebook seamlessly when routed to another ephemeral Vercel container
            now = datetime.now(timezone.utc)
            fallback_subj_name = payload.subject_name.strip() or "General"
            subj = (
                db.query(models.Subject)
                .filter(models.Subject.user_id == user.id, models.Subject.name.ilike(fallback_subj_name))
                .first()
            )
            if not subj:
                subj = (
                    db.query(models.Subject)
                    .filter(models.Subject.user_id == user.id)
                    .order_by(models.Subject.id.asc())
                    .first()
                )
            nb = models.ConceptNotebook(
                user_id=user.id,
                subject_id=subj.id if subj else None,
                title=payload.title.strip() or f"{payload.topic.strip()} — Concept Notebook",
                topic=payload.topic.strip(),
                preferences_json=json.dumps(payload.preferences.model_dump() if payload.preferences else {}),
                sections_json=json.dumps(payload.sections or {}),
                refinements_json="[]",
                ai_provider="local-fallback",
                created_at=now,
                updated_at=now,
            )
            db.add(nb)
            db.flush()
        else:
            raise HTTPException(status_code=404, detail="Concept notebook not found.")

    instruction = payload.instruction.strip()
    if not instruction:
        raise HTTPException(status_code=400, detail="Please enter what you want the agent to adjust.")

    try:
        current_prefs = json.loads(nb.preferences_json or "{}")
    except json.JSONDecodeError:
        current_prefs = {}
    if payload.preferences:
        current_prefs = payload.preferences.model_dump()
    current_prefs["custom_instruction"] = instruction

    # Adjust numeric dials smoothly when learner writes explicit feedback
    low = instruction.lower()
    if any(k in low for k in ("more real", "real world", "real-world", "more example")):
        current_prefs["real_world_examples"] = 5
    if any(k in low for k in ("more theory", "deep theory", "formal", "derivation", "proof")):
        current_prefs["theory_depth"] = 5
    if any(k in low for k in ("simpler", "simplify", "easier", "eli12", "like i'm 12")):
        current_prefs["simplicity_level"] = "eli12"

    try:
        current_sections = json.loads(nb.sections_json or "{}")
    except json.JSONDecodeError:
        current_sections = {}

    source_text = ""
    if nb.document_id:
        doc = db.query(models.Document).filter(models.Document.id == nb.document_id).first()
        if doc:
            source_text = doc.extracted_text

    subj_map = _subject_name_map(db, user.id)
    subj_name = subj_map.get(nb.subject_id, "General")

    gemini = get_gemini_for_user(user)
    res = gemini.refine_concept_notebook(
        topic=nb.topic,
        subject_name=subj_name,
        current_sections=current_sections,
        instruction=instruction,
        preferences=current_prefs,
        source_text=source_text,
    )

    try:
        refinements = json.loads(nb.refinements_json or "[]")
    except json.JSONDecodeError:
        refinements = []
    now = datetime.now(timezone.utc)
    refinements.append({"instruction": instruction, "at": now.isoformat()})

    nb.preferences_json = json.dumps(current_prefs)
    nb.sections_json = json.dumps(res["sections"])
    nb.refinements_json = json.dumps(refinements[-20:])
    nb.ai_provider = res.get("ai_provider", "gemini")
    nb.updated_at = now
    db.commit()
    db.refresh(nb)

    return {
        "notebook": _serialize_notebook(nb, subj_name),
        "ai_provider": res.get("ai_provider", "gemini"),
        "ai_error": res.get("ai_error"),
    }


def _build_notebook_pdf_bytes(title: str, topic: str, sec: dict) -> tuple[bytes, str]:
    pdf_sections: List[tuple] = []
    bp = sec.get("big_picture") or {}
    if bp:
        pdf_sections.append((
            bp.get("headline") or f"Big Picture: {topic or title}",
            [
                bp.get("simple_summary", ""),
                f"Why It Matters: {bp.get('why_it_matters', '')}",
                f"Mental Model: {bp.get('mental_model', '')}",
            ],
        ))
    for card in sec.get("concept_cards") or []:
        paras = [
            f"Simple Explanation: {card.get('simple_explanation', '')}",
            f"Theory & Principles: {card.get('theory_deep_dive', '')}",
        ]
        for idx, ex in enumerate(card.get("real_world_examples") or [], start=1):
            paras.append(f"Real-World Example {idx}: {ex}")
        if card.get("analogy"):
            paras.append(f"Analogy: {card.get('analogy')}")
        if card.get("key_rule_or_formula"):
            paras.append(f"Key Rule: {card.get('key_rule_or_formula')}")
        pdf_sections.append((card.get("title") or "Concept", paras))

    wt = sec.get("worked_walkthrough") or {}
    if wt:
        pdf_sections.append((
            f"Worked Walkthrough: {wt.get('scenario', '')}",
            list(wt.get("steps") or []) + ([f"Takeaway: {wt.get('takeaway')}"] if wt.get("takeaway") else []),
        ))

    if sec.get("cheat_sheet"):
        pdf_sections.append(("1-Minute Revision Cheat Sheet", [f"- {item}" for item in sec["cheat_sheet"]]))

    pdf_bytes = build_text_pdf_bytes(title, pdf_sections or [(topic or title, [title])])
    slug = re.sub(r"[^A-Za-z0-9\-]+", "_", title).strip("_")[:50] or "concept_notebook"
    return pdf_bytes, safe_content_disposition_filename(f"{slug}.pdf")


@router.post("/export-pdf")
def export_notebook_pdf_stateless(
    payload: ExportNotebookPdfRequest,
    _user: models.User = Depends(get_current_user),
):
    """Export an active Concept Notebook directly to PDF across serverless containers."""
    pdf_bytes, dl_name = _build_notebook_pdf_bytes(payload.title.strip(), payload.topic.strip(), payload.sections)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
    )


@router.get("/{notebook_id}/pdf")
def export_notebook_pdf(
    notebook_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    nb = (
        db.query(models.ConceptNotebook)
        .filter(models.ConceptNotebook.id == notebook_id, models.ConceptNotebook.user_id == user.id)
        .first()
    )
    if not nb:
        raise HTTPException(status_code=404, detail="Concept notebook not found.")

    try:
        sec = json.loads(nb.sections_json or "{}")
    except json.JSONDecodeError:
        sec = {}

    pdf_bytes, dl_name = _build_notebook_pdf_bytes(nb.title, nb.topic, sec)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{dl_name}"'},
    )


@router.delete("/{notebook_id}")
def delete_notebook(
    notebook_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    nb = (
        db.query(models.ConceptNotebook)
        .filter(models.ConceptNotebook.id == notebook_id, models.ConceptNotebook.user_id == user.id)
        .first()
    )
    if not nb:
        raise HTTPException(status_code=404, detail="Concept notebook not found.")
    db.delete(nb)
    db.commit()
    return {"status": "deleted", "id": notebook_id}
