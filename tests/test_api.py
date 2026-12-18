"""End-to-end API tests for Study Buddy backend (versatile multi-subject, multi-doc quiz, Google links & agent notes)."""

import io
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Point DATABASE_URL to an isolated temporary SQLite file before importing backend.main
_tmp_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp_dir, 'test_study_buddy.db').as_posix()}"

from backend.main import app  # noqa: E402
from backend.services.module_pdf_service import build_text_pdf_bytes  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def auth_headers(client):
    res = client.post(
        "/api/auth/register",
        json={
            "username": "teststudent",
            "name": "Test Student",
            "email": "test@studybuddy.local",
            "password": "password123",
        },
    )
    assert res.status_code == 200
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_auth_guard(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_no_hardcoded_10_ai_modules_on_register(client, auth_headers):
    res = client.get("/api/notes/syllabus", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    # Should NOT auto-seed 10 hardcoded AI modules or 10 AI PDFs
    module_names = [s.get("module", "") for s in data["syllabus"]]
    assert not any(m.startswith("Module X") for m in module_names)
    assert len(data["documents"]) == 0
    assert len(data["subjects"]) >= 1
    assert data["subjects"][0]["name"] == "General"


def test_store_five_named_documents_rename_and_empty_pdf_rejection(client, auth_headers):
    sample_docs = [
        ("Cell Biology Lecture", "Biology", "# Photosynthesis\nChlorophyll absorbs light energy in chloroplasts.\n# Calvin Cycle\nCalvin Cycle converts carbon dioxide into glucose."),
        ("Thermodynamics Intro", "Physics", "# First Law\nEnergy cannot be created or destroyed.\n# Entropy\nEntropy measures microscopic disorder in a system."),
        ("French Revolution Notes", "History", "# Estates General\nThe Estates General met in 1789 in Versailles.\n# Bastille\nStorming of the Bastille marked the start of the revolution."),
        ("Linear Algebra Matrices", "Mathematics", "# Eigenvalues\nEigenvalues satisfy the characteristic polynomial det(A - lambda I) = 0.\n# Rank\nMatrix rank is the dimension of its column space."),
        ("Operating Systems Deadlocks", "Computer Science", "# Coffman Conditions\nMutual exclusion, hold and wait, no preemption, and circular wait cause deadlock.\n# Banker Algorithm\nBanker Algorithm checks safe state before resource allocation."),
    ]
    created_ids = []
    for title, subj, content in sample_docs:
        res = client.post(
            "/api/notes/paste",
            headers=auth_headers,
            json={"title": title, "subject_name": subj, "content": content},
        )
        assert res.status_code == 200
        doc = res.json()["document"]
        assert doc["title"] == title
        assert doc["subject_name"] == subj
        assert len(doc["topics"]) >= 1
        created_ids.append(doc["id"])

    # Rename one document
    patch_res = client.patch(
        f"/api/notes/documents/{created_ids[0]}",
        headers=auth_headers,
        json={"title": "Cell Biology & Photosynthesis"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["document"]["title"] == "Cell Biology & Photosynthesis"

    # Search by topic/keyword across stored documents
    search_res = client.get("/api/notes/documents?q=Entropy", headers=auth_headers)
    assert search_res.status_code == 200
    assert any(d["id"] == created_ids[1] for d in search_res.json()["documents"])

    # Minimal valid PDF with no extractable text returns 422
    empty_pdf = (
        b"%PDF-1.4\n1 0 obj<<>>endobj\n2 0 obj<< /Type /Catalog /Pages 3 0 R >>endobj\n"
        b"3 0 obj<< /Type /Pages /Kids [4 0 R] /Count 1 >>endobj\n"
        b"4 0 obj<< /Type /Page /Parent 3 0 R /MediaBox [0 0 200 200] >>endobj\n"
        b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000028 00000 n \n"
        b"0000000077 00000 n \n0000000134 00000 n \ntrailer<< /Size 5 /Root 2 0 R >>\nstartxref\n210\n%%EOF"
    )
    pdf_res = client.post(
        "/api/notes/upload",
        headers=auth_headers,
        files={"file": ("scanned.pdf", io.BytesIO(empty_pdf), "application/pdf")},
        data={"title": "Scanned PDF", "subject_name": "Physics"},
    )
    assert pdf_res.status_code == 422
    assert "no extractable text" in pdf_res.json()["detail"].lower()


def test_multi_document_subset_quiz_from_selected_topics(client, auth_headers):
    docs = client.get("/api/notes/documents", headers=auth_headers).json()["documents"]
    assert len(docs) >= 5

    # Pick 2 out of the 5 documents (Biology & Physics) and generate quiz from their topics
    bio_doc = next(d for d in docs if d["subject_name"] == "Biology")
    phys_doc = next(d for d in docs if d["subject_name"] == "Physics")

    q_res = client.post(
        "/api/quiz/generate",
        headers=auth_headers,
        json={
            "document_ids": [bio_doc["id"], phys_doc["id"]],
            "topic_names": ["Photosynthesis", "Entropy"],
            "difficulty": "Medium",
            "question_count": 4,
            "question_types": ["mcq", "true_false", "fill_blank", "short_answer"],
        },
    )
    assert q_res.status_code == 200
    data = q_res.json()
    assert len(data["selected_documents"]) == 2
    quiz = data["quiz"]
    assert len(quiz["questions"]) == 4

    # Ensure questions come from selected topics/notes, NOT hardcoded AI-only bank
    q_texts = " ".join(q["question_text"] for q in quiz["questions"]).lower()
    assert "alpha-beta" not in q_texts
    assert "uniform cost" not in q_texts
    assert any(t in q["topic_name"] for q in quiz["questions"] for t in ["Photosynthesis", "Entropy"])

    # Submit wrong answers to trigger weak topic detection
    wrong_answers = {str(q["id"]): "__wrong__" for q in quiz["questions"]}
    sub_res = client.post(
        f"/api/quiz/{quiz['id']}/submit",
        headers=auth_headers,
        json={"answers": wrong_answers, "time_spent_seconds": 40},
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["result"]["score_percent"] == 0.0

    # Weak topics endpoint should reflect the attempted topics
    weak_res = client.get("/api/analytics/weak-topics", headers=auth_headers)
    assert weak_res.status_code == 200
    attempted = [t for t in weak_res.json()["topics"] if t["total_attempts"] > 0]
    assert len(attempted) >= 1

    # Practice My Weak Topics
    weak_quiz_res = client.post(
        "/api/quiz/generate",
        headers=auth_headers,
        json={"focus_weak_topics": True, "question_count": 3},
    )
    assert weak_quiz_res.status_code == 200
    assert weak_quiz_res.json()["quiz"]["focus_weak_topics"] is True


def test_google_note_links_search_and_agent_note_creator(client, auth_headers):
    # Search links should return ONLY Google download links
    links_res = client.post(
        "/api/notes/search-links",
        headers=auth_headers,
        json={"topic": "Quantum Mechanics", "subject": "Physics"},
    )
    assert links_res.status_code == 200
    links_data = links_res.json()
    assert links_data["topic"] == "Quantum Mechanics"
    assert len(links_data["links"]) >= 4
    assert "content" not in links_data
    for link in links_data["links"]:
        assert "google.com" in link["url"]
        assert "Quantum" in link["url"]

    # Create notes with AI Agent and store in library
    agent_res = client.post(
        "/api/notes/agent-create",
        headers=auth_headers,
        json={
            "topic": "Cellular Respiration",
            "title": "Cellular Respiration Agent Notes",
            "subject_name": "Biology",
            "style": "exam_prep",
            "save_to_library": True,
        },
    )
    assert agent_res.status_code == 200
    created = agent_res.json()
    assert created["document"]["title"] == "Cellular Respiration Agent Notes"
    assert "Cellular Respiration" in created["document"]["topics"]

    # Newly created note is accessible across the site (e.g. Summarizer, Chat, Flashcards)
    docs = client.get("/api/notes/documents", headers=auth_headers).json()["documents"]
    assert any(d["title"] == "Cellular Respiration Agent Notes" for d in docs)


def test_summarizer_chatbot_teach_me_and_flashcards(client, auth_headers):
    docs = client.get("/api/notes/documents", headers=auth_headers).json()["documents"]
    phys_doc = next(d for d in docs if d["subject_name"] == "Physics")

    # Summarize stored note
    sum_res = client.post(
        "/api/notes/summarize",
        headers=auth_headers,
        json={"document_id": phys_doc["id"], "summary_type": "eli12", "save_to_notes": True},
    )
    assert sum_res.status_code == 200
    assert "content" in sum_res.json()

    # Chatbot grounded answer on stored notes
    chat_res = client.post(
        "/api/chat/ask",
        headers=auth_headers,
        json={"message": "What is Entropy?", "mode": "exam"},
    )
    assert chat_res.status_code == 200
    reply = chat_res.json()["reply"]
    assert len(reply["sources"]) >= 1

    # Chatbot out-of-notes disclosure
    oos_res = client.post(
        "/api/chat/ask",
        headers=auth_headers,
        json={"message": "Explain quantum chromodynamics quarks.", "mode": "simple"},
    )
    assert oos_res.status_code == 200
    assert oos_res.json()["reply"]["beyond_notes"] is True

    # Teach Me mode
    start_res = client.post(
        "/api/chat/teach/start",
        headers=auth_headers,
        json={"topic_name": "Entropy"},
    )
    assert start_res.status_code == 200
    sess_id = start_res.json()["session"]["id"]

    eval_res = client.post(
        "/api/chat/teach/evaluate",
        headers=auth_headers,
        json={
            "teach_session_id": sess_id,
            "student_explanation": "Entropy measures microscopic disorder in a thermodynamic system.",
        },
    )
    assert eval_res.status_code == 200
    assert "feedback" in eval_res.json()["evaluation"]

    # Flashcards from stored document
    fc_res = client.post(
        "/api/flashcards/generate",
        headers=auth_headers,
        json={"document_id": phys_doc["id"], "topic_name": "Entropy", "count": 3},
    )
    assert fc_res.status_code == 200
    cards = fc_res.json()["flashcards"]
    assert len(cards) >= 2
    rev_res = client.post(
        f"/api/flashcards/{cards[0]['id']}/review",
        headers=auth_headers,
        json={"ease_rating": "Difficult"},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["flashcard"]["ease_rating"] == "Difficult"


def test_study_planner_and_power_bi_exports(client, auth_headers):
    plan_res = client.post(
        "/api/planner/generate",
        headers=auth_headers,
        json={
            "title": "Test Multi-Subject Plan",
            "exam_date": "2026-12-25",
            "subjects_or_modules": ["Biology", "Physics"],
            "topics": [{"topic": "Photosynthesis", "priority": "High"}],
            "daily_hours": 2.0,
        },
    )
    assert plan_res.status_code == 200
    plan = plan_res.json()["plan"]
    assert len(plan["tasks"]) >= 2

    task_id = plan["tasks"][0]["id"]
    upd_res = client.patch(
        f"/api/planner/plans/{plan['id']}/tasks/{task_id}",
        headers=auth_headers,
        json={"status": "missed"},
    )
    assert upd_res.status_code == 200

    resched_res = client.post(
        f"/api/planner/plans/{plan['id']}/reschedule",
        headers=auth_headers,
    )
    assert resched_res.status_code == 200
    assert resched_res.json()["rescheduled_count"] >= 1

    # Power BI exports
    exp_res = client.get("/api/analytics/exports", headers=auth_headers)
    assert exp_res.status_code == 200
    filenames = {f["filename"] for f in exp_res.json()["files"]}
    for expected in [
        "student_performance.csv",
        "quiz_history.csv",
        "topic_mastery.csv",
        "study_time.csv",
        "study_sessions.csv",
        "README_POWER_BI.md",
    ]:
        assert expected in filenames
        dl = client.get(f"/api/analytics/exports/{expected}", headers=auth_headers)
        assert dl.status_code == 200
        assert len(dl.text) > 10


def test_gemini_settings_and_admin_dashboard(client, auth_headers):
    # Test Gemini connection without key reports offline mode cleanly
    test_res = client.post("/api/auth/test-gemini", headers=auth_headers)
    assert test_res.status_code == 200
    assert test_res.json()["connected"] is False

    # Save and clear a custom Gemini key via settings
    save_res = client.put(
        "/api/auth/settings",
        headers=auth_headers,
        json={"gemini_api_key": "invalid-test-key"},
    )
    assert save_res.status_code == 200
    assert save_res.json()["user"]["has_custom_gemini_key"] is True

    clear_res = client.put(
        "/api/auth/settings",
        headers=auth_headers,
        json={"clear_gemini_key": True},
    )
    assert clear_res.status_code == 200
    assert clear_res.json()["user"]["has_custom_gemini_key"] is False

    # Regular student cannot access admin endpoints
    forbidden = client.get("/api/admin/overview", headers=auth_headers)
    assert forbidden.status_code == 403

    # Admin login works and does NOT rely on 10 AI module PDFs
    adm_login = client.post("/api/auth/admin-login")
    assert adm_login.status_code == 200
    assert adm_login.json()["user"]["role"] == "admin"
    adm_headers = {"Authorization": f"Bearer {adm_login.json()['token']}"}

    ov_res = client.get("/api/admin/overview", headers=adm_headers)
    assert ov_res.status_code == 200
    ov = ov_res.json()
    assert "module_pdfs" not in ov
    assert any(s["username"] == "teststudent" for s in ov["students"])

    # Admin can push a new PDF note under any subject to all students
    extra_pdf = build_text_pdf_bytes("Chemistry Formula Sheet", [("Stoichiometry", ["Avogadro constant is 6.022e23 mol^-1."])])
    up_res = client.post(
        "/api/admin/upload-note-pdf",
        headers=adm_headers,
        files={"file": ("chem_sheet.pdf", io.BytesIO(extra_pdf), "application/pdf")},
        data={"title": "Chemistry Formula Sheet", "subject_name": "Chemistry"},
    )
    assert up_res.status_code == 200
    assert up_res.json()["students_updated"] >= 2

    docs_after = client.get("/api/notes/documents", headers=auth_headers).json()["documents"]
    assert any(d["title"] == "Chemistry Formula Sheet" for d in docs_after)

    # /admin SPA route should serve index.html (200) when frontend/dist is present
    spa_res = client.get("/admin")
    assert spa_res.status_code == 200
    assert "text/html" in spa_res.headers.get("content-type", "")


def test_security_headers_sanitization_and_admin_management(client, auth_headers):
    # Security headers are attached to responses
    health_res = client.get("/api/health")
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "SAMEORIGIN"

    # Path traversal filename is sanitized cleanly inside uploads dir
    trav_res = client.post(
        "/api/notes/upload",
        headers=auth_headers,
        files={"file": ("../../evil_note.txt", io.BytesIO(b"Thermodynamics study notes content for testing."), "text/plain")},
        data={"title": "Sanitized Upload", "subject_name": "Physics"},
    )
    assert trav_res.status_code == 200
    doc = trav_res.json()["document"]
    assert ".." not in (doc["filename"] or "")
    assert "/" not in (doc["filename"] or "")
    # Clean up uploaded doc
    del_res = client.delete(f"/api/notes/documents/{doc['id']}", headers=auth_headers)
    assert del_res.status_code == 200

    # Registration validation rejects invalid username and short password
    bad_user = client.post(
        "/api/auth/register",
        json={"username": "bad user!", "name": "Bad", "password": "password123"},
    )
    assert bad_user.status_code == 400
    short_pw = client.post(
        "/api/auth/register",
        json={"username": "shortpwuser", "name": "Short", "password": "123"},
    )
    assert short_pw.status_code == 422

    # Register a disposable student to test password change & admin management
    reg_res = client.post(
        "/api/auth/register",
        json={
            "username": "managedstudent",
            "name": "Managed Student",
            "email": "managed@studybuddy.local",
            "password": "initialpassword",
        },
    )
    assert reg_res.status_code == 200
    student_id = reg_res.json()["user"]["id"]
    student_token = reg_res.json()["token"]
    stu_headers = {"Authorization": f"Bearer {student_token}"}

    # Change password rotates session token and rejects old token
    chg_res = client.post(
        "/api/auth/change-password",
        headers=stu_headers,
        json={"current_password": "initialpassword", "new_password": "newstrongpassword"},
    )
    assert chg_res.status_code == 200
    new_token = chg_res.json()["token"]
    assert new_token != student_token
    assert client.get("/api/auth/me", headers=stu_headers).status_code == 401
    stu_headers = {"Authorization": f"Bearer {new_token}"}
    assert client.get("/api/auth/me", headers=stu_headers).status_code == 200

    # Admin login via standard /api/auth/login with seeded admin credentials
    adm_login = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "admin123"},
    )
    assert adm_login.status_code == 200
    adm_headers = {"Authorization": f"Bearer {adm_login.json()['token']}"}
    admin_id = adm_login.json()["user"]["id"]

    # Admin cannot suspend or delete self
    assert client.patch(
        f"/api/admin/students/{admin_id}/status",
        headers=adm_headers,
        json={"is_active": False},
    ).status_code == 400
    assert client.delete(f"/api/admin/students/{admin_id}", headers=adm_headers).status_code == 400

    # Admin suspends student -> student is blocked (403)
    susp_res = client.patch(
        f"/api/admin/students/{student_id}/status",
        headers=adm_headers,
        json={"is_active": False},
    )
    assert susp_res.status_code == 200
    assert susp_res.json()["student"]["is_active"] is False
    assert client.post(
        "/api/auth/login",
        json={"username": "managedstudent", "password": "newstrongpassword"},
    ).status_code == 403

    # Admin reactivates and resets password
    react_res = client.patch(
        f"/api/admin/students/{student_id}/status",
        headers=adm_headers,
        json={"is_active": True},
    )
    assert react_res.status_code == 200
    rst_res = client.post(
        f"/api/admin/students/{student_id}/reset-password",
        headers=adm_headers,
        json={"new_password": "resetpassword99"},
    )
    assert rst_res.status_code == 200
    assert client.post(
        "/api/auth/login",
        json={"username": "managedstudent", "password": "resetpassword99"},
    ).status_code == 200

    # Admin CSV report export
    rep_res = client.get("/api/admin/export-report", headers=adm_headers)
    assert rep_res.status_code == 200
    assert "Student ID,Name,Username" in rep_res.text

    # Admin deletes managed student
    del_stu = client.delete(f"/api/admin/students/{student_id}", headers=adm_headers)
    assert del_stu.status_code == 200

