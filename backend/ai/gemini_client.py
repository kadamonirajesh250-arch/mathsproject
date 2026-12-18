"""Google Gemini API client and subject-agnostic local generators for Study Buddy."""

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import dotenv_values
from google import genai


SUMMARY_TYPE_LABELS: Dict[str, str] = {
    "one_line": "One-Line Summary",
    "short": "Short Summary",
    "detailed": "Detailed Summary",
    "eli12": "Explain Like I'm 12",
    "exam_prep": "Exam Preparation Notes",
    "definitions": "Important Definitions",
    "key_points": "Key Points",
    "important_questions": "Important Questions",
    "chapter_revision": "Chapter-Wise Revision Notes",
    "glossary": "Glossary of Technical Terms",
    "mind_map": "Concept Outline / Mind Map",
}


class GeminiService:
    """Wrapper over google-genai with smart subject-agnostic local fallback when API key is missing."""

    def __init__(self, api_key: Optional[str] = None, model_name: Optional[str] = None):
        env_path = Path(__file__).resolve().parent.parent.parent / ".env"
        env_file = dotenv_values(env_path) if env_path.exists() else {}

        env_key = (os.getenv("GEMINI_API_KEY") or env_file.get("GEMINI_API_KEY") or "").strip()
        raw_key = (api_key or env_key or "").strip()
        if raw_key.lower() in {"", "your_api_key_here", "your_actual_gemini_key", "none", "null"}:
            self.api_key = None
        else:
            self.api_key = raw_key
        self.model_name = (
            model_name
            or os.getenv("GEMINI_MODEL")
            or env_file.get("GEMINI_MODEL")
            or "gemini-2.5-flash"
        ).strip()
        self.last_error: Optional[str] = None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _client(self) -> genai.Client:
        return genai.Client(api_key=self.api_key)

    def _generate_text(self, prompt: str) -> Optional[str]:
        self.last_error = None
        if not self.is_configured:
            return None
        try:
            client = self._client()
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
            )
            text = (response.text or "").strip()
            if not text:
                self.last_error = "Gemini returned an empty response."
                return None
            return text
        except Exception as exc:
            self.last_error = str(exc).strip() or exc.__class__.__name__
            print(f"[GeminiService] API error: {self.last_error}")
            return None

    def _generate_json(self, prompt: str) -> Optional[Any]:
        text = self._generate_text(prompt)
        if not text:
            return None
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", cleaned)
            if m:
                try:
                    return json.loads(m.group(1))
                except json.JSONDecodeError:
                    return None
        return None

    def test_connection(self) -> Dict[str, Any]:
        if not self.is_configured:
            return {
                "connected": False,
                "model": self.model_name,
                "message": "No Gemini API key configured. Offline Note Mode is active.",
            }
        out = self._generate_text("Reply with exactly: OK")
        if out:
            return {"connected": True, "model": self.model_name, "message": f"Connected to {self.model_name}."}
        detail = f" ({self.last_error})" if self.last_error else ""
        return {
            "connected": False,
            "model": self.model_name,
            "message": f"Failed to reach Gemini API{detail}. Check your API key, model name, or quota.",
        }

    # ------------------------------------------------------------------
    # 0. AGENT TOPIC EXTRACTION & AGENT NOTE CREATOR
    # ------------------------------------------------------------------
    def extract_topics_from_text(self, text: str, doc_title: str = "") -> List[str]:
        """Extract concise topic labels from any subject's notes using Gemini when available."""
        if not self.is_configured or len(text.strip()) < 40:
            return []
        prompt = f"""Analyze this study document titled "{doc_title}" and list 4 to 12 distinct, concise study topic names discussed in it.
Return ONLY valid JSON:
{{"topics": ["Topic 1", "Topic 2"]}}

NOTES:
\"\"\"
{text[:12000]}
\"\"\"
"""
        data = self._generate_json(prompt)
        if isinstance(data, dict) and isinstance(data.get("topics"), list):
            cleaned = [str(t).strip() for t in data["topics"] if str(t).strip() and len(str(t).strip()) <= 85]
            return cleaned[:15]
        return []

    def generate_topic_notes(
        self,
        topic: str,
        subject_name: str = "General",
        style: str = "comprehensive",
        instructions: str = "",
    ) -> Dict[str, Any]:
        """Create structured study notes on any topic using the AI Agent."""
        style_guides = {
            "comprehensive": "Write comprehensive, well-structured study notes with an overview, numbered subtopics, clear definitions, worked examples, and key takeaways.",
            "exam_prep": "Write high-yield exam preparation notes with key definitions, formulas/rules, comparisons, common pitfalls, and sample exam questions.",
            "concise": "Write crisp, bulleted quick-revision notes highlighting only the essential concepts and facts.",
            "beginner": "Explain the topic clearly from first principles as if teaching a beginner, using simple everyday analogies and concrete examples.",
            "definitions": "Organize the notes around key terminology, core definitions, principles, and structured bullet explanations.",
        }
        style_instruction = style_guides.get(style, style_guides["comprehensive"])

        prompt = f"""You are Study Buddy's Note-Creation AI Agent.
Create accurate, student-ready study notes on the following topic so the student can save them to their Notes Library and later generate quizzes, flashcards, and Q&A from them.

Subject: {subject_name or "General"}
Topic: {topic}
Style: {style_instruction}
{f"Additional instructions from student: {instructions}" if instructions else ""}

FORMATTING RULES:
1. Start with a clear `# {topic}` heading.
2. Break the notes into 4-6 clear subtopic headings (`## 1. ...`, `## 2. ...`, etc.) so each subtopic can be automatically indexed.
3. Include clear factual statements (`Term: explanation` or `Term is ...`), examples, and a short `## Key Takeaways` section.
4. Keep every explanation accurate, clear, and readable in markdown.
"""
        ai_out = self._generate_text(prompt)
        if ai_out:
            return {"content": ai_out, "ai_provider": "gemini"}

        # Structured local fallback template when Gemini key is absent
        extra_note = f"\n- **Custom Focus:** {instructions}\n" if instructions else ""
        fallback = (
            f"# {topic}\n\n"
            f"*Subject: {subject_name or 'General'} | Generated in Offline Note Mode — add a Gemini API key in Settings for full AI-written content.*\n\n"
            f"## 1. Core Definition of {topic}\n"
            f"- {topic} is a central concept in {subject_name or 'this subject'} that explains key principles, mechanisms, and relationships within the topic.{extra_note}\n"
            f"## 2. Key Principles and Components\n"
            f"- **Fundamental Concepts:** Identify the primary definitions, laws, or building blocks of {topic}.\n"
            f"- **How It Works:** Outline the step-by-step process, formula, or framework associated with {topic}.\n\n"
            f"## 3. Examples and Applications\n"
            f"- Practical application of {topic} in real-world or exam problems.\n\n"
            f"## 4. Common Exam Questions & Key Takeaways\n"
            f"- Summarize the main formulas, rules, and comparisons for {topic}.\n"
        )
        return {
            "content": fallback,
            "ai_provider": "local-fallback",
            **({"ai_error": self.last_error} if self.last_error else {}),
        }

    # ------------------------------------------------------------------
    # 1. AI SUMMARIZER (11 formats)
    # ------------------------------------------------------------------
    def summarize_notes(
        self,
        source_text: str,
        summary_type: str,
        doc_title: str = "Study Notes",
        extra_focus: str = "",
    ) -> Dict[str, Any]:
        label = SUMMARY_TYPE_LABELS.get(summary_type, "Detailed Summary")
        clipped = source_text[:28000]

        format_instructions = {
            "one_line": "Provide a single crisp sentence capturing the core essence.",
            "short": "Provide a concise 1-2 paragraph summary (around 120-160 words).",
            "detailed": "Provide a comprehensive, well-structured summary with headings and explanations.",
            "eli12": "Explain the concepts simply as if teaching a curious 12-year-old using everyday analogies.",
            "exam_prep": "Create high-yield exam preparation notes with formulas/methods, key comparisons, and common exam pitfalls.",
            "definitions": "List the important technical terms and their clear definitions as bullet points.",
            "key_points": "Extract 8-12 concise, high-impact bullet points.",
            "important_questions": "List 8-10 likely exam questions (mix of conceptual, comparison, and analytical) with brief answer hints.",
            "chapter_revision": "Organize into chapter/section-by-section quick revision notes.",
            "glossary": "Create an alphabetical glossary of key technical terms with crisp definitions.",
            "mind_map": "Create a clean hierarchical text concept outline / mind map using indentation and tree branches (e.g., Core Topic -> Subtopic -> Key Details).",
        }.get(summary_type, "Provide a clear structured summary.")

        prompt = f"""You are Study Buddy, an expert academic AI tutor.
Analyze the following student study material titled "{doc_title}".
Task: Generate **{label}**.
Instructions: {format_instructions}
{f"Extra focus requested: {extra_focus}" if extra_focus else ""}

CRITICAL GROUNDING RULE:
1. Use the provided study material as your PRIMARY source.
2. Output two clearly separated sections using these exact markdown headings:
## Covered in Your Notes
(Content grounded strictly in the provided text)

## Beyond Your Notes (Additional Context)
(If helpful context, examples, or standard exam details are NOT present in the uploaded notes, explicitly list them here and state that they were not in the uploaded document. If everything is covered in the notes, write "All points above are covered directly in your uploaded notes.")

STUDY MATERIAL:
\"\"\"
{clipped}
\"\"\"
"""
        ai_out = self._generate_text(prompt)
        if ai_out:
            return {
                "summary_type": summary_type,
                "label": label,
                "content": ai_out,
                "ai_provider": "gemini",
            }

        return {
            "summary_type": summary_type,
            "label": label,
            "content": self._fallback_summary(clipped, summary_type, label, doc_title),
            "ai_provider": "local-fallback",
            **({"ai_error": self.last_error} if self.last_error else {}),
        }

    def _fallback_summary(self, text: str, summary_type: str, label: str, doc_title: str) -> str:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.replace("\n", " ")) if len(s.strip()) > 25]
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        headings = [l.lstrip("#").strip() for l in lines if l.startswith("#") or l.endswith(":")][:10]
        terms = re.findall(r"\b([A-Z][A-Za-z0-9\*\-]{2,}(?:\s+[A-Z][A-Za-z0-9\*\-]{2,}){0,2})\b", text)
        unique_terms = []
        for t in terms:
            if t not in unique_terms and len(t) > 3:
                unique_terms.append(t)

        body = ""
        if summary_type == "one_line":
            body = sentences[0] if sentences else text[:180]
        elif summary_type == "short":
            body = " ".join(sentences[:4]) if sentences else text[:500]
        elif summary_type == "eli12":
            core = " ".join(sentences[:4]) if sentences else text[:400]
            body = (
                f"Think of **{doc_title}** like solving a puzzle step by step:\n\n"
                f"- In simple words: {core}\n"
                f"- Key ideas to remember: {', '.join(unique_terms[:6]) or 'the main concepts in your notes'}."
            )
        elif summary_type in {"definitions", "glossary"}:
            defs = [s for s in sentences if " is " in s.lower() or " refers to " in s.lower() or ":" in s][:10]
            if not defs:
                defs = sentences[:6]
            body = "\n".join(f"- {d}" for d in defs)
        elif summary_type == "important_questions":
            qs = [f"- Explain **{t}** based on {doc_title} and give an example." for t in (unique_terms[:6] or ["the main topic"])]
            body = "\n".join(qs)
        elif summary_type == "mind_map":
            branches = headings or unique_terms[:6] or ["Core Concepts"]
            tree = [f"- **{doc_title}**"]
            for b in branches[:8]:
                tree.append(f"  - {b}")
            body = "\n".join(tree)
        else:
            pts = sentences[:8] if sentences else lines[:8]
            body = "\n".join(f"- {p}" for p in pts)

        return (
            f"## Covered in Your Notes\n"
            f"*(Generated in Offline Note-Extraction Mode — add a Gemini API key in Settings or `.env` for full AI synthesis)*\n\n"
            f"### {label}: {doc_title}\n{body}\n\n"
            f"## Beyond Your Notes (Additional Context)\n"
            f"No external knowledge was added in Offline Note-Extraction Mode; all points above come directly from your stored notes."
        )

    # ------------------------------------------------------------------
    # 2. ASK STUDY BUDDY CHATBOT
    # ------------------------------------------------------------------
    def answer_question(
        self,
        question: str,
        retrieved_sections: List[Dict],
        mode: str = "simple",
        history: List[Dict] | None = None,
    ) -> Dict[str, Any]:
        mode_desc = (
            "Simple Explanation Mode: clear, friendly, intuitive explanation with an easy analogy or step-by-step example."
            if mode == "simple"
            else "Exam-Answer Mode: crisp, structured, academic answer with formal definition, steps/mechanisms, properties, and exam-ready bullet points."
        )

        notes_found = len(retrieved_sections) > 0
        context_block = ""
        if notes_found:
            parts = []
            for idx, sec in enumerate(retrieved_sections, start=1):
                parts.append(
                    f"[Source {idx}] Document: {sec['document_title']} | Section: {sec['section']}\n{sec['content']}"
                )
            context_block = "\n\n---\n\n".join(parts)

        history_text = ""
        if history:
            recent = history[-6:]
            history_text = "\n".join(f"{h['role'].upper()}: {h['message']}" for h in recent)

        prompt = f"""You are Study Buddy, a helpful academic AI study assistant across all subjects.
Answer mode: {mode_desc}

RECENT CONVERSATION:
{history_text or "(None)"}

RETRIEVED STUDY NOTES:
{context_block if notes_found else "(No matching sections were found in the student's stored notes.)"}

STUDENT QUESTION:
{question}

STRICT GROUNDING INSTRUCTIONS:
1. If RETRIEVED STUDY NOTES contain relevant material, answer primarily using those notes and cite the document/section names naturally.
2. If the retrieved notes only partially cover the question or do NOT cover it at all, you MUST explicitly state:
   "Note: This specific detail/topic was not found in your uploaded notes. Here is additional general AI knowledge:"
   before offering general knowledge.
3. Keep formatting clean with markdown headings or bullet points.
"""
        ai_out = self._generate_text(prompt)
        if ai_out:
            beyond = (not notes_found) or ("not found in your uploaded notes" in ai_out.lower()) or ("additional general" in ai_out.lower())
            return {
                "answer": ai_out,
                "beyond_notes": beyond,
                "ai_provider": "gemini",
            }

        if notes_found:
            snippets = "\n\n".join(
                f"**From `{s['document_title']}` — {s['section']}:**\n{s['content'][:450]}"
                for s in retrieved_sections[:2]
            )
            prefix = (
                "Here is a simple explanation directly from your stored notes:"
                if mode == "simple"
                else "Here is an exam-oriented excerpt directly from your stored notes:"
            )
            return {
                "answer": f"{prefix}\n\n{snippets}\n\n*(Connect a Gemini API key in Settings for conversational AI synthesis.)*",
                "beyond_notes": False,
                "ai_provider": "local-fallback",
                **({"ai_error": self.last_error} if self.last_error else {}),
            }

        return {
            "answer": (
                "**Note: This topic was not found in your stored notes.**\n\n"
                "You can upload, paste, or create notes with the AI Agent in **Notes & AI Studio**, "
                "or connect your **Gemini API key** in Settings so I can provide full general knowledge explanations."
            ),
            "beyond_notes": True,
            "ai_provider": "local-fallback",
            **({"ai_error": self.last_error} if self.last_error else {}),
        }

    # ------------------------------------------------------------------
    # 3. QUIZ GENERATOR (Multi-document, Multi-topic, Any Subject)
    # ------------------------------------------------------------------
    def generate_quiz(
        self,
        source_text: str,
        subject_name: str,
        module_name: str,
        topic_name: str,
        difficulty: str,
        count: int,
        question_types: List[str],
        weak_topics: List[str] | None = None,
        selected_doc_titles: List[str] | None = None,
        selected_topics: List[str] | None = None,
    ) -> Dict[str, Any]:
        weak_str = ", ".join(weak_topics or [])
        docs_str = ", ".join(selected_doc_titles or [])
        topics_list = [t for t in (selected_topics or []) if t] or ([topic_name] if topic_name else [])
        topics_str = ", ".join(topics_list)
        types_str = ", ".join(question_types)
        clipped = source_text[:28000] if source_text else ""

        prompt = f"""Generate a {count}-question educational quiz for a student studying {subject_name or "General Studies"}.
{f"Selected Notes Documents: {docs_str}" if docs_str else ""}
{f"Selected Topics from Notes: {topics_str}" if topics_str else "Topic focus: All topics covered in the selected notes"}
Difficulty: {difficulty}
Allowed question types: {types_str}
{f"Prioritize these weak topics: {weak_str}" if weak_str else ""}

STUDY NOTES CONTEXT:
\"\"\"
{clipped or f"(No uploaded notes supplied; generate standard academic questions on {topics_str or subject_name}.)"}
\"\"\"

CRITICAL INSTRUCTIONS:
1. Base every question directly on the concepts and topics present in the STUDY NOTES CONTEXT above.
2. Distribute questions across the selected documents and selected topics when multiple are provided.
3. Tag each question's `topic_name` with the matching topic from the selected topics/notes.

Return ONLY valid JSON with this exact schema:
{{
  "questions": [
    {{
      "question_type": "mcq" | "true_false" | "short_answer" | "fill_blank" | "match_following",
      "topic_name": "string",
      "difficulty": "{difficulty}",
      "question_text": "string",
      "options": ["A", "B", "C", "D"] or ["True", "False"] or {{"left": ["term1", "term2", "term3"], "right": ["def1", "def2", "def3"]}} or [],
      "correct_answer": "exact option string, or short answer string, or JSON object mapping each left item to its right match for match_following",
      "explanation": "clear 1-2 sentence explanation referencing the notes"
    }}
  ]
}}
"""
        data = self._generate_json(prompt)
        if isinstance(data, dict) and isinstance(data.get("questions"), list) and data["questions"]:
            return {"questions": data["questions"][:count], "ai_provider": "gemini"}

        return {
            "questions": self._fallback_quiz(
                topics_list or [topic_name or module_name or subject_name or "General"],
                difficulty,
                count,
                question_types,
                source_text,
            ),
            "ai_provider": "local-fallback",
            **({"ai_error": self.last_error} if self.last_error else {}),
        }

    def _extract_facts_from_notes(self, source_text: str) -> Tuple[List[Tuple[str, str, str]], List[str]]:
        """Parse (topic_hint, term, definition_or_sentence) tuples and candidate sentences from notes."""
        facts: List[Tuple[str, str, str]] = []
        current_topic = "General"
        cleaned_text = re.sub(r"\[Page\s+\d+\]", "", source_text or "")

        for raw_line in cleaned_text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#") or (len(line) < 75 and line.endswith(":") and not line.lower().startswith("http")):
                heading = line.lstrip("#").rstrip(":").strip()
                if heading and len(heading) > 2:
                    current_topic = heading
                continue

            # Check "1. Term: explanation..." or "- **Term**: explanation..." or "Term: explanation..."
            clean_line = re.sub(r"^[\-\*\u2022\d.)\s]+", "", line).replace("**", "").strip()
            if ":" in clean_line:
                left, right = clean_line.split(":", 1)
                left_c = left.strip()
                right_c = right.strip()
                if 2 <= len(left_c) <= 60 and len(right_c) >= 20:
                    facts.append((current_topic, left_c, right_c))
                    continue

            # Split line into sentences
            for sent in re.split(r"(?<=[.!?])\s+", clean_line):
                sent = sent.strip()
                if len(sent) < 25:
                    continue
                m_is = re.match(r"^([A-Za-z0-9\-\*\s\(\)]{3,45}?)\s+(?:is|are|refers to|means|measures|converts|uses|evaluates|combines)\s+(.+)$", sent)
                if m_is:
                    facts.append((current_topic, m_is.group(1).strip(), sent))
                else:
                    facts.append((current_topic, current_topic, sent))

        # Collect distinct terms/phrases for distractors
        terms_pool: List[str] = []
        for _, term, _ in facts:
            if term and term != "General" and term not in terms_pool and len(term) <= 50:
                terms_pool.append(term)
        for cap in re.findall(r"\b([A-Z][a-zA-Z0-9\-\*]{2,}(?:\s+[A-Z][a-zA-Z0-9\-\*]{2,}){0,2})\b", cleaned_text):
            if cap not in terms_pool and len(cap) > 3:
                terms_pool.append(cap)

        return facts, terms_pool

    def _fallback_quiz(
        self,
        selected_topics: List[str],
        difficulty: str,
        count: int,
        question_types: List[str],
        source_text: str,
    ) -> List[Dict[str, Any]]:
        """Generate subject-agnostic quiz questions directly from the provided study notes."""
        allowed = list(question_types or ["mcq"])
        facts, terms_pool = self._extract_facts_from_notes(source_text or "")

        # Prioritize facts matching selected_topics
        topic_keywords = [t.lower().strip() for t in selected_topics if t and t.lower() != "general"]
        if topic_keywords and facts:
            matching: List[Tuple[str, str, str]] = []
            others: List[Tuple[str, str, str]] = []
            for f in facts:
                hay = f"{f[0]} {f[1]} {f[2]}".lower()
                if any(kw in hay or any(w in hay for w in kw.split() if len(w) > 3) for kw in topic_keywords):
                    matching.append(f)
                else:
                    others.append(f)
            facts = matching + others

        def pick_topic(fact_topic: str, idx: int) -> str:
            if selected_topics:
                for st in selected_topics:
                    if st.lower() in fact_topic.lower() or fact_topic.lower() in st.lower():
                        return st
                return selected_topics[idx % len(selected_topics)]
            return fact_topic if fact_topic != "General" else "Notes Concept"

        questions: List[Dict[str, Any]] = []

        if not facts:
            # Minimal fallback if notes had no extractable sentences
            for i in range(count):
                t_lbl = selected_topics[i % len(selected_topics)] if selected_topics else "Study Notes"
                questions.append(
                    {
                        "question_type": "short_answer",
                        "topic_name": t_lbl,
                        "difficulty": difficulty,
                        "question_text": f"Summarize the key concept and purpose of {t_lbl} based on your notes.",
                        "options": [],
                        "correct_answer": t_lbl,
                        "explanation": f"Review your stored notes on {t_lbl}.",
                    }
                )
            return questions[:count]

        def make_mcq(idx: int, fact: Tuple[str, str, str]) -> Dict[str, Any]:
            f_topic, term, detail = fact
            t_name = pick_topic(f_topic, idx)
            # If we have a clear term and explanation, ask which concept matches the description
            if term != "General" and term.lower() not in detail.lower()[:len(term) + 3]:
                correct = term
                distractors = [t for t in terms_pool if t.lower() != correct.lower()][:3]
                while len(distractors) < 3:
                    distractors.append(f"Unrelated Concept {len(distractors) + 1}")
                opts = [correct] + distractors[:3]
                # Deterministic rotation so correct isn't always option A
                shift = idx % len(opts)
                opts = opts[shift:] + opts[:shift]
                return {
                    "question_type": "mcq",
                    "topic_name": t_name,
                    "difficulty": difficulty,
                    "question_text": f"Which concept from your notes matches this description: \"{detail[:180]}\"?",
                    "options": opts,
                    "correct_answer": correct,
                    "explanation": f"From your notes on {t_name}: {term} — {detail[:180]}",
                }
            # Otherwise blank a significant word and turn into MCQ
            words = [w.strip(".,;:()[]{}") for w in detail.split() if len(w.strip(".,;:()[]{}")) >= 5 and w.strip(".,;:()[]{}").isalpha()]
            target = words[min(1, len(words) - 1)] if words else term
            blanked = detail.replace(target, "______", 1) if target in detail else f"Which key idea relates to: {detail[:150]}"
            distractors = [t for t in terms_pool if t.lower() != target.lower()][:3]
            while len(distractors) < 3:
                distractors.append(f"Alternative {len(distractors) + 1}")
            opts = [target] + distractors[:3]
            shift = idx % len(opts)
            opts = opts[shift:] + opts[:shift]
            return {
                "question_type": "mcq",
                "topic_name": t_name,
                "difficulty": difficulty,
                "question_text": f"Complete the statement from your notes: {blanked[:200]}",
                "options": opts,
                "correct_answer": target,
                "explanation": f"From your notes: {detail[:200]}",
            }

        def make_true_false(idx: int, fact: Tuple[str, str, str]) -> Dict[str, Any]:
            f_topic, term, detail = fact
            t_name = pick_topic(f_topic, idx)
            make_false = (idx % 2 == 1)
            stmt = detail if len(detail) < 200 else detail[:197] + "..."
            if term != "General" and not stmt.lower().startswith(term.lower()):
                stmt = f"{term}: {stmt}"
            if make_false:
                if " is " in stmt:
                    stmt = stmt.replace(" is ", " is never ", 1)
                elif " are " in stmt:
                    stmt = stmt.replace(" are ", " are never ", 1)
                elif " can " in stmt:
                    stmt = stmt.replace(" can ", " cannot ", 1)
                else:
                    stmt = f"According to your notes, the following statement is false: {stmt}"
            return {
                "question_type": "true_false",
                "topic_name": t_name,
                "difficulty": difficulty,
                "question_text": f"True or False: {stmt}",
                "options": ["True", "False"],
                "correct_answer": "False" if make_false else "True",
                "explanation": f"From your notes: {term}: {detail[:180]}",
            }

        def make_fill_blank(idx: int, fact: Tuple[str, str, str]) -> Dict[str, Any]:
            f_topic, term, detail = fact
            t_name = pick_topic(f_topic, idx)
            full_stmt = f"{term}: {detail}" if (term != "General" and term.lower() not in detail.lower()) else detail
            candidates = [w.strip(".,;:()[]{}") for w in full_stmt.split() if len(w.strip(".,;:()[]{}")) >= 5 and w.strip(".,;:()[]{}").isalpha()]
            target = term if (term != "General" and " " not in term and term in full_stmt) else (candidates[0] if candidates else term)
            blanked = full_stmt.replace(target, "______", 1) if target and target in full_stmt else f"______ relates to: {detail[:140]}"
            return {
                "question_type": "fill_blank",
                "topic_name": t_name,
                "difficulty": difficulty,
                "question_text": blanked[:220],
                "options": [],
                "correct_answer": target,
                "explanation": f"From your notes: {full_stmt[:200]}",
            }

        def make_short_answer(idx: int, fact: Tuple[str, str, str]) -> Dict[str, Any]:
            f_topic, term, detail = fact
            t_name = pick_topic(f_topic, idx)
            prompt_term = term if term != "General" else t_name
            return {
                "question_type": "short_answer",
                "topic_name": t_name,
                "difficulty": difficulty,
                "question_text": f"Briefly explain '{prompt_term}' based on your study notes.",
                "options": [],
                "correct_answer": detail[:200],
                "explanation": f"From your notes: {detail[:200]}",
            }

        def make_match(idx: int) -> Dict[str, Any]:
            pair_facts = [f for f in facts if f[1] != "General"]
            unique_pairs: List[Tuple[str, str]] = []
            seen_l: set[str] = set()
            for _, term, detail in pair_facts:
                if term.lower() not in seen_l:
                    seen_l.add(term.lower())
                    short_def = detail[:95] + ("..." if len(detail) > 95 else "")
                    unique_pairs.append((term, short_def))
                if len(unique_pairs) >= 4:
                    break
            if len(unique_pairs) < 2:
                return make_mcq(idx, facts[idx % len(facts)])
            left = [p[0] for p in unique_pairs]
            right = [p[1] for p in unique_pairs]
            # Rotate right-hand options so they are not trivially aligned 1-to-1
            right_rotated = right[1:] + right[:1] if len(right) > 1 else right
            mapping = {p[0]: p[1] for p in unique_pairs}
            return {
                "question_type": "match_following",
                "topic_name": pick_topic(facts[0][0], idx),
                "difficulty": difficulty,
                "question_text": "Match each concept from your selected notes with its explanation.",
                "options": {"left": left, "right": right_rotated},
                "correct_answer": mapping,
                "explanation": "Matched directly from definitions and descriptions in your stored notes.",
            }

        for i in range(count):
            q_type = allowed[i % len(allowed)]
            fact = facts[i % len(facts)]
            if q_type == "mcq":
                questions.append(make_mcq(i, fact))
            elif q_type == "true_false":
                questions.append(make_true_false(i, fact))
            elif q_type == "fill_blank":
                questions.append(make_fill_blank(i, fact))
            elif q_type == "short_answer":
                questions.append(make_short_answer(i, fact))
            elif q_type == "match_following":
                questions.append(make_match(i))
            else:
                questions.append(make_mcq(i, fact))

        return questions[:count]

    # ------------------------------------------------------------------
    # 4. FLASHCARDS GENERATOR
    # ------------------------------------------------------------------
    def generate_flashcards(
        self,
        source_text: str,
        topic_name: str,
        module_name: str = "General",
        count: int = 8,
    ) -> Dict[str, Any]:
        clipped = source_text[:20000] if source_text else ""
        prompt = f"""Create {count} study flashcards for the topic "{topic_name}" (Subject/Category: {module_name or "General"}).
Use the provided study material as primary source.
Return ONLY valid JSON:
{{
  "flashcards": [
    {{
      "front": "Clear question or concept prompt",
      "back": "Concise accurate answer",
      "topic_name": "{topic_name}",
      "difficulty": "Easy" | "Medium" | "Hard"
    }}
  ]
}}

STUDY MATERIAL:
\"\"\"
{clipped or "(No uploaded notes provided; generate high-quality academic flashcards for this topic.)"}
\"\"\"
"""
        data = self._generate_json(prompt)
        if isinstance(data, dict) and isinstance(data.get("flashcards"), list) and data["flashcards"]:
            return {"flashcards": data["flashcards"][:count], "ai_provider": "gemini"}

        cards = []
        if clipped:
            facts, _ = self._extract_facts_from_notes(clipped)
            for i, (_, term, detail) in enumerate(facts[:count]):
                front = f"What is {term}?" if term != "General" else f"Key concept #{i + 1} in {topic_name}: What does this explain?"
                cards.append(
                    {
                        "front": front,
                        "back": detail[:260],
                        "topic_name": topic_name or term,
                        "difficulty": ["Easy", "Medium", "Hard"][i % 3],
                    }
                )
        if not cards:
            cards = [
                {
                    "front": f"What is the core definition of {topic_name}?",
                    "back": f"{topic_name} is a key topic in {module_name or 'your study notes'}.",
                    "topic_name": topic_name,
                    "difficulty": "Easy",
                },
                {
                    "front": f"When or how is {topic_name} applied?",
                    "back": f"Apply {topic_name} when solving problems in {module_name or 'this subject'}; add detailed notes for richer cards.",
                    "topic_name": topic_name,
                    "difficulty": "Medium",
                },
            ]
        return {
            "flashcards": cards[:count],
            "ai_provider": "local-fallback",
            **({"ai_error": self.last_error} if self.last_error else {}),
        }

    # ------------------------------------------------------------------
    # 5. TEACH ME MODE
    # ------------------------------------------------------------------
    def teach_me_explain(self, topic_name: str, notes_context: str = "") -> Dict[str, Any]:
        prompt = f"""You are Study Buddy in Teach Me Mode.
1. Explain the concept "{topic_name}" clearly and intuitively in 2-3 short paragraphs (using the notes context below if available).
2. End by asking the student to explain the concept back to you in their own words.

NOTES CONTEXT:
{notes_context[:8000] if notes_context else "(Use clear standard academic explanation for this topic.)"}
"""
        ai_out = self._generate_text(prompt)
        if ai_out:
            return {"explanation": ai_out, "ai_provider": "gemini"}

        snippet = notes_context[:500] if notes_context else f"{topic_name} is a foundational study topic in your workspace."
        return {
            "explanation": (
                f"### Let's learn: {topic_name}\n\n"
                f"{snippet}\n\n"
                f"**Your turn!** Explain **{topic_name}** in your own words as if teaching a classmate."
            ),
            "ai_provider": "local-fallback",
            **({"ai_error": self.last_error} if self.last_error else {}),
        }

    def teach_me_evaluate(
        self,
        topic_name: str,
        ai_explanation: str,
        student_explanation: str,
    ) -> Dict[str, Any]:
        prompt = f"""You are Study Buddy evaluating a student's understanding in Teach Me Mode.
Topic: {topic_name}
Original explanation taught: {ai_explanation}
Student's explanation in their own words: {student_explanation}

Return ONLY valid JSON:
{{
  "score": 0 to 100 number,
  "strengths": ["what the student got right"],
  "missing_concepts": ["important concepts they missed or got slightly wrong"],
  "feedback": "constructive, encouraging 2-3 sentence feedback",
  "follow_up_question": "one targeted follow-up question to deepen understanding"
}}
"""
        data = self._generate_json(prompt)
        if isinstance(data, dict) and "feedback" in data:
            return {**data, "ai_provider": "gemini"}

        words = set(re.findall(r"[a-z0-9]{4,}", student_explanation.lower()))
        ref_words = set(re.findall(r"[a-z0-9]{4,}", ai_explanation.lower()))
        overlap = len(words & ref_words)
        score = min(95, max(35, 35 + overlap * 8 + min(25, len(student_explanation) // 8)))
        return {
            "score": score,
            "strengths": ["You made a solid effort explaining the core idea in your own words."],
            "missing_concepts": [
                "Try including specific mechanics, properties, definitions, or a concrete example."
            ],
            "feedback": (
                f"Good explanation of {topic_name}! You covered several relevant terms. "
                "To make your answer exam-ready, include how it works step by step and one practical example."
            ),
            "follow_up_question": f"Can you give one concrete example or edge case where {topic_name} is especially important?",
            "ai_provider": "local-fallback",
            **({"ai_error": self.last_error} if self.last_error else {}),
        }

    # ------------------------------------------------------------------
    # 6. WEEKLY INSIGHT
    # ------------------------------------------------------------------
    def generate_weekly_insight(self, stats_summary: str) -> Dict[str, Any]:
        prompt = f"""You are an AI academic coach. Based on this student's learning metrics, write a concise 2-3 sentence personalized weekly insight highlighting strengths, specific weak topics needing revision, and one actionable next step.
Metrics:
{stats_summary}
"""
        ai_out = self._generate_text(prompt)
        if ai_out:
            return {"insight": ai_out, "ai_provider": "gemini"}
        return {"insight": "", "ai_provider": "local-fallback"}
