"""Versatile subject suggestions and note creation presets (subject-agnostic)."""

from typing import Dict, List

SUBJECT_SUGGESTIONS: List[Dict[str, str]] = [
    {"name": "General", "color": "#4f46e5", "description": "General study notes and cross-subject topics"},
    {"name": "Computer Science", "color": "#0284c7", "description": "Algorithms, systems, databases, AI, and programming"},
    {"name": "Mathematics", "color": "#7c3aed", "description": "Calculus, linear algebra, probability, and discrete math"},
    {"name": "Physics", "color": "#0d9488", "description": "Mechanics, thermodynamics, electromagnetism, and optics"},
    {"name": "Chemistry", "color": "#ea580c", "description": "Organic, inorganic, physical, and analytical chemistry"},
    {"name": "Biology", "color": "#16a34a", "description": "Cell biology, genetics, physiology, and ecology"},
    {"name": "History", "color": "#ca8a04", "description": "World history, modern civilizations, and historical events"},
    {"name": "Economics & Business", "color": "#db2777", "description": "Microeconomics, macroeconomics, finance, and management"},
    {"name": "Literature & Humanities", "color": "#9333ea", "description": "Literature analysis, philosophy, psychology, and writing"},
]

AGENT_NOTE_STYLES: List[Dict[str, str]] = [
    {"id": "comprehensive", "label": "Comprehensive Study Notes", "desc": "Structured overview, core concepts, examples, and key takeaways"},
    {"id": "exam_prep", "label": "Exam Revision Sheet", "desc": "High-yield points, formulas/rules, comparisons, and likely exam traps"},
    {"id": "concise", "label": "Quick Summary Notes", "desc": "Short, crisp bulleted notes for fast revision"},
    {"id": "beginner", "label": "Beginner Friendly (ELI12)", "desc": "Intuitive explanations with simple everyday analogies"},
    {"id": "definitions", "label": "Key Terms & Definitions", "desc": "Structured glossary of terms, laws, and definitions"},
]
