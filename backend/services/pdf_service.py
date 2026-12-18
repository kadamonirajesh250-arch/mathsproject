"""PDF, TXT, and note text extraction, filename sanitization, and topic parsing."""

import io
import re
import textwrap
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple
from pypdf import PdfReader
from sqlalchemy.orm import Session

from .. import models


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and unsafe characters from uploaded filenames."""
    base = Path(filename or "uploaded_notes").name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip(" .")
    return (cleaned or "uploaded_notes")[:120]


def safe_upload_path(uploads_dir: Path, prefix: str, filename: str) -> Path:
    """Build a safe path inside uploads_dir and verify it cannot escape the directory."""
    safe_name = sanitize_filename(filename)
    candidate = (uploads_dir / f"{prefix}_{safe_name}").resolve()
    root = uploads_dir.resolve()
    if not str(candidate).startswith(str(root)):
        raise ValueError("Invalid upload path.")
    return candidate


def safe_content_disposition_filename(name: str) -> str:
    """Sanitize filename for Content-Disposition HTTP response headers."""
    cleaned = re.sub(r'[\r\n"\\/;]+', "_", (name or "document")).strip()
    return (cleaned or "document")[:120]


def _pdf_escape(text: str) -> str:
    ascii_text = (
        text.replace("–", "-")
        .replace("—", "-")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
        .replace("•", "-")
        .replace("→", "->")
        .replace("≤", "<=")
        .replace("≥", ">=")
    )
    ascii_text = ascii_text.encode("latin-1", "replace").decode("latin-1")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_text_pdf_bytes(title: str, sections: List[Tuple[str, List[str]]]) -> bytes:
    """Build a valid multi-page text-based PDF 1.4 document extractable by pypdf."""
    styled_lines: List[Tuple[bool, str]] = [(True, title), (False, "")]
    for heading, paragraphs in sections:
        styled_lines.append((True, heading))
        for para in paragraphs:
            wrapped = textwrap.wrap(para, width=84) or [""]
            for w in wrapped:
                styled_lines.append((False, w))
            styled_lines.append((False, ""))

    pages_lines: List[List[Tuple[bool, str]]] = []
    current_page: List[Tuple[bool, str]] = []
    y = 740
    for is_heading, line in styled_lines:
        step = 18 if is_heading else 14
        if y - step < 55:
            pages_lines.append(current_page)
            current_page = []
            y = 740
        current_page.append((is_heading, line))
        y -= step
    if current_page:
        pages_lines.append(current_page)

    num_pages = len(pages_lines)
    objects: Dict[int, bytes] = {}
    page_ids: List[int] = []

    next_id = 5
    for page_items in pages_lines:
        page_obj_id = next_id
        content_obj_id = next_id + 1
        next_id += 2
        page_ids.append(page_obj_id)

        stream_cmds = ["BT"]
        cur_y = 740
        for is_heading, line in page_items:
            if line:
                font = "/F2" if is_heading else "/F1"
                size = 13 if is_heading else 10.5
                stream_cmds.append(f"{font} {size} Tf")
                stream_cmds.append(f"1 0 0 1 54 {cur_y} Tm ({_pdf_escape(line)}) Tj")
            cur_y -= 18 if is_heading else 14
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        objects[content_obj_id] = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream"
        )
        objects[page_obj_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_obj_id} 0 R >>"
        ).encode("latin-1")

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[2] = f"<< /Type /Pages /Kids [{kids_str}] /Count {num_pages} >>".encode("latin-1")
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    objects[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"

    buf = bytearray(b"%PDF-1.4\n")
    offsets: Dict[int, int] = {}
    total_objs = 4 + 2 * num_pages
    for obj_id in range(1, total_objs + 1):
        offsets[obj_id] = len(buf)
        buf.extend(f"{obj_id} 0 obj\n".encode("latin-1"))
        buf.extend(objects[obj_id])
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {total_objs + 1}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for obj_id in range(1, total_objs + 1):
        buf.extend(f"{offsets[obj_id]:010d} 00000 n \n".encode("latin-1"))

    buf.extend(
        f"trailer\n<< /Size {total_objs + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(buf)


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
