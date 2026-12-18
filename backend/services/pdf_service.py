"""PDF, TXT, and note text extraction plus subject-agnostic chapter/topic parsing."""

import io
import re
from collections import Counter
from typing import Dict, List, Tuple
from pypdf import PdfReader
from sqlalchemy.orm import Session

from .. import models


class NoExtractableTextError(ValueError):
    """Raised when an uploaded PDF contains no extractable text (e.g. scanned images)."""


def extract_text_from_pdf_bytes(file_bytes: bytes) -> Tuple[str, int]:
    """Extract text and page count from a text-based PDF using pypdf."""
    reader = PdfReader(io.BytesIO(file_bytes))
    page_count = len(reader.pages)
    pages_text: List[str] = []

    for idx, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        cleaned = text.strip()
        if cleaned:
            pages_text.append(f"[Page {idx}]\n{cleaned}")

    full_text = "\n\n".join(pages_text).strip()
    if not full_text or len(re.sub(r"\s+", "", full_text)) < 20:
        raise NoExtractableTextError(
            "This PDF has no extractable text (it may be a scanned or image-only PDF). "
            "Please upload a text-based PDF, a .txt file, or paste your notes directly."
        )
    return full_text, page_count


def _clean_topic_label(raw: str) -> str:
    cleaned = re.sub(r"^[\-\*\u2022\d.)\s#]+", "", raw).strip()
    cleaned = cleaned.strip(".:-–— ").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def extract_chapters_and_topics(
    text: str,
    known_topics: List[str] | None = None,
    doc_title: str = "",
) -> Dict[str, List[str]]:
    """Extract chapters, headings, and key topics from any subject's study notes."""
    chapters: List[str] = []
    topics: List[str] = []
    seen_lower: set[str] = set()

    def add_topic(candidate: str) -> None:
        c = _clean_topic_label(candidate)
        if not c or len(c) < 3 or len(c) > 85:
            return
        low = c.lower()
        if low.startswith("page ") or low.startswith("http") or low in {"overview", "introduction", "summary", "notes", "conclusion", "references"}:
            return
        if low not in seen_lower:
            seen_lower.add(low)
            topics.append(c)

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    chapter_pattern = re.compile(
        r"^(?:#{1,2}\s+|(?:chapter|module|unit|section|part|lecture|week)\s+[ivxlcdm\d]+[:.\-\s]*)(.+)$",
        re.IGNORECASE,
    )
    heading_pattern = re.compile(r"^(?:\d+(?:\.\d+)*[.)]\s+|#{2,4}\s+)([A-Za-z].{2,85})$")
    bold_pattern = re.compile(r"\*\*([A-Za-z][A-Za-z0-9\s\-\(\)\/&]{2,60})\*\*")

    for line in lines:
        if line.startswith("[Page ") and line.endswith("]"):
            continue
        if len(line) > 120:
            # Still scan bold key terms in longer paragraphs
            for bm in bold_pattern.findall(line):
                add_topic(bm)
            continue

        m_chap = chapter_pattern.match(line)
        if m_chap:
            label = line.lstrip("#").strip()
            if label not in chapters:
                chapters.append(label)
            add_topic(m_chap.group(1))
            continue

        m_head = heading_pattern.match(line)
        if m_head:
            cand = m_head.group(1).strip().rstrip(":.")
            # If heading is "Term: explanation...", take the term before colon
            if ":" in cand and len(cand.split(":", 1)[0]) <= 55:
                cand = cand.split(":", 1)[0]
            add_topic(cand)
            continue

        if line.endswith(":") and 3 <= len(line) <= 70 and not line.lower().startswith("http"):
            add_topic(line[:-1])
            continue

        # Standalone Title-Case or ALL-CAPS short line (common in PDFs without markdown)
        words = line.split()
        if 2 <= len(words) <= 8 and not line.endswith((".", "?", "!", ",")):
            alpha_words = [w for w in words if any(ch.isalpha() for ch in w)]
            if alpha_words and (
                line.isupper()
                or sum(1 for w in alpha_words if w[0].isupper()) >= max(2, len(alpha_words) - 1)
            ):
                add_topic(line)
                continue

        for bm in bold_pattern.findall(line):
            add_topic(bm)

    # Also match definition patterns "X is defined as ..." or "X: ..."
    if len(topics) < 6:
        for line in lines:
            m_def = re.match(r"^([A-Z][A-Za-z0-9\s\-\(\)]{2,45}?)\s+(?:is defined as|refers to|means|is a|are)\b", line)
            if m_def:
                add_topic(m_def.group(1))
            elif ":" in line and not line.lower().startswith("http"):
                left = line.split(":", 1)[0].strip()
                if 3 <= len(left) <= 50 and len(left.split()) <= 6:
                    add_topic(left)

    # Match known topics across the user's workspace if mentioned
    if known_topics:
        lower_text = text.lower()
        for t in known_topics:
            core = t.split("(")[0].strip()
            if len(core) > 3 and core.lower() in lower_text:
                add_topic(t)

    # Fallback: extract frequent multi-word capitalized terms or significant words if still sparse
    if len(topics) < 4:
        phrases = re.findall(r"\b([A-Z][a-zA-Z0-9\-]{2,}(?:\s+[A-Z][a-zA-Z0-9\-]{2,}){1,2})\b", text)
        counts = Counter(phrases)
        for phrase, _ in counts.most_common(10):
            add_topic(phrase)

    if not topics and doc_title:
        add_topic(doc_title)

    return {
        "chapters": chapters[:25],
        "topics": topics[:30],
    }


def sync_document_topics(
    db: Session,
    subject_id: int,
    module_name: str,
    topic_names: List[str],
) -> List[models.Topic]:
    """Ensure every topic extracted from a stored document exists in Topics for cross-app access."""
    if not subject_id or not topic_names:
        return []

    existing = {
        t.name.strip().lower(): t
        for t in db.query(models.Topic).filter(models.Topic.subject_id == subject_id).all()
    }
    synced: List[models.Topic] = []
    for raw_name in topic_names[:20]:
        clean = (raw_name or "").strip()
        if not clean or len(clean) < 3:
            continue
        key = clean.lower()
        topic = existing.get(key)
        if not topic:
            topic = models.Topic(
                subject_id=subject_id,
                module_name=module_name or "General",
                name=clean[:190],
                description=f"Extracted from study notes ({module_name or 'General'})",
                is_core_syllabus=False,
                revision_status="New",
            )
            db.add(topic)
            db.flush()
            existing[key] = topic
        synced.append(topic)
    return synced


def split_into_sections(text: str, doc_title: str, chunk_size: int = 900) -> List[Dict]:
    """Split document text into labeled sections for keyword retrieval."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    sections: List[Dict] = []
    current_heading = "Overview"
    buffer: List[str] = []
    buffer_len = 0

    heading_re = re.compile(
        r"^(?:#{1,4}\s+.+|(?:chapter|module|unit|section|part|lecture)\s+[ivxlcdm\d]+.*|\d+(?:\.\d+)*[.)]\s+.+|[A-Z][A-Za-z0-9\s\-\*\/]{2,60}:)$",
        re.IGNORECASE,
    )

    def flush():
        nonlocal buffer, buffer_len
        if buffer:
            sections.append(
                {
                    "document_title": doc_title,
                    "section": current_heading,
                    "content": "\n\n".join(buffer),
                }
            )
            buffer = []
            buffer_len = 0

    for para in paragraphs:
        first_line = para.splitlines()[0].strip()
        if len(first_line) <= 90 and heading_re.match(first_line):
            flush()
            current_heading = first_line.lstrip("#").rstrip(":").strip()

        if buffer_len + len(para) > chunk_size and buffer:
            flush()

        buffer.append(para)
        buffer_len += len(para)

    flush()
    if not sections and text.strip():
        sections.append(
            {
                "document_title": doc_title,
                "section": "Full Document",
                "content": text.strip()[:chunk_size],
            }
        )
    return sections
