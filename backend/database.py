"""Database configuration and session management for Study Buddy."""

from pathlib import Path
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
RUNTIME_DIR = Path("/tmp/study-buddy") if IS_VERCEL else BASE_DIR
DATA_DIR = RUNTIME_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
SAMPLES_DIR = DATA_DIR / "samples"
EXPORTS_DIR = RUNTIME_DIR / "exports"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_DB_PATH = DATA_DIR / "study_buddy.db"
DATABASE_URL = (
    os.getenv("DATABASE_URL")
    or os.getenv("POSTGRES_URL")
    or os.getenv("POSTGRES_PRISMA_URL")
    or ""
).strip()
if not DATABASE_URL or (IS_VERCEL and DATABASE_URL.startswith("sqlite:///./")):
    DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

# Ensure relative sqlite paths resolve under RUNTIME_DIR
if DATABASE_URL.startswith("sqlite:///./"):
    rel_path = DATABASE_URL.replace("sqlite:///./", "", 1)
    abs_path = (RUNTIME_DIR / rel_path).resolve()
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    DATABASE_URL = f"sqlite:///{abs_path.as_posix()}"
elif DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://") and "+" not in DATABASE_URL.split("://", 1)[0]:
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

IS_SQLITE = DATABASE_URL.startswith("sqlite")
IS_PERSISTENT_DB = not (IS_VERCEL and IS_SQLITE)
engine_kwargs = {"echo": False}
if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
else:
    engine_kwargs["pool_pre_ping"] = True

engine = create_engine(DATABASE_URL, **engine_kwargs)


if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=15000")
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
        except Exception:
            pass
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables, run safe migrations, and ensure default subjects exist."""
    from . import models  # noqa: F401
    from .services.auth_service import ensure_default_subject, hash_password
    from .services.sample_data_service import seed_sample_cohort_for_admin

    Base.metadata.create_all(bind=engine)
    # Safe migrations for existing SQLite databases
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(Users)")).fetchall()}
            if "role" not in cols:
                conn.execute(text("ALTER TABLE Users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'student'"))
            if "is_active" not in cols:
                conn.execute(text("ALTER TABLE Users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))
            if "session_expires_at" not in cols:
                conn.execute(text("ALTER TABLE Users ADD COLUMN session_expires_at DATETIME"))
            doc_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(Documents)")).fetchall()}
            if "file_blob" not in doc_cols:
                conn.execute(text("ALTER TABLE Documents ADD COLUMN file_blob BLOB"))

    db = SessionLocal()
    try:
        # Normalize legacy learner/educator roles to 'student' while preserving 'admin'
        db.query(models.User).filter(models.User.role.in_(["learner", "educator"])).update(
            {"role": "student"}, synchronize_session=False
        )

        # Ensure default Admin account exists (password can be overridden via DEFAULT_ADMIN_PASSWORD)
        admin_user = db.query(models.User).filter(models.User.username == "admin").first()
        if not admin_user:
            admin_pw = os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123")
            admin_user = models.User(
                username="admin",
                name="StudyBuddy Admin",
                email="admin@studybuddy.local",
                role="admin",
                is_active=True,
                password_hash=hash_password(admin_pw),
                daily_study_goal_hours=2.0,
                preferred_theme="light",
            )
            db.add(admin_user)
        elif admin_user.role != "admin":
            admin_user.role = "admin"

        # Remove legacy 10-module auto-seeded sample documents & core-syllabus AI topics
        samples_prefix = str(SAMPLES_DIR.resolve())
        legacy_docs = [
            d for d in db.query(models.Document).all()
            if d.file_path and str(Path(d.file_path).resolve()).startswith(samples_prefix)
        ]
        for ld in legacy_docs:
            db.delete(ld)

        db.query(models.Topic).filter(
            models.Topic.is_core_syllabus == True,  # noqa: E712
        ).delete(synchronize_session=False)

        for subj in db.query(models.Subject).filter(models.Subject.name == "Artificial Intelligence").all():
            has_docs = db.query(models.Document.id).filter(models.Document.subject_id == subj.id).first()
            has_topics = db.query(models.Topic.id).filter(models.Topic.subject_id == subj.id).first()
            if not has_docs and not has_topics:
                has_general = (
                    db.query(models.Subject.id)
                    .filter(models.Subject.user_id == subj.user_id, models.Subject.name == "General")
                    .first()
                )
                if not has_general:
                    subj.name = "General"
                    subj.description = "General study workspace for notes, PDFs, and topics across any subject."
                else:
                    db.delete(subj)
        db.commit()

        if db.query(models.User).filter(models.User.role != "admin").count() == 0:
            seed_sample_cohort_for_admin(db)

        for usr in db.query(models.User).all():
            ensure_default_subject(db, usr.id)
    finally:
        db.close()
