"""Keyword and section-based retrieval over uploaded student documents and notes."""

import math
import re
from collections import Counter
from typing import Dict, List

from .. import models
from .pdf_service import split_into_sections

STOPWORDS = {
    "the", "is", "are", "was", "were", "a", "an", "and", "or", "of", "in", "to",
    "for", "on", "with", "as", "by", "at", "from", "that", "this", "it", "be",
    "what", "explain", "describe", "define", "compare", "between", "how", "why",
    "when", "which", "who", "can", "you", "me", "about", "example", "give",
}


def tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-z0-9\*\-]+", text.lower())
    return [w for w in words if len(w) > 1 and w not in STOPWORDS]


def retrieve_relevant_sections(
    query: str,
    documents: List[models.Document],
    top_k: int = 4,
) -> List[Dict]:
    """Score document sections against query using TF-IDF-style keyword overlap + phrase bonus."""
    query_tokens = tokenize(query)
    if not query_tokens or not documents:
        return []

    all_sections: List[Dict] = []
    for doc in documents:
        for sec in split_into_sections(doc.extracted_text, doc.title):
            sec["document_id"] = doc.id
            sec["module_name"] = doc.module_name
            all_sections.append(sec)

    if not all_sections:
        return []

    # Compute document frequency across sections
    df: Counter = Counter()
    section_tokens_list: List[Counter] = []
    for sec in all_sections:
        toks = tokenize(f"{sec['section']} {sec['content']}")
        counts = Counter(toks)
        section_tokens_list.append(counts)
        for t in counts.keys():
            df[t] += 1

    num_sections = len(all_sections)
    clean_query = query.lower().strip("?.! ")
    scored: List[Dict] = []

    for sec, counts in zip(all_sections, section_tokens_list):
        if not counts:
            continue
        score = 0.0
        matched_terms = []
        heading_lower = sec["section"].lower()
        content_lower = sec["content"].lower()

        for qt in set(query_tokens):
            tf = counts.get(qt, 0)
            if tf > 0:
                idf = math.log(1 + (num_sections / (1 + df[qt])))
                score += (1 + math.log(1 + tf)) * idf
                matched_terms.append(qt)
                if qt in heading_lower:
                    score += 1.5

        # Phrase match bonus
        for phrase in re.findall(r"[a-z0-9\*]+(?:\s+[a-z0-9\*]+){1,2}", clean_query):
            if len(phrase) > 5 and (phrase in content_lower or phrase in heading_lower):
                score += 3.0

        # Require meaningful overlap
        if score > 0.4 and matched_terms:
            scored.append(
                {
                    "document_id": sec["document_id"],
                    "document_title": sec["document_title"],
                    "module_name": sec["module_name"],
                    "section": sec["section"],
                    "content": sec["content"],
                    "score": round(score, 3),
                    "matched_terms": matched_terms,
                }
            )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]
