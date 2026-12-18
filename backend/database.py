"""Database configuration and session management for Study Buddy."""

from pathlib import Path
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
SAMPLES_DIR = DATA_DIR / "samples"
EXPORTS_DIR = BASE_DIR / "exports"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(BASE_DIR / ".env")

DEFAULT_DB_PATH = DATA_DIR / "study_buddy.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")

# Ensure relative sqlite paths resolve under BASE_DIR
if DATABASE_URL.startswith("sqlite:///./"):
    rel_path = DATABASE_URL.replace("sqlite:///./", "", 1)
    abs_path = (BASE_DIR / rel_path).resolve()
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    DATABASE_URL = f"sqlite:///{abs_path.as_posix()}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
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
    """Create all tables and ensure default student, admin, and default subject workspace exist."""
    from . import models  # noqa: F401
    from .services.auth_service import ensure_default_subject, hash_password

    Base.metadata.create_all(bind=engine)
    # Safe migrations for existing SQLite databases
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(Users)")).fetchall()}
        if "role" not in cols:
            conn.execute(text("ALTER TABLE Users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'student'"))
        if "is_active" not in cols:
            conn.execute(text("ALTER TABLE Users ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1"))
        if "session_expires_at" not in cols:
            conn.execute(text("ALTER TABLE Users ADD COLUMN session_expires_at DATETIME"))

    db = SessionLocal()
    try:
        student = db.query(models.User).filter(models.User.username == "student").first()
        if not student:
            student = models.User(
                username="student",
                name="Alex Student",
                email="student@studybuddy.local",
                role="student",
                password_hash=hash_password("studybuddy123"),
                daily_study_goal_hours=2.5,
                preferred_theme="light",
            )
            db.add(student)
            db.commit()
            db.refresh(student)

        admin = db.query(models.User).filter(models.User.username == "admin").first()
        if not admin:
            admin = models.User(
                username="admin",
                name="Study Buddy Admin",
                email="admin@studybuddy.local",
                role="admin",
                password_hash=hash_password("admin123"),
                daily_study_goal_hours=2.0,
                preferred_theme="light",
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)

        for usr in db.query(models.User).all():
            ensure_default_subject(db, usr.id)
    finally:
        db.close()
