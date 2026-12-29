"""FastAPI entry point for StudyBuddy."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .database import IS_PERSISTENT_DB, init_db
from .routes import admin, analytics, auth, chat, flashcards, notebooks, notes, planner, quiz


_db_initialized = False


def ensure_db_ready():
    global _db_initialized
    if not _db_initialized:
        init_db()
        _db_initialized = True


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_db_ready()
    yield


app = FastAPI(
    title="StudyBuddy – Smart Student Learning and Academic Management System",
    version="1.1.0",
    lifespan=lifespan,
)

extra_origins = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()
]
for vercel_host in (os.getenv("VERCEL_URL"), os.getenv("VERCEL_PROJECT_PRODUCTION_URL")):
    if vercel_host and vercel_host.strip():
        extra_origins.append(f"https://{vercel_host.strip()}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        *extra_origins,
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    ensure_db_ready()
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    return response


@app.exception_handler(Exception)
async def safe_unhandled_exception_handler(_request: Request, exc: Exception):
    print(f"[StudyBuddy] Unhandled error: {exc.__class__.__name__}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please try again."},
    )


app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(notes.router)
app.include_router(chat.router)
app.include_router(planner.router)
app.include_router(quiz.router)
app.include_router(flashcards.router)
app.include_router(analytics.router)
app.include_router(notebooks.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "app": "StudyBuddy",
        "persistent_storage": IS_PERSISTENT_DB,
    }


PRESENTATION_FILE = Path(__file__).resolve().parent / "assets" / "StudyBuddy_Final_Year_Project_Presentation.pptx"
SLIDES_HTML_FILE = Path(__file__).resolve().parent / "assets" / "slides.html"


SLIDE_SHOTS_DIR = Path(__file__).resolve().parent / "assets" / "slide_shots"


@app.get("/slides", include_in_schema=False)
@app.get("/api/slides")
def view_animated_slides():
    """Serve the interactive 15-slide animated web presentation."""
    if not SLIDES_HTML_FILE.is_file():
        raise HTTPException(status_code=404, detail="Slides page not found.")
    return FileResponse(SLIDES_HTML_FILE, media_type="text/html; charset=utf-8")


@app.get("/slide_shots/{filename}", include_in_schema=False)
@app.get("/api/slide_shots/{filename}", include_in_schema=False)
def serve_slide_shot(filename: str):
    """Serve slide screenshot assets cleanly."""
    clean_name = Path(filename).name
    target = (SLIDE_SHOTS_DIR / clean_name).resolve()
    if not clean_name.endswith(".png") or not target.is_file() or not str(target).startswith(str(SLIDE_SHOTS_DIR.resolve())):
        raise HTTPException(status_code=404, detail="Screenshot not found.")
    return FileResponse(target, media_type="image/png")


@app.get("/api/presentation")
@app.get("/StudyBuddy_Final_Year_Project_Presentation.pptx", include_in_schema=False)
def download_presentation():
    """Serve the 15-slide StudyBuddy Final Year Project PowerPoint presentation."""
    if not PRESENTATION_FILE.is_file():
        raise HTTPException(status_code=404, detail="Presentation file not found.")
    return FileResponse(
        PRESENTATION_FILE,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        filename="StudyBuddy_Final_Year_Project_Presentation.pptx",
    )


# Serve production frontend build with SPA fallback
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (FRONTEND_DIST / full_path).resolve()
        dist_root = FRONTEND_DIST.resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(dist_root)):
            return FileResponse(candidate)
        return FileResponse(
            FRONTEND_DIST / "index.html",
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )
