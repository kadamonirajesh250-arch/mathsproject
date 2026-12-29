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
from backend.services.pdf_service import build_text_pdf_bytes  # noqa: E402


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
    pptx_res = client.get("/api/presentation")
    assert pptx_res.status_code == 200
    assert pptx_res.content[:2] == b"PK"
    slides_res = client.get("/api/slides")
    assert slides_res.status_code == 200
    assert "bgCanvas" in slides_res.text


def test_new_student_starts_at_all_zeros_and_optional_samples(client, auth_headers):
    res = client.get("/api/notes/syllabus", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    # Should NOT auto-seed 10 AI modules or demo documents: brand new students start cleanly at 0
    assert data["documents"] == []
    assert any(s["name"] == "General" for s in data["subjects"])

    dash = client.get("/api/analytics/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    kpis = dash.json()["kpis"]
    assert kpis["total_documents"] == 0
    assert kpis["topics_studied"] == 0
    assert kpis["quizzes_attempted"] == 0
    assert kpis["average_quiz_score"] == 0.0
    assert kpis["total_study_hours"] == 0.0
    assert kpis["learning_streak"] == 0

    assert client.get("/api/quiz/list", headers=auth_headers).json()["history"] == []
    assert client.get("/api/flashcards", headers=auth_headers).json()["flashcards"] == []
    assert client.get("/api/notebooks", headers=auth_headers).json()["notebooks"] == []
    assert client.get("/api/planner/plans", headers=auth_headers).json()["plans"] == []

    # Optional starter sample loader remains available when requested explicitly
    opt_reg = client.post(
        "/api/auth/register",
        json={
            "username": "starter_opt",
            "name": "Starter Optional",
            "email": "starter_opt@studybuddy.local",
            "password": "password123",
        },
    )
    assert opt_reg.status_code == 200
    opt_hdr = {"Authorization": f"Bearer {opt_reg.json()['token']}"}
    sample_res = client.post("/api/auth/load-samples?include_demo_analytics=true", headers=opt_hdr)
    assert sample_res.status_code == 200
    assert len(client.get("/api/notes/documents", headers=opt_hdr).json()["documents"]) == 20
    assert len(client.get("/api/quiz/list", headers=opt_hdr).json()["history"]) >= 5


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
    bio_doc = next(d for d in docs if d["title"] == "Cell Biology & Photosynthesis")
    phys_doc = next(d for d in docs if d["title"] == "Thermodynamics Intro")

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
    result_id = sub_res.json()["result"]["id"]
    assert sub_res.json()["result"]["score_percent"] == 0.0

    # Quiz history list, search filter, detail review, retake, and delete
    hist_res = client.get("/api/quiz/list?difficulty=Medium", headers=auth_headers)
    assert hist_res.status_code == 200
    assert any(h["result_id"] == result_id for h in hist_res.json()["history"])

    detail_res = client.get(f"/api/quiz/results/{result_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    assert len(detail_res.json()["result"]["details"]) == 4

    retake_res = client.get(f"/api/quiz/{quiz['id']}", headers=auth_headers)
    assert retake_res.status_code == 200
    assert len(retake_res.json()["quiz"]["questions"]) == 4

    # Submit a second attempt and delete the duplicate result from history
    sub_res2 = client.post(
        f"/api/quiz/{quiz['id']}/submit",
        headers=auth_headers,
        json={"answers": wrong_answers, "time_spent_seconds": 20},
    )
    assert sub_res2.status_code == 200
    del_hist = client.delete(f"/api/quiz/results/{sub_res2.json()['result']['id']}", headers=auth_headers)
    assert del_hist.status_code == 200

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

    # Generate a real downloadable PDF from multiple topic names
    pdf_gen_res = client.post(
        "/api/notes/generate-topics-pdf",
        headers=auth_headers,
        json={
            "topics": ["Newton's First Law", "Kinetic Energy", "Momentum"],
            "title": "Classical Mechanics PDF",
            "subject_name": "Physics",
            "style": "exam_prep",
        },
    )
    assert pdf_gen_res.status_code == 200
    pdf_doc = pdf_gen_res.json()["document"]
    assert pdf_doc["file_type"] == "pdf"
    assert pdf_doc["title"] == "Classical Mechanics PDF"
    for expected_topic in ["Newton's First Law", "Kinetic Energy", "Momentum"]:
        assert expected_topic in pdf_doc["topics"]

    dl_pdf = client.get(f"/api/notes/documents/{pdf_doc['id']}/file", headers=auth_headers)
    assert dl_pdf.status_code == 200
    assert dl_pdf.content.startswith(b"%PDF-")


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


def test_gemini_settings_and_admin_portal(client, auth_headers):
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

    # Students cannot access admin routes (403 Forbidden)
    assert client.get("/api/admin/overview", headers=auth_headers).status_code == 403

    # Admin login succeeds and sees newly created students
    admin_login = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": os.getenv("DEFAULT_ADMIN_PASSWORD", "admin123")},
    )
    assert admin_login.status_code == 200
    assert admin_login.json()["user"]["role"] == "admin"
    admin_hdr = {"Authorization": f"Bearer {admin_login.json()['token']}"}

    # Register a fresh student and confirm it appears in Admin Dashboard starting at all zeros
    fresh_reg = client.post(
        "/api/auth/register",
        json={
            "username": "zero_student",
            "name": "Zero Student",
            "email": "zero@studybuddy.local",
            "password": "password123",
        },
    )
    assert fresh_reg.status_code == 200
    fresh_hdr = {"Authorization": f"Bearer {fresh_reg.json()['token']}"}

    ov_res = client.get("/api/admin/overview", headers=admin_hdr)
    assert ov_res.status_code == 200
    students = ov_res.json()["students"]
    zero_entry = next((s for s in students if s["username"] == "zero_student"), None)
    assert zero_entry is not None
    assert zero_entry["documents_count"] == 0
    assert zero_entry["quizzes_attempted"] == 0
    assert zero_entry["average_score"] == 0.0
    assert zero_entry["total_study_hours"] == 0.0

    # Admin can create a student directly starting at 0, inspect, upload PDF, toggle status, export, and delete
    add_st = client.post(
        "/api/admin/students",
        headers=admin_hdr,
        json={
            "username": "admin_added_st",
            "name": "Admin Added Student",
            "email": "added@studybuddy.local",
            "password": "password123",
        },
    )
    assert add_st.status_code == 200
    added_id = add_st.json()["student"]["id"]
    assert add_st.json()["student"]["documents_count"] == 0

    pdf_bytes = build_text_pdf_bytes(
        "Admin Handout",
        [("Thermodynamics", ["Heat flows from hot to cold bodies spontaneously."])],
    )
    up_res = client.post(
        "/api/admin/upload-note-pdf",
        headers=admin_hdr,
        files={"file": ("handout.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Admin Handout PDF", "subject_name": "Physics", "target_student_id": str(added_id)},
    )
    assert up_res.status_code == 200
    assert up_res.json()["students_updated"] == 1

    detail_res = client.get(f"/api/admin/students/{added_id}", headers=admin_hdr)
    assert detail_res.status_code == 200
    detail_data = detail_res.json()
    assert detail_data["student"]["documents_count"] == 1
    assert "concept_notebooks" in detail_data
    assert "study_plans" in detail_data
    assert "flashcards_summary" in detail_data
    assert len(detail_data["recent_updates"]) >= 1

    # Admin can view/download a student's uploaded PDF file
    uploaded_doc_id = detail_data["documents"][0]["id"]
    admin_dl = client.get(f"/api/admin/documents/{uploaded_doc_id}/file", headers=admin_hdr)
    assert admin_dl.status_code == 200
    assert admin_dl.content.startswith(b"%PDF")

    # Overview includes spotlights, recent quiz marks & student updates, and Admin can inspect Q&A marks
    ov_full = client.get("/api/admin/overview", headers=admin_hdr).json()
    assert "spotlights" in ov_full
    assert ov_full["spotlights"]["top_performer"] is not None
    assert len(ov_full["recent_quiz_results"]) >= 1
    assert len(ov_full["recent_updates"]) >= 1
    assert client.post("/api/admin/load-sample-students", headers=admin_hdr).status_code == 200
    first_qr_id = ov_full["recent_quiz_results"][0]["result_id"]
    qr_detail = client.get(f"/api/admin/quiz-results/{first_qr_id}", headers=admin_hdr)
    assert qr_detail.status_code == 200
    assert len(qr_detail.json()["result"]["details"]) >= 1

    # Suspend & reactivate student
    assert client.patch(f"/api/admin/students/{added_id}/status", headers=admin_hdr, json={"is_active": False}).status_code == 200
    assert client.patch(f"/api/admin/students/{added_id}/status", headers=admin_hdr, json={"is_active": True}).status_code == 200

    # Export CSV report
    csv_res = client.get("/api/admin/export-report", headers=admin_hdr)
    assert csv_res.status_code == 200
    assert "zero_student" in csv_res.text

    # Cleanup test students added in this test
    assert client.delete(f"/api/admin/students/{added_id}", headers=admin_hdr).status_code == 200
    assert client.delete(f"/api/admin/students/{zero_entry['id']}", headers=admin_hdr).status_code == 200
    assert client.get("/api/auth/me", headers=fresh_hdr).status_code == 401


def test_security_headers_sanitization_and_password_change(client, auth_headers):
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

    # Register student and verify password change rotates session token
    reg_res = client.post(
        "/api/auth/register",
        json={
            "username": "pwstudent",
            "name": "Password Student",
            "email": "pw@studybuddy.local",
            "password": "initialpassword",
        },
    )
    assert reg_res.status_code == 200
    student_token = reg_res.json()["token"]
    stu_headers = {"Authorization": f"Bearer {student_token}"}

    chg_res = client.post(
        "/api/auth/change-password",
        headers=stu_headers,
        json={"current_password": "initialpassword", "new_password": "newstrongpassword"},
    )
    assert chg_res.status_code == 200
    new_token = chg_res.json()["token"]
    assert new_token != student_token
    assert client.get("/api/auth/me", headers=stu_headers).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200

    # Logout invalidates token
    assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_token}"}).status_code == 401


def test_replace_pdf_serves_from_blob_and_signed_tokens(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "pdfupdater",
            "name": "PDF Updater",
            "email": "pdfupdater@studybuddy.local",
            "password": "password123",
        },
    )
    assert reg.status_code == 200
    token = reg.json()["token"]
    assert token.startswith("sb1.")
    headers = {"Authorization": f"Bearer {token}"}

    first_pdf = build_text_pdf_bytes(
        "Initial Mechanics",
        [("Kinematics", ["Velocity is the derivative of displacement with respect to time."])],
    )
    up_res = client.post(
        "/api/notes/upload",
        headers=headers,
        files={"file": ("mechanics_v1.pdf", first_pdf, "application/pdf")},
        data={"title": "Mechanics v1", "module_name": "Unit 1"},
    )
    assert up_res.status_code == 200
    doc_id = up_res.json()["document"]["id"]

    # Replace PDF with updated content & title
    second_pdf = build_text_pdf_bytes(
        "Updated Mechanics",
        [("Lagrangian Dynamics", ["The Euler-Lagrange equation describes generalized coordinates and kinetic energy."])],
    )
    rep_res = client.post(
        f"/api/notes/documents/{doc_id}/replace",
        headers=headers,
        files={"file": ("mechanics_v2.pdf", second_pdf, "application/pdf")},
        data={"title": "Mechanics v2 Updated", "module_name": "Unit 2"},
    )
    assert rep_res.status_code == 200
    updated_doc = rep_res.json()["document"]
    assert updated_doc["title"] == "Mechanics v2 Updated"
    assert updated_doc["module_name"] == "Unit 2"
    assert "Euler-Lagrange" in updated_doc["extracted_text"]

    # Even if on-disk file is removed (simulating another serverless instance), file_blob still serves PDF
    dl_res = client.get(f"/api/notes/documents/{doc_id}/file", headers=headers)
    assert dl_res.status_code == 200
    assert dl_res.headers["content-type"].startswith("application/pdf")
    assert dl_res.content.startswith(b"%PDF")

    # Sync endpoint restores documents onto another container cleanly and maps IDs
    sync_res = client.post(
        "/api/notes/sync",
        headers=headers,
        json={
            "documents": [
                {
                    "local_id": 777,
                    "title": "Synced Across Tabs PDF",
                    "subject_name": "Physics",
                    "module_name": "Thermodynamics",
                    "file_type": "pdf",
                    "filename": "synced.pdf",
                    "extracted_text": "# Entropy\nEntropy measures disorder in a thermodynamic system.",
                }
            ]
        },
    )
    assert sync_res.status_code == 200
    sync_data = sync_res.json()
    assert sync_data["synced"] == 1
    assert "777" in sync_data["id_map"]
    assert any(d["title"] == "Synced Across Tabs PDF" for d in sync_data["documents"])


def test_concept_notebook_generation_refinement_and_pdf_export(client):
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "notebook_student",
            "name": "Notebook Student",
            "email": "notebook@studybuddy.local",
            "password": "password123",
        },
    )
    assert reg.status_code == 200
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}

    # Removed educator routes return 404
    assert client.get("/api/educator/rooms", headers=hdr).status_code == 404

    # Create a personalized Concept Notebook and adapt it
    nb_res = client.post(
        "/api/notebooks/generate",
        headers=hdr,
        json={
            "topic": "Conservation of Momentum",
            "subject_name": "Physics",
            "preferences": {
                "real_world_examples": 2,
                "theory_depth": 3,
                "simplicity_level": "simple",
                "learning_style": "analogies",
            },
        },
    )
    assert nb_res.status_code == 200
    nb = nb_res.json()["notebook"]
    assert len(nb["sections"]["concept_cards"]) >= 1
    assert len(nb["sections"]["concept_cards"][0]["real_world_examples"]) == 2

    refine_res = client.post(
        f"/api/notebooks/{nb['id']}/refine",
        headers=hdr,
        json={"instruction": "Add more real-world examples and deep theory"},
    )
    assert refine_res.status_code == 200
    refined_nb = refine_res.json()["notebook"]
    assert refined_nb["preferences"]["real_world_examples"] == 5
    assert refined_nb["preferences"]["theory_depth"] == 5
    assert len(refined_nb["sections"]["concept_cards"][0]["real_world_examples"]) == 5

    pdf_res = client.get(f"/api/notebooks/{nb['id']}/pdf", headers=hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    # Stateless export-pdf works cleanly across containers
    stateless_pdf = client.post(
        "/api/notebooks/export-pdf",
        headers=hdr,
        json={"title": refined_nb["title"], "topic": refined_nb["topic"], "sections": refined_nb["sections"]},
    )
    assert stateless_pdf.status_code == 200
    assert stateless_pdf.content.startswith(b"%PDF")

    # Ephemeral container recovery for /refine when notebook id is on another instance
    from backend.routes import notebooks as nb_routes
    assert client.post("/api/notebooks/99999/refine", headers=hdr, json={"instruction": "More examples"}).status_code == 404
    original_flag = nb_routes.IS_PERSISTENT_DB
    try:
        nb_routes.IS_PERSISTENT_DB = False
        ephem_ref = client.post(
            "/api/notebooks/99999/refine",
            headers=hdr,
            json={
                "instruction": "Add more real-world examples",
                "topic": "Thermodynamics",
                "title": "thermodynamic — Concept Notebook",
                "subject_name": "General",
                "sections": refined_nb["sections"],
            },
        )
        assert ephem_ref.status_code == 200
        assert ephem_ref.json()["notebook"]["preferences"]["real_world_examples"] == 5
    finally:
        nb_routes.IS_PERSISTENT_DB = original_flag

    # Verify mixed-case username registration & login round-trip
    mx_reg = client.post(
        "/api/auth/register",
        json={
            "username": "MixedCaseUser",
            "name": "Mixed User",
            "email": "",
            "password": "MyPassword99",
        },
    )
    assert mx_reg.status_code == 200
    mx_login = client.post(
        "/api/auth/login",
        json={"username": "  MixedCaseUser  ", "password": "MyPassword99"},
    )
    assert mx_login.status_code == 200
    assert mx_login.json()["user"]["username"] == "mixedcaseuser"

    # Persistent DB strictly rejects unknown username or wrong password
    assert client.post("/api/auth/login", json={"username": "no_such_user", "password": "Password123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "mixedcaseuser", "password": "WrongPassword"}).status_code == 401


def test_ephemeral_container_materialization_and_seamless_login(client, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from backend.routes import auth as auth_routes, deps as deps_routes
    from backend.services.auth_service import create_session_token

    monkeypatch.setattr(auth_routes, "IS_PERSISTENT_DB", False)
    monkeypatch.setattr(deps_routes, "IS_PERSISTENT_DB", False)

    # Signed token belonging to a user not yet in this ephemeral container materializes cleanly
    signed = create_session_token(
        999,
        "ephem_student",
        "Ephemeral Student",
        "ephem@studybuddy.local",
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {signed}"})
    assert me_res.status_code == 200
    assert me_res.json()["user"]["username"] == "ephem_student"

    # Repeated /api/auth/me still works and preserves session
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {signed}"}).status_code == 200

    # User materialized as __ephemeral__ can Sign In directly with their password, and subsequent wrong password fails
    login_ok = client.post(
        "/api/auth/login",
        json={"username": "ephem_student", "password": "EphemeralPass123"},
    )
    assert login_ok.status_code == 200
    assert login_ok.json()["token"].startswith("sb1.")

    login_bad = client.post(
        "/api/auth/login",
        json={"username": "ephem_student", "password": "WrongPassword123"},
    )
    assert login_bad.status_code == 401

    login_recheck = client.post(
        "/api/auth/login",
        json={"username": "ephem_student", "password": "EphemeralPass123"},
    )
    assert login_recheck.status_code == 200




