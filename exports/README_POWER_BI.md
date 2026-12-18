# Study Buddy – Microsoft Power BI Analytics Guide

This folder contains normalized, Power BI Desktop–ready CSV datasets exported directly from Study Buddy's SQLite database.

## Included CSV Datasets

1. **`student_performance.csv`** – Overall student summary metrics (Student ID, Student name, total quizzes, average score, total study hours, mastery percentage, weak topic count).
2. **`quiz_history.csv`** – Granular log of every quiz attempt (Student ID, Student name, Subject, Module, Topic, Quiz date, Total questions, Correct answers, Incorrect answers, Score percentage, Time spent).
3. **`topic_mastery.csv`** – Topic-level adaptive learning metrics (Student ID, Student name, Subject, Module, Topic, Attempts, Correct, Incorrect, Mastery percentage, Revision status, Last revised date).
4. **`study_time.csv`** – Daily aggregated study duration by subject (Student ID, Student name, Study date, Subject, Total minutes, Study hours).
5. **`study_sessions.csv`** – Individual study session records across reading, summaries, quizzes, flashcards, AI chat, and Teach Me mode.

## How to Connect to Microsoft Power BI Desktop

1. Open **Microsoft Power BI Desktop**.
2. Click **Get Data** → **Text/CSV** (or **Folder** to load all 5 CSVs together).
3. Select the CSV files from `study-buddy/exports/` (or download them from **My Progress → Power BI Export**).
4. Click **Load** (or **Transform Data** to confirm date columns are typed as `Date/Time` and percentages as `Decimal Number`).
5. Go to **Model view** and verify relationships on `Student ID` and `Topic` / `Subject`:
   - `student_performance[Student ID]` → `quiz_history[Student ID]` (1-to-Many)
   - `student_performance[Student ID]` → `topic_mastery[Student ID]` (1-to-Many)
   - `student_performance[Student ID]` → `study_sessions[Student ID]` (1-to-Many)

## Recommended Visuals for Your Student Performance Dashboard

- **KPI Cards**: Average `Score percentage`, Overall `Mastery percentage`, Sum of `Study duration (hrs)`.
- **Clustered Bar Chart**: `Topic` vs `Mastery percentage` (from `topic_mastery.csv`), conditionally colored Red (<50%), Amber (50-74%), Green (>=75%).
- **Line Chart**: `Quiz date` vs `Score percentage` (from `quiz_history.csv`) to track exam readiness over time.
- **Matrix / Heatmap**: `Module` × `Topic` showing `Mastery percentage` and `Incorrect answers`.
- **Stacked Column Chart**: `Study date` vs `Study hours` stacked by `Subject` (from `study_time.csv`).
