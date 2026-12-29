"""Notes Library, PDF/TXT upload, Topic Google Links Search, AI Note Creator, and Summarizer routes."""

import json
import re
import uuid
from pathlib import Path
from typing import List, Optional
from urllib.parse import quote_plus
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import models
from ..ai.gemini_client import SUMMARY_TYPE_LABELS
from ..database import UPLOADS_DIR, get_db
from ..services.auth_service import ensure_default_subject
from ..services.pdf_service import (
    NoExtractableTextError,
    build_text_pdf_bytes,
    extract_chapters_and_topics,
    extract_text_from_pdf_bytes,
    safe_content_disposition_filename,
    safe_upload_path,
    sanitize_filename,
    sync_document_topics,
)
from ..services.syllabus import AGENT_NOTE_STYLES, SUBJECT_SUGGESTIONS
from .deps import get_current_user, get_gemini_for_user

router = APIRouter(prefix="/api/notes", tags=["notes"])


class SubjectCreateRequest(BaseModel):
    name: str
    color: str = "#4f46e5"
    description: str = ""


class PasteNoteRequest(BaseModel):
    title: str
    content: str
    subject_id: Optional[int] = None
    subject_name: Optional[str] = None
    module_name: str = "General"


class UpdateDocumentRequest(BaseModel):
    title: Optional[str] = None
    subject_id: Optional[int] = None
    subject_name: Optional[str] = None
    module_name: Optional[str] = None
    content: Optional[str] = None


class TopicSearchLinksRequest(BaseModel):
    topic: str
    subject: str = ""


class AgentCreateNotesRequest(BaseModel):
    topic: str
    title: str = ""
    subject_id: Optional[int] = None
    subject_name: Optional[str] = None
    module_name: str = ""
    style: str = "comprehensive"
    instructions: str = ""
    save_to_library: bool = True


class GenerateTopicsPdfRequest(BaseModel):
    topics: List[str] = []
    topics_text: str = ""
    title: str = ""
    subject_id: Optional[int] = None
    subject_name: Optional[str] = None
    module_name: str = ""
    style: str = "comprehensive"
    instructions: str = ""


class SummarizeRequest(BaseModel):
    document_id: Optional[int] = None
    custom_text: Optional[str] = None
    summary_type: str = "detailed"
    extra_focus: str = ""
    save_to_notes: bool = True


class SyncDocumentItem(BaseModel):
    local_id: Optional[int] = None
    title: str
    subject_name: str = "General"
    module_name: str = "General"
    file_type: str = "pdf"
    filename: Optional[str] = None
    extracted_text: str = ""
    chapters: List[str] = []
    topics: List[str] = []
    page_count: int = 1
    word_count: int = 0


class SyncDocumentsRequest(BaseModel):
    documents: List[SyncDocumentItem] = []


def _serialize_doc(doc: models.Document, subject_name: str = "", include_text: bool = False) -> dict:
    payload = {
        "id": doc.id,
        "subject_id": doc.subject_id,
        "subject_name": subject_name or "General",
        "module_name": doc.module_name,
        "title": doc.title,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "word_count": doc.word_count,
        "page_count": doc.page_count,
        "chapters": json.loads(doc.extracted_chapters_json or "[]"),
        "topics": json.loads(doc.extracted_topics_json or "[]"),
        "preview": (doc.extracted_text[:280] + "...") if len(doc.extracted_text) > 280 else doc.extracted_text,
        "created_at": doc.created_at.isoformat(),
    }
    if include_text:
        payload["extracted_text"] = doc.extracted_text
    return payload


def _resolve_subject(
    db: Session,
    user_id: int,
    subject_id: Optional[int] = None,
    subject_name: Optional[str] = None,
) -> models.Subject:
    if subject_id:
        subj = (
            db.query(models.Subject)
            .filter(models.Subject.id == subject_id, models.Subject.user_id == user_id)
            .first()
        )
        if subj:
            return subj
    if subject_name and subject_name.strip():
        clean = subject_name.strip()
        existing = (
            db.query(models.Subject)
            .filter(models.Subject.user_id == user_id, models.Subject.name.ilike(clean))
            .first()
        )
        if existing:
            return existing
        palette = {s["name"].lower(): s["color"] for s in SUBJECT_SUGGESTIONS}
        new_subj = models.Subject(
            user_id=user_id,
            name=clean,
            color=palette.get(clean.lower(), "#4f46e5"),
            description=f"Study workspace for {clean}",
        )
        db.add(new_subj)
        db.flush()
        return new_subj
    return ensure_default_subject(db, user_id)


def _extract_and_merge_topics(
    text: str,
    title: str,
    known_topics: List[str],
    gemini=None,
) -> dict:
    meta = extract_chapters_and_topics(text, known_topics, doc_title=title)
    topics = list(meta["topics"])
    if gemini and getattr(gemini, "is_configured", False):
        try:
            ai_topics = gemini.extract_topics_from_text(text, title)
            seen = {t.lower() for t in topics}
            for t in ai_topics:
                if t.lower() not in seen:
                    seen.add(t.lower())
                    topics.append(t)
        except Exception:
            pass
    meta["topics"] = topics[:30]
    return meta


def _build_google_note_links(topic: str, subject: str = "") -> List[dict]:
    """Build direct Google search links strictly for finding and downloading study notes."""
    clean_topic = topic.strip()
    clean_subject = subject.strip()
    base_phrase = f"{clean_topic} {clean_subject}".strip() if clean_subject and clean_subject.lower() != "general" else clean_topic

    specs = [
        {
            "label": "Google PDF Notes (Direct PDF Files)",
            "description": f"Search Google directly for downloadable .pdf study notes on {clean_topic}.",
            "query": f"{base_phrase} notes filetype:pdf",
            "url": f"https://www.google.com/search?q={quote_plus(base_phrase + ' notes filetype:pdf')}",
            "badge": "PDF Download",
        },
        {
            "label": "University Lecture Notes & Slides (PDF)",
            "description": f"Find college/university lecture notes and slide decks for {clean_topic}.",
            "query": f"{base_phrase} lecture notes filetype:pdf",
            "url": f"https://www.google.com/search?q={quote_plus(base_phrase + ' lecture notes filetype:pdf')}",
            "badge": "Lecture PDF",
        },
        {
            "label": "Study Guide & Revision Summary (PDF)",
            "description": f"Search Google for concise study guides and exam summaries on {clean_topic}.",
            "query": f"{base_phrase} study guide summary filetype:pdf",
            "url": f"https://www.google.com/search?q={quote_plus(base_phrase + ' study guide summary filetype:pdf')}",
            "badge": "Study Guide",
        },
        {
            "label": "Cheat Sheet & Key Formulas (PDF)",
            "description": f"Find quick-reference cheat sheets and key concepts for {clean_topic}.",
            "query": f"{base_phrase} cheat sheet key concepts filetype:pdf",
            "url": f"https://www.google.com/search?q={quote_plus(base_phrase + ' cheat sheet key concepts filetype:pdf')}",
            "badge": "Cheat Sheet",
        },
        {
            "label": "Google Scholar (Academic Notes & Papers)",
            "description": f"Browse peer-reviewed papers and academic notes on {clean_topic}.",
            "query": f"{base_phrase} tutorial OR notes",
            "url": f"https://scholar.google.com/scholar?q={quote_plus(base_phrase + ' notes')}",
            "badge": "Google Scholar",
        },
        {
            "label": "Google Books (Textbook Chapters)",
            "description": f"Search reference textbooks and chapter previews covering {clean_topic}.",
            "query": base_phrase,
            "url": f"https://www.google.com/search?tbm=bks&q={quote_plus(base_phrase)}",
            "badge": "Textbooks",
        },
    ]
    return specs


@router.get("/syllabus")
def get_workspace_context(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the user's dynamic subjects, stored documents, and extracted topics (subject-agnostic)."""
    ensure_default_subject(db, user.id)
    subjects = db.query(models.Subject).filter(models.Subject.user_id == user.id).order_by(models.Subject.name.asc()).all()
    subj_map = {s.id: s for s in subjects}

    docs = (
        db.query(models.Document)
        .filter(models.Document.user_id == user.id)
        .order_by(models.Document.created_at.desc())
        .all()
    )
    topics = (
        db.query(models.Topic)
        .filter(models.Topic.subject_id.in_([s.id for s in subjects] or [0]))
        .order_by(models.Topic.name.asc())
        .all()
    )

    # Dynamic subject/document groupings (replaces the old hardcoded 10 AI modules)
    dynamic_groups = []
    for s in subjects:
        s_topics = [t.name for t in topics if t.subject_id == s.id]
        s_docs = [d for d in docs if d.subject_id == s.id]
        for d in s_docs:
            for dt in json.loads(d.extracted_topics_json or "[]"):
                if dt not in s_topics:
                    s_topics.append(dt)
        dynamic_groups.append(
            {
                "subject_id": s.id,
                "module": s.name,
                "short_name": s.name,
                "color": s.color,
                "topics": s_topics,
                "documents_count": len(s_docs),
            }
        )

    return {
        "syllabus": dynamic_groups,
        "subject_suggestions": SUBJECT_SUGGESTIONS,
        "note_styles": AGENT_NOTE_STYLES,
        "subjects": [
            {"id": s.id, "name": s.name, "color": s.color, "description": s.description}
            for s in subjects
        ],
        "documents": [_serialize_doc(d, subj_map[d.subject_id].name if d.subject_id in subj_map else "General") for d in docs],
        "topics": [
            {
                "id": t.id,
                "subject_id": t.subject_id,
                "subject_name": subj_map[t.subject_id].name if t.subject_id in subj_map else "General",
                "module_name": t.module_name,
                "name": t.name,
                "accuracy": t.accuracy,
                "revision_status": t.revision_status,
                "is_core_syllabus": t.is_core_syllabus,
            }
            for t in topics
        ],
    }


@router.post("/subjects")
def create_subject(
    payload: SubjectCreateRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Subject name is required.")
    existing = (
        db.query(models.Subject)
        .filter(models.Subject.user_id == user.id, models.Subject.name.ilike(name))
        .first()
    )
    if existing:
        return {"id": existing.id, "name": existing.name, "color": existing.color, "description": existing.description}
    subj = models.Subject(
        user_id=user.id,
        name=name,
        color=payload.color,
        description=payload.description or f"Study workspace for {name}",
    )
    db.add(subj)
    db.commit()
    db.refresh(subj)
    return {"id": subj.id, "name": subj.name, "color": subj.color, "description": subj.description}


@router.get("/documents")
def list_documents(
    subject_id: Optional[int] = None,
    module_name: Optional[str] = None,
    q: Optional[str] = None,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Document).filter(models.Document.user_id == user.id)
    if subject_id:
        query = query.filter(models.Document.subject_id == subject_id)
    if module_name and module_name != "All":
        query = query.filter(models.Document.module_name == module_name)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            (models.Document.title.ilike(like))
            | (models.Document.extracted_text.ilike(like))
            | (models.Document.extracted_topics_json.ilike(like))
            | (models.Document.module_name.ilike(like))
        )

    docs = query.order_by(models.Document.created_at.desc()).all()
    subj_map = {s.id: s.name for s in db.query(models.Subject).filter(models.Subject.user_id == user.id).all()}
    return {"documents": [_serialize_doc(d, subj_map.get(d.subject_id, "General")) for d in docs]}


@router.get("/documents/{doc_id}")
def get_document(
    doc_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(models.Document)
        .filter(models.Document.id == doc_id, models.Document.user_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    subj = db.query(models.Subject).filter(models.Subject.id == doc.subject_id).first()
    data = _serialize_doc(doc, subj.name if subj else "General")
    data["extracted_text"] = doc.extracted_text
    return {"document": data}


@router.patch("/documents/{doc_id}")
def update_document(
    doc_id: int,
    payload: UpdateDocumentRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Rename a stored PDF/note or update its subject, category, or pasted content."""
    doc = (
        db.query(models.Document)
        .filter(models.Document.id == doc_id, models.Document.user_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    if payload.title is not None and payload.title.strip():
        doc.title = payload.title.strip()
    if payload.subject_id is not None or (payload.subject_name and payload.subject_name.strip()):
        subj = _resolve_subject(db, user.id, payload.subject_id, payload.subject_name)
        doc.subject_id = subj.id
    if payload.module_name is not None and payload.module_name.strip():
        doc.module_name = payload.module_name.strip()
    if payload.content is not None and payload.content.strip() and doc.file_type in {"paste", "agent", "txt"}:
        doc.extracted_text = payload.content.strip()
        doc.word_count = len(doc.extracted_text.split())
        known = [t.name for t in db.query(models.Topic).filter(models.Topic.subject_id == doc.subject_id).all()]
        meta = extract_chapters_and_topics(doc.extracted_text, known, doc_title=doc.title)
        doc.extracted_chapters_json = json.dumps(meta["chapters"])
        doc.extracted_topics_json = json.dumps(meta["topics"])
        sync_document_topics(db, doc.subject_id, doc.module_name, meta["topics"])

    db.commit()
    db.refresh(doc)
    subj = db.query(models.Subject).filter(models.Subject.id == doc.subject_id).first()
    return {"document": _serialize_doc(doc, subj.name if subj else "General", include_text=True)}


@router.get("/documents/{doc_id}/file")
def download_document_file(
    doc_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(models.Document)
        .filter(models.Document.id == doc_id, models.Document.user_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    if doc.file_blob:
        content = bytes(doc.file_blob)
        media_type = "application/pdf" if doc.file_type == "pdf" else "text/plain; charset=utf-8"
        dl_name = safe_content_disposition_filename(doc.filename or f"{doc.title}.{doc.file_type}")
    elif doc.file_path and Path(doc.file_path).exists():
        content = Path(doc.file_path).read_bytes()
        media_type = "application/pdf" if doc.file_type == "pdf" else "text/plain; charset=utf-8"
        dl_name = safe_content_disposition_filename(doc.filename or f"{doc.title}.{doc.file_type}")
    else:
        content = doc.extracted_text.encode("utf-8")
        media_type = "text/plain; charset=utf-8"
        dl_name = safe_content_disposition_filename(f"{doc.title}.txt")

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{dl_name}"'},
    )


MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB


async def _parse_uploaded_file(file: UploadFile):
    filename = sanitize_filename(file.filename or "uploaded_notes")
    lower = filename.lower()
    if not (lower.endswith(".pdf") or lower.endswith(".txt") or lower.endswith(".md")):
        raise HTTPException(status_code=400, detail="Only PDF (.pdf) and text (.txt, .md) files are supported.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds the 15 MB limit.")

    if lower.endswith(".pdf"):
        try:
            extracted_text, page_count = extract_text_from_pdf_bytes(raw_bytes)
        except NoExtractableTextError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read PDF file: {exc}")
        file_type = "pdf"
    else:
        try:
            extracted_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            extracted_text = raw_bytes.decode("latin-1", errors="ignore")
        extracted_text = extracted_text.strip()
        if not extracted_text:
            raise HTTPException(status_code=422, detail="Uploaded text file contains no readable text.")
        page_count = 1
        file_type = "txt"

    return filename, raw_bytes, file_type, extracted_text, page_count


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(""),
    subject_id: Optional[int] = Form(None),
    subject_name: str = Form(""),
    module_name: str = Form("General"),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename, raw_bytes, file_type, extracted_text, page_count = await _parse_uploaded_file(file)

    subj = _resolve_subject(db, user.id, subject_id, subject_name)
    doc_title = title.strip() or filename.rsplit(".", 1)[0]
    known_topics = [t.name for t in db.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()]
    gemini = get_gemini_for_user(user)
    extracted_meta = _extract_and_merge_topics(extracted_text, doc_title, known_topics, gemini=gemini)

    saved_path = safe_upload_path(UPLOADS_DIR, f"{user.id}_{uuid.uuid4().hex[:8]}", filename)
    saved_path.write_bytes(raw_bytes)

    category_label = (module_name or "").strip() or subj.name
    doc = models.Document(
        user_id=user.id,
        subject_id=subj.id,
        module_name=category_label,
        title=doc_title,
        filename=filename,
        file_type=file_type,
        file_path=str(saved_path),
        file_blob=raw_bytes,
        extracted_text=extracted_text,
        extracted_chapters_json=json.dumps(extracted_meta["chapters"]),
        extracted_topics_json=json.dumps(extracted_meta["topics"]),
        word_count=len(extracted_text.split()),
        page_count=page_count,
    )
    db.add(doc)
    sync_document_topics(db, subj.id, category_label, extracted_meta["topics"])
    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=subj.id,
            activity_type="reading",
            duration_minutes=15.0,
            notes=f"Uploaded document: {doc.title}",
        )
    )
    db.commit()
    db.refresh(doc)
    return {"document": _serialize_doc(doc, subj.name, include_text=True)}


@router.post("/documents/{doc_id}/replace")
async def replace_document_file(
    doc_id: int,
    file: UploadFile = File(...),
    title: str = Form(""),
    subject_id: Optional[int] = Form(None),
    module_name: str = Form(""),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace an existing stored PDF/TXT file and refresh its extracted text and topics."""
    doc = (
        db.query(models.Document)
        .filter(models.Document.id == doc_id, models.Document.user_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    filename, raw_bytes, file_type, extracted_text, page_count = await _parse_uploaded_file(file)
    subj = _resolve_subject(db, user.id, subject_id or doc.subject_id, None)
    doc_title = title.strip() or doc.title or filename.rsplit(".", 1)[0]
    category_label = module_name.strip() or doc.module_name or subj.name

    known_topics = [t.name for t in db.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()]
    gemini = get_gemini_for_user(user)
    extracted_meta = _extract_and_merge_topics(extracted_text, doc_title, known_topics, gemini=gemini)

    old_path = doc.file_path
    saved_path = safe_upload_path(UPLOADS_DIR, f"{user.id}_{uuid.uuid4().hex[:8]}", filename)
    saved_path.write_bytes(raw_bytes)

    doc.subject_id = subj.id
    doc.module_name = category_label
    doc.title = doc_title
    doc.filename = filename
    doc.file_type = file_type
    doc.file_path = str(saved_path)
    doc.file_blob = raw_bytes
    doc.extracted_text = extracted_text
    doc.extracted_chapters_json = json.dumps(extracted_meta["chapters"])
    doc.extracted_topics_json = json.dumps(extracted_meta["topics"])
    doc.word_count = len(extracted_text.split())
    doc.page_count = page_count

    sync_document_topics(db, subj.id, category_label, extracted_meta["topics"])
    db.commit()
    db.refresh(doc)

    if old_path and old_path != str(saved_path):
        try:
            p = Path(old_path).resolve()
            if str(p).startswith(str(UPLOADS_DIR.resolve())) and p.is_file():
                p.unlink(missing_ok=True)
        except Exception:
            pass

    data = _serialize_doc(doc, subj.name)
    data["extracted_text"] = doc.extracted_text
    return {"document": data}


@router.post("/paste")
def paste_notes(
    payload: PasteNoteRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    content = payload.content.strip()
    title = payload.title.strip()
    if not content or not title:
        raise HTTPException(status_code=400, detail="Both document name (title) and note content are required.")

    subj = _resolve_subject(db, user.id, payload.subject_id, payload.subject_name)
    known_topics = [t.name for t in db.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()]
    gemini = get_gemini_for_user(user)
    extracted_meta = _extract_and_merge_topics(content, title, known_topics, gemini=gemini)

    category_label = (payload.module_name or "").strip() or subj.name
    doc = models.Document(
        user_id=user.id,
        subject_id=subj.id,
        module_name=category_label,
        title=title,
        filename=None,
        file_type="paste",
        file_path=None,
        extracted_text=content,
        extracted_chapters_json=json.dumps(extracted_meta["chapters"]),
        extracted_topics_json=json.dumps(extracted_meta["topics"]),
        word_count=len(content.split()),
        page_count=1,
    )
    db.add(doc)
    sync_document_topics(db, subj.id, category_label, extracted_meta["topics"])
    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=subj.id,
            activity_type="reading",
            duration_minutes=10.0,
            notes=f"Added pasted notes: {doc.title}",
        )
    )
    db.commit()
    db.refresh(doc)
    return {"document": _serialize_doc(doc, subj.name, include_text=True)}


@router.post("/search-links")
def search_topic_google_links(
    payload: TopicSearchLinksRequest,
    _user: models.User = Depends(get_current_user),
):
    """Return ONLY direct Google search links to find and download notes on the requested topic."""
    topic = payload.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Please enter a topic name to search.")
    links = _build_google_note_links(topic, payload.subject)
    return {
        "topic": topic,
        "subject": payload.subject.strip(),
        "links": links,
    }


@router.post("/agent-create")
def create_notes_with_agent(
    payload: AgentCreateNotesRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate structured study notes on any topic using the AI agent and optionally save to My Notes."""
    topic = payload.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic name is required to create notes.")

    subj = _resolve_subject(db, user.id, payload.subject_id, payload.subject_name)
    doc_title = payload.title.strip() or f"{topic} – Study Notes"

    gemini = get_gemini_for_user(user)
    gen_res = gemini.generate_topic_notes(
        topic=topic,
        subject_name=subj.name,
        style=payload.style,
        instructions=payload.instructions.strip(),
    )
    content = gen_res["content"]

    saved_doc = None
    if payload.save_to_library:
        known_topics = [t.name for t in db.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()]
        extracted_meta = _extract_and_merge_topics(content, doc_title, known_topics, gemini=gemini)
        if topic not in extracted_meta["topics"]:
            extracted_meta["topics"].insert(0, topic)

        category_label = (payload.module_name or "").strip() or subj.name
        doc = models.Document(
            user_id=user.id,
            subject_id=subj.id,
            module_name=category_label,
            title=doc_title,
            filename=None,
            file_type="agent",
            file_path=None,
            extracted_text=content,
            extracted_chapters_json=json.dumps(extracted_meta["chapters"]),
            extracted_topics_json=json.dumps(extracted_meta["topics"]),
            word_count=len(content.split()),
            page_count=1,
        )
        db.add(doc)
        sync_document_topics(db, subj.id, category_label, extracted_meta["topics"])
        db.add(
            models.StudySession(
                user_id=user.id,
                subject_id=subj.id,
                activity_type="reading",
                duration_minutes=10.0,
                notes=f"Created AI Agent notes: {doc.title}",
            )
        )
        db.commit()
        db.refresh(doc)
        saved_doc = _serialize_doc(doc, subj.name, include_text=True)

    return {
        "topic": topic,
        "title": doc_title,
        "subject_name": subj.name,
        "content": content,
        "ai_provider": gen_res.get("ai_provider", "gemini"),
        "ai_error": gen_res.get("ai_error"),
        "document": saved_doc,
    }


@router.post("/generate-topics-pdf")
def generate_pdf_from_topics(
    payload: GenerateTopicsPdfRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a real downloadable PDF study booklet from user-supplied topic names and store it in Notes Library."""
    raw_items: List[str] = list(payload.topics or [])
    if payload.topics_text:
        raw_items.extend(re.split(r"[\n,;]+", payload.topics_text))

    clean_topics: List[str] = []
    seen = set()
    for item in raw_items:
        t = item.strip()
        if t and len(t) <= 100 and t.lower() not in seen:
            seen.add(t.lower())
            clean_topics.append(t)
        if len(clean_topics) >= 15:
            break

    if not clean_topics:
        raise HTTPException(status_code=400, detail="Please enter at least one topic name to generate a PDF.")

    subj = _resolve_subject(db, user.id, payload.subject_id, payload.subject_name)
    default_title = ", ".join(clean_topics[:3]) + ("..." if len(clean_topics) > 3 else "") + " – Study PDF"
    doc_title = payload.title.strip() or default_title

    gemini = get_gemini_for_user(user)
    sec_res = gemini.generate_multi_topic_sections(
        topics=clean_topics,
        subject_name=subj.name,
        style=payload.style,
        instructions=payload.instructions.strip(),
    )
    sections = sec_res["sections"]

    pdf_bytes = build_text_pdf_bytes(doc_title, sections)
    slug = re.sub(r"[^A-Za-z0-9\-]+", "_", doc_title).strip("_")[:50] or "study_notes"
    pdf_filename = f"{slug}.pdf"
    saved_path = safe_upload_path(UPLOADS_DIR, f"{user.id}_{uuid.uuid4().hex[:8]}", pdf_filename)
    saved_path.write_bytes(pdf_bytes)

    extracted_text, page_count = extract_text_from_pdf_bytes(pdf_bytes)
    section_headings = [sec_title for sec_title, _ in sections]
    merged_topics = list(clean_topics)
    for sh in section_headings:
        if sh.lower() not in {t.lower() for t in merged_topics}:
            merged_topics.append(sh)

    category_label = (payload.module_name or "").strip() or subj.name
    doc = models.Document(
        user_id=user.id,
        subject_id=subj.id,
        module_name=category_label,
        title=doc_title,
        filename=pdf_filename,
        file_type="pdf",
        file_path=str(saved_path),
        file_blob=pdf_bytes,
        extracted_text=extracted_text,
        extracted_chapters_json=json.dumps(section_headings),
        extracted_topics_json=json.dumps(merged_topics[:30]),
        word_count=len(extracted_text.split()),
        page_count=page_count,
    )
    db.add(doc)
    sync_document_topics(db, subj.id, category_label, merged_topics)
    db.add(
        models.StudySession(
            user_id=user.id,
            subject_id=subj.id,
            activity_type="reading",
            duration_minutes=12.0,
            notes=f"Generated topic PDF: {doc.title}",
        )
    )
    db.commit()
    db.refresh(doc)

    markdown_preview = "\n\n".join(
        f"## {sec_title}\n" + "\n\n".join(paras) for sec_title, paras in sections
    )

    return {
        "title": doc_title,
        "subject_name": subj.name,
        "topics": merged_topics,
        "content": markdown_preview,
        "ai_provider": sec_res.get("ai_provider", "gemini"),
        "ai_error": sec_res.get("ai_error"),
        "document": _serialize_doc(doc, subj.name, include_text=True),
    }


@router.post("/sync")
def sync_documents(
    payload: SyncDocumentsRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Restore uploaded/created documents onto the active container when running across serverless instances."""
    existing_docs = db.query(models.Document).filter(models.Document.user_id == user.id).all()
    existing_map = {
        ((d.title or "").strip().lower(), (d.file_type or "").strip().lower()): d
        for d in existing_docs
    }

    id_map: dict[str, int] = {}
    synced_count = 0

    for item in payload.documents[:25]:
        title = item.title.strip()
        text = item.extracted_text.strip()
        if not title or not text:
            continue
        key = (title.lower(), (item.file_type or "pdf").strip().lower())
        existing = existing_map.get(key)
        if existing:
            if item.local_id is not None:
                id_map[str(item.local_id)] = existing.id
            continue

        subj = _resolve_subject(db, user.id, subject_name=item.subject_name)
        category_label = (item.module_name or "").strip() or subj.name
        known_topics = [t.name for t in db.query(models.Topic).filter(models.Topic.subject_id == subj.id).all()]
        meta = extract_chapters_and_topics(text, known_topics, doc_title=title)
        merged_topics = list(dict.fromkeys([*(item.topics or []), *meta["topics"]]))[:30]
        chapters = item.chapters or meta["chapters"]

        blob = None
        if (item.file_type or "pdf").lower() == "pdf":
            paras = [p.strip() for p in text.split("\n\n") if p.strip()] or [text]
            try:
                blob = build_text_pdf_bytes(title, [(category_label, paras[:40])])
            except Exception:
                blob = None

        new_doc = models.Document(
            user_id=user.id,
            subject_id=subj.id,
            module_name=category_label,
            title=title,
            filename=sanitize_filename(item.filename) if item.filename else None,
            file_type=(item.file_type or "pdf").lower(),
            file_path=None,
            file_blob=blob,
            extracted_text=text,
            extracted_chapters_json=json.dumps(chapters),
            extracted_topics_json=json.dumps(merged_topics),
            word_count=item.word_count or len(text.split()),
            page_count=max(1, item.page_count or 1),
        )
        db.add(new_doc)
        db.flush()
        sync_document_topics(db, subj.id, category_label, merged_topics)
        existing_map[key] = new_doc
        if item.local_id is not None:
            id_map[str(item.local_id)] = new_doc.id
        synced_count += 1

    if synced_count:
        db.commit()

    all_docs = (
        db.query(models.Document)
        .filter(models.Document.user_id == user.id)
        .order_by(models.Document.created_at.desc())
        .all()
    )
    subj_map = {s.id: s.name for s in db.query(models.Subject).filter(models.Subject.user_id == user.id).all()}
    return {
        "synced": synced_count,
        "id_map": id_map,
        "documents": [_serialize_doc(d, subj_map.get(d.subject_id, "General")) for d in all_docs],
    }


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(models.Document)
        .filter(models.Document.id == doc_id, models.Document.user_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    file_path = doc.file_path
    db.delete(doc)
    db.commit()

    # Clean up uploaded file on disk if no other document shares the path
    if file_path:
        other_ref = db.query(models.Document.id).filter(models.Document.file_path == file_path).first()
        if not other_ref:
            try:
                p = Path(file_path).resolve()
                if str(p).startswith(str(UPLOADS_DIR.resolve())) and p.is_file():
                    p.unlink(missing_ok=True)
            except Exception:
                pass
    return {"status": "deleted", "id": doc_id}


@router.get("/summary-types")
def get_summary_types():
    return {
        "summary_types": [{"id": k, "label": v} for k, v in SUMMARY_TYPE_LABELS.items()]
    }


@router.post("/summarize")
def summarize_notes(
    payload: SummarizeRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = None
    source_text = (payload.custom_text or "").strip()
    doc_title = "Pasted Study Notes"
    subj_id = None
    module_name = "General"

    if payload.document_id:
        doc = (
            db.query(models.Document)
            .filter(models.Document.id == payload.document_id, models.Document.user_id == user.id)
            .first()
        )
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found.")
        source_text = doc.extracted_text
        doc_title = doc.title
        subj_id = doc.subject_id
        module_name = doc.module_name

    if not source_text:
        raise HTTPException(status_code=400, detail="Select a stored document or paste text to summarize.")

    gemini = get_gemini_for_user(user)
    res = gemini.summarize_notes(
        source_text=source_text,
        summary_type=payload.summary_type,
        doc_title=doc_title,
        extra_focus=payload.extra_focus,
    )

    saved_note_id = None
    if payload.save_to_notes:
        subj = _resolve_subject(db, user.id, subj_id)
        note = models.Note(
            user_id=user.id,
            subject_id=subj.id,
            document_id=doc.id if doc else None,
            module_name=module_name,
            title=f"{res['label']} – {doc_title}",
            content=res["content"],
            summary_type=payload.summary_type,
            is_ai_generated=True,
        )
        db.add(note)
        db.add(
            models.StudySession(
                user_id=user.id,
                subject_id=subj.id,
                activity_type="summary",
                duration_minutes=15.0,
                notes=f"Generated {res['label']} for {doc_title}",
            )
        )
        db.commit()
        db.refresh(note)
        saved_note_id = note.id

    return {**res, "saved_note_id": saved_note_id, "document_title": doc_title}


@router.get("/summaries")
def list_saved_summaries(
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notes = (
        db.query(models.Note)
        .filter(models.Note.user_id == user.id)
        .order_by(models.Note.created_at.desc())
        .all()
    )
    return {
        "notes": [
            {
                "id": n.id,
                "document_id": n.document_id,
                "module_name": n.module_name,
                "title": n.title,
                "content": n.content,
                "summary_type": n.summary_type,
                "is_ai_generated": n.is_ai_generated,
                "created_at": n.created_at.isoformat(),
            }
            for n in notes
        ]
    }


@router.delete("/summaries/{note_id}")
def delete_summary(
    note_id: int,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = (
        db.query(models.Note)
        .filter(models.Note.id == note_id, models.Note.user_id == user.id)
        .first()
    )
    if not note:
        raise HTTPException(status_code=404, detail="Note not found.")
    db.delete(note)
    db.commit()
    return {"status": "deleted"}
