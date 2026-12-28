"""SQLAlchemy ORM models for Study Buddy SQLite database."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "Users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), nullable=False, unique=True, index=True)
    name = Column(String(120), nullable=False, default="Student")
    email = Column(String(200), nullable=True)
    role = Column(String(20), nullable=False, default="learner")  # learner | educator
    is_active = Column(Boolean, nullable=False, default=True)
    password_hash = Column(String(255), nullable=False, default="")
    session_token = Column(String(255), nullable=True, index=True)
    session_expires_at = Column(DateTime, nullable=True)
    daily_study_goal_hours = Column(Float, nullable=False, default=2.0)
    preferred_theme = Column(String(20), nullable=False, default="light")
    gemini_api_key = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    subjects = relationship("Subject", back_populates="user", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="user", cascade="all, delete-orphan")
    notes = relationship("Note", back_populates="user", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="user", cascade="all, delete-orphan")
    quiz_results = relationship("QuizResult", back_populates="user", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", back_populates="user", cascade="all, delete-orphan")
    study_sessions = relationship("StudySession", back_populates="user", cascade="all, delete-orphan")
    study_plans = relationship("StudyPlan", back_populates="user", cascade="all, delete-orphan")
    revision_history = relationship("RevisionHistory", back_populates="user", cascade="all, delete-orphan")
    chat_messages = relationship("ChatMessage", back_populates="user", cascade="all, delete-orphan")
    teach_sessions = relationship("TeachSession", back_populates="user", cascade="all, delete-orphan")
    concept_notebooks = relationship("ConceptNotebook", back_populates="user", cascade="all, delete-orphan")
    class_quiz_rooms = relationship("ClassQuizRoom", back_populates="educator", cascade="all, delete-orphan")


class Subject(Base):
    __tablename__ = "Subjects"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_user_subject_name"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    name = Column(String(120), nullable=False)
    color = Column(String(20), nullable=False, default="#4f46e5")
    description = Column(Text, nullable=True, default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="subjects")
    documents = relationship("Document", back_populates="subject", cascade="all, delete-orphan")
    notes = relationship("Note", back_populates="subject", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="subject", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="subject", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", back_populates="subject", cascade="all, delete-orphan")
    study_sessions = relationship("StudySession", back_populates="subject", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "Documents"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="CASCADE"), nullable=False)
    module_name = Column(String(200), nullable=False, default="General")
    title = Column(String(255), nullable=False)
    filename = Column(String(255), nullable=True)
    file_type = Column(String(20), nullable=False)  # pdf, txt, paste
    file_path = Column(String(500), nullable=True)
    file_blob = Column(LargeBinary, nullable=True)
    extracted_text = Column(Text, nullable=False)
    extracted_chapters_json = Column(Text, nullable=False, default="[]")
    extracted_topics_json = Column(Text, nullable=False, default="[]")
    word_count = Column(Integer, nullable=False, default=0)
    page_count = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="documents")
    subject = relationship("Subject", back_populates="documents")
    notes = relationship("Note", back_populates="document", cascade="all, delete-orphan")
    quizzes = relationship("Quiz", back_populates="document")
    flashcards = relationship("Flashcard", back_populates="document")


class Note(Base):
    __tablename__ = "Notes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(Integer, ForeignKey("Documents.id", ondelete="CASCADE"), nullable=True)
    module_name = Column(String(200), nullable=False, default="General")
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    summary_type = Column(String(50), nullable=False, default="manual")
    is_ai_generated = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="notes")
    subject = relationship("Subject", back_populates="notes")
    document = relationship("Document", back_populates="notes")


class Topic(Base):
    __tablename__ = "Topics"

    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="CASCADE"), nullable=False)
    module_name = Column(String(200), nullable=False, default="General")
    name = Column(String(200), nullable=False, index=True)
    description = Column(Text, nullable=True, default="")
    is_core_syllabus = Column(Boolean, nullable=False, default=False)
    total_attempts = Column(Integer, nullable=False, default=0)
    correct_attempts = Column(Integer, nullable=False, default=0)
    incorrect_attempts = Column(Integer, nullable=False, default=0)
    accuracy = Column(Float, nullable=False, default=0.0)
    revision_status = Column(String(40), nullable=False, default="New")  # New, Critical, Needs Review, Mastered
    last_revised_at = Column(DateTime, nullable=True)
    next_revision_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    subject = relationship("Subject", back_populates="topics")
    questions = relationship("Question", back_populates="topic")
    flashcards = relationship("Flashcard", back_populates="topic")
    study_sessions = relationship("StudySession", back_populates="topic")
    revision_history = relationship("RevisionHistory", back_populates="topic")


class Quiz(Base):
    __tablename__ = "Quizzes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="SET NULL"), nullable=True)
    document_id = Column(Integer, ForeignKey("Documents.id", ondelete="SET NULL"), nullable=True)
    module_name = Column(String(200), nullable=True)
    topic_name = Column(String(200), nullable=True)
    title = Column(String(255), nullable=False)
    difficulty = Column(String(20), nullable=False, default="Medium")
    question_count = Column(Integer, nullable=False, default=5)
    question_types_json = Column(Text, nullable=False, default='["mcq"]')
    is_timed = Column(Boolean, nullable=False, default=False)
    time_limit_seconds = Column(Integer, nullable=False, default=0)
    focus_weak_topics = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="quizzes")
    subject = relationship("Subject", back_populates="quizzes")
    document = relationship("Document", back_populates="quizzes")
    questions = relationship("Question", back_populates="quiz", cascade="all, delete-orphan")
    results = relationship("QuizResult", back_populates="quiz", cascade="all, delete-orphan")
    class_rooms = relationship("ClassQuizRoom", back_populates="quiz", cascade="all, delete-orphan")


class Question(Base):
    __tablename__ = "Questions"

    id = Column(Integer, primary_key=True, index=True)
    quiz_id = Column(Integer, ForeignKey("Quizzes.id", ondelete="CASCADE"), nullable=False)
    topic_id = Column(Integer, ForeignKey("Topics.id", ondelete="SET NULL"), nullable=True)
    topic_name = Column(String(200), nullable=False, default="General")
    question_type = Column(String(30), nullable=False)  # mcq, true_false, short_answer, fill_blank, match_following
    difficulty = Column(String(20), nullable=False, default="Medium")
    question_text = Column(Text, nullable=False)
    options_json = Column(Text, nullable=True)
    correct_answer = Column(Text, nullable=False)
    explanation = Column(Text, nullable=False, default="")
    attempts = Column(Integer, nullable=False, default=0)
    correct_count = Column(Integer, nullable=False, default=0)
    incorrect_count = Column(Integer, nullable=False, default=0)
    interval_days = Column(Integer, nullable=False, default=1)
    last_revised_at = Column(DateTime, nullable=True)
    next_revision_at = Column(DateTime, nullable=True)

    quiz = relationship("Quiz", back_populates="questions")
    topic = relationship("Topic", back_populates="questions")


class QuizResult(Base):
    __tablename__ = "QuizResults"

    id = Column(Integer, primary_key=True, index=True)
    quiz_id = Column(Integer, ForeignKey("Quizzes.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="SET NULL"), nullable=True)
    score_percent = Column(Float, nullable=False)
    correct_answers = Column(Integer, nullable=False)
    wrong_answers = Column(Integer, nullable=False)
    total_questions = Column(Integer, nullable=False)
    answers_json = Column(Text, nullable=False)
    time_spent_seconds = Column(Integer, nullable=False, default=0)
    completed_at = Column(DateTime, nullable=False, default=utcnow)

    quiz = relationship("Quiz", back_populates="results")
    user = relationship("User", back_populates="quiz_results")


class Flashcard(Base):
    __tablename__ = "Flashcards"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(Integer, ForeignKey("Documents.id", ondelete="SET NULL"), nullable=True)
    topic_id = Column(Integer, ForeignKey("Topics.id", ondelete="SET NULL"), nullable=True)
    module_name = Column(String(200), nullable=False, default="General")
    topic_name = Column(String(200), nullable=False, default="General")
    front = Column(Text, nullable=False)
    back = Column(Text, nullable=False)
    difficulty = Column(String(20), nullable=False, default="Medium")  # Easy, Medium, Hard
    ease_rating = Column(String(20), nullable=True)  # Easy, Medium, Difficult
    is_favorite = Column(Boolean, nullable=False, default=False)
    attempts = Column(Integer, nullable=False, default=0)
    correct_count = Column(Integer, nullable=False, default=0)
    incorrect_count = Column(Integer, nullable=False, default=0)
    interval_days = Column(Integer, nullable=False, default=1)
    last_revised_at = Column(DateTime, nullable=True)
    next_revision_at = Column(DateTime, nullable=True, default=utcnow)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="flashcards")
    subject = relationship("Subject", back_populates="flashcards")
    document = relationship("Document", back_populates="flashcards")
    topic = relationship("Topic", back_populates="flashcards")


class StudySession(Base):
    __tablename__ = "StudySessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="SET NULL"), nullable=True)
    topic_id = Column(Integer, ForeignKey("Topics.id", ondelete="SET NULL"), nullable=True)
    activity_type = Column(String(50), nullable=False)  # reading, summary, quiz, flashcards, assistant, revision, study_plan, teach_me
    duration_minutes = Column(Float, nullable=False, default=15.0)
    notes = Column(Text, nullable=True, default="")
    started_at = Column(DateTime, nullable=False, default=utcnow)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="study_sessions")
    subject = relationship("Subject", back_populates="study_sessions")
    topic = relationship("Topic", back_populates="study_sessions")


class StudyPlan(Base):
    __tablename__ = "StudyPlans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    exam_date = Column(String(30), nullable=False)
    daily_hours = Column(Float, nullable=False, default=2.0)
    subjects_json = Column(Text, nullable=False)
    preferences_json = Column(Text, nullable=False, default="{}")
    tasks_json = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="study_plans")


class RevisionHistory(Base):
    __tablename__ = "RevisionHistory"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    topic_id = Column(Integer, ForeignKey("Topics.id", ondelete="SET NULL"), nullable=True)
    item_type = Column(String(30), nullable=False)  # question, flashcard, topic
    item_id = Column(Integer, nullable=False)
    rating = Column(String(30), nullable=False)  # Easy, Medium, Difficult, Correct, Incorrect
    is_correct = Column(Boolean, nullable=False, default=True)
    interval_days = Column(Integer, nullable=False, default=1)
    revised_at = Column(DateTime, nullable=False, default=utcnow)
    next_revision_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="revision_history")
    topic = relationship("Topic", back_populates="revision_history")


class ChatMessage(Base):
    __tablename__ = "ChatMessages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    session_id = Column(String(80), nullable=False, default="default", index=True)
    role = Column(String(20), nullable=False)  # user, assistant
    mode = Column(String(30), nullable=False, default="simple")  # simple, exam
    message = Column(Text, nullable=False)
    sources_json = Column(Text, nullable=False, default="[]")
    beyond_notes = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="chat_messages")


class TeachSession(Base):
    __tablename__ = "TeachSessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="SET NULL"), nullable=True)
    topic_name = Column(String(200), nullable=False)
    status = Column(String(30), nullable=False, default="explained")  # explained, evaluated
    ai_explanation = Column(Text, nullable=False)
    student_explanation = Column(Text, nullable=True)
    evaluation_json = Column(Text, nullable=False, default="{}")
    follow_up_question = Column(Text, nullable=True)
    score = Column(Float, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="teach_sessions")


class ConceptNotebook(Base):
    __tablename__ = "ConceptNotebooks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False, default=1)
    subject_id = Column(Integer, ForeignKey("Subjects.id", ondelete="SET NULL"), nullable=True)
    document_id = Column(Integer, ForeignKey("Documents.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(255), nullable=False)
    topic = Column(String(255), nullable=False)
    preferences_json = Column(Text, nullable=False, default="{}")
    sections_json = Column(Text, nullable=False, default="{}")
    refinements_json = Column(Text, nullable=False, default="[]")
    ai_provider = Column(String(40), nullable=False, default="gemini")
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="concept_notebooks")


class ClassQuizRoom(Base):
    __tablename__ = "ClassQuizRooms"

    id = Column(Integer, primary_key=True, index=True)
    educator_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False)
    quiz_id = Column(Integer, ForeignKey("Quizzes.id", ondelete="CASCADE"), nullable=False)
    join_code = Column(String(12), nullable=False, unique=True, index=True)
    title = Column(String(255), nullable=False)
    subject_name = Column(String(120), nullable=False, default="General")
    class_name = Column(String(120), nullable=False, default="")
    is_active = Column(Boolean, nullable=False, default=True)
    allow_retakes = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    educator = relationship("User", back_populates="class_quiz_rooms")
    quiz = relationship("Quiz", back_populates="class_rooms")
    submissions = relationship("ClassQuizSubmission", back_populates="room", cascade="all, delete-orphan")


class ClassQuizSubmission(Base):
    __tablename__ = "ClassQuizSubmissions"

    id = Column(Integer, primary_key=True, index=True)
    room_id = Column(Integer, ForeignKey("ClassQuizRooms.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("Users.id", ondelete="CASCADE"), nullable=False)
    student_name = Column(String(120), nullable=False)
    score_percent = Column(Float, nullable=False)
    correct_answers = Column(Integer, nullable=False)
    wrong_answers = Column(Integer, nullable=False)
    total_questions = Column(Integer, nullable=False)
    time_spent_seconds = Column(Integer, nullable=False, default=0)
    answers_json = Column(Text, nullable=False, default="[]")
    submitted_at = Column(DateTime, nullable=False, default=utcnow)

    room = relationship("ClassQuizRoom", back_populates="submissions")
