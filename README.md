# StudyBuddy – Smart Student Learning and Academic Management System

A full-stack educational web application built with **React.js + Recharts**, **Python FastAPI**, **SQLite**, **PyPDF**, **Google Gemini API**, and **Microsoft Power BI CSV Exports**.

## Quick Start

### 1. Configure Environment
Copy `.env.example` to `.env` inside `study-buddy/` and add your free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey):

```env
GEMINI_API_KEY=your_actual_gemini_key
GEMINI_MODEL=gemini-2.5-flash
DATABASE_URL=sqlite:///./data/study_buddy.db
```

*(Note: Study Buddy also includes an Offline Note-Extraction fallback mode so all features remain usable even before you add a Gemini API key.)*

### 2. Run the Backend (FastAPI)
```powershell
cd study-buddy
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

### 3. Run the Frontend (React + Vite)
In a second terminal:
```powershell
cd study-buddy\frontend
npm.cmd install
npm.cmd run dev
```
Open `http://localhost:8000` (or `http://localhost:5173` in dev mode) and create a new student account or sign in.

## Microsoft Power BI Integration

1. In the app, navigate to **My Progress → Microsoft Power BI Analytics Export** (or call `/api/analytics/exports`).
2. Download the 5 generated CSV datasets (`student_performance.csv`, `quiz_history.csv`, `topic_mastery.csv`, `study_time.csv`, `study_sessions.csv`) or import them directly from `study-buddy/exports/`.
3. Open **Power BI Desktop → Get Data → Text/CSV** (or **Folder**), load the CSVs, and link tables on `Student ID`.
4. Follow `exports/README_POWER_BI.md` for recommended KPI cards, topic mastery bar charts, score trend lines, and weak-topic heatmaps.
