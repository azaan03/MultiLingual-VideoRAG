"""End-to-end mocked backend test suite covering auth, video processing, RAG chat, and isolation."""

import os
from pathlib import Path
import re
import sys
import tempfile
import time
from unittest.mock import patch

# Isolate test DB and disable rate limiting before importing backend app
_TEST_TMP = Path(tempfile.mkdtemp(prefix="video_rag_backend_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_TMP / 'test.db'}"
os.environ["UPLOAD_DIR"] = str(_TEST_TMP / "uploads")
os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-32-characters-long"
os.environ["RATE_LIMIT_ENABLED"] = "false"

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402

from app import services as video_service  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    video_service._rag_chain_cache.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_and_login(
    client: TestClient,
    name: str,
    email: str,
    username: str | None = None,
    password: str = "StrongPass123!",
) -> str:
    uname = username or email.split("@")[0].replace(".", "_")
    sent_code = {}

    def capture_email(to_email, subject, text_body, html_body=None):
        m = re.search(r"\b(\d{6})\b", text_body)
        if m:
            sent_code["otp"] = m.group(1)

    with patch.object(video_service, "send_email", side_effect=capture_email):
        otp_res = client.post("/api/auth/send-otp", json={"name": name, "username": uname, "email": email})
        assert otp_res.status_code == 200, otp_res.text

    res = client.post(
        "/api/auth/register",
        json={"name": name, "username": uname, "email": email, "password": password, "otp": sent_code["otp"]},
    )
    assert res.status_code == 201, res.text
    return res.json()["access_token"]


def wait_for_status(client: TestClient, token: str, video_id: int, target: set[str], timeout: float = 5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        res = client.get(f"/api/videos/{video_id}/status", headers=auth_headers(token))
        assert res.status_code == 200
        data = res.json()
        if data["status"] in target:
            return data
        time.sleep(0.05)
    raise AssertionError(f"Video {video_id} did not reach {target} in time")


def test_auth_otp_register_username_login_logout_and_password_reset(client: TestClient):
    captured = {}

    def fake_send_email(to_email, subject, text_body, html_body=None):
        captured["to"] = to_email
        captured["subject"] = subject
        captured["text"] = text_body

    with patch.object(video_service, "send_email", side_effect=fake_send_email):
        # 1. Request signup OTP before creating account
        otp_res = client.post(
            "/api/auth/send-otp",
            json={"name": "Azaan", "username": "azaan_dev", "email": "azaan@example.com"},
        )
        assert otp_res.status_code == 200
        otp_code = re.search(r"\b(\d{6})\b", captured["text"]).group(1)

        # Wrong OTP rejected (account not created)
        bad_otp = client.post(
            "/api/auth/register",
            json={
                "name": "Azaan",
                "username": "azaan_dev",
                "email": "azaan@example.com",
                "password": "StrongPass123!",
                "otp": "000000" if otp_code != "000000" else "111111",
            },
        )
        assert bad_otp.status_code == 400

        # Valid OTP creates account
        reg = client.post(
            "/api/auth/register",
            json={
                "name": "Azaan",
                "username": "azaan_dev",
                "email": "azaan@example.com",
                "password": "StrongPass123!",
                "otp": otp_code,
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        assert reg.json()["user"]["username"] == "azaan_dev"

        me_res = client.get("/api/auth/me", headers=auth_headers(token))
        assert me_res.status_code == 200
        assert me_res.json()["username"] == "azaan_dev"

        # Duplicate username/email blocked at send-otp
        dup = client.post(
            "/api/auth/send-otp",
            json={"name": "Other", "username": "azaan_dev", "email": "other@example.com"},
        )
        assert dup.status_code == 409

        # 2. Login using username + password
        login_res = client.post(
            "/api/auth/login",
            json={"username": "azaan_dev", "password": "StrongPass123!", "remember_me": True},
        )
        assert login_res.status_code == 200
        login_token = login_res.json()["access_token"]

        # Logout revokes token
        out = client.post("/api/auth/logout", headers=auth_headers(login_token))
        assert out.status_code == 200
        assert client.get("/api/auth/me", headers=auth_headers(login_token)).status_code == 401

        # 3. Forgot password -> emails reset link -> reset password
        fp = client.post("/api/auth/forgot-password", json={"email": "azaan@example.com"})
        assert fp.status_code == 200
        token_match = re.search(r"reset-password\?token=([^\s]+)", captured["text"])
        assert token_match, captured["text"]
        reset_token = token_match.group(1)

        rp = client.post(
            "/api/auth/reset-password",
            json={"token": reset_token, "new_password": "NewStrongPassword456!"},
        )
        assert rp.status_code == 200

        # Old password fails, new password succeeds
        assert client.post(
            "/api/auth/login",
            json={"username": "azaan_dev", "password": "StrongPass123!"},
        ).status_code == 401
        assert client.post(
            "/api/auth/login",
            json={"username": "azaan_dev", "password": "NewStrongPassword456!"},
        ).status_code == 200


def test_full_multilingual_video_workflow_and_user_isolation(client: TestClient):
    token_user1 = register_and_login(client, "User One", "user1@example.com")
    token_user2 = register_and_login(client, "User Two", "user2@example.com")

    def fake_run_pipeline(source: str, language: str = "English", collection_name: str = ""):
        return {
            "title": "مصنوعی ذہانت کا خلاصہ" if language == "Urdu" else "AI Summary",
            "summary": "یہ ویڈیو مصنوعی ذہانت کے استعمالات بیان کرتی ہے۔",
            "action_items": "1. علی جمعہ تک ڈیش بورڈ مکمل کریں گے۔",
            "key_decisions": "1. ٹیم گروق اور کروما ڈی بی استعمال کرے گی۔",
            "open_questions": "1. کیا موبائل ایپ اگلے ماہ لانچ ہوگی؟",
            "transcript": "Original English transcript preserved without overwriting.",
            "rag_chain": f"mock_chain:{collection_name}:{language}",
        }

    def fake_query_video(question: str, rag_chain=None, collection_name="", language="English"):
        assert language == "Urdu"
        assert collection_name.startswith("u1_")
        return f"[Urdu Answer for '{question}'] علی جمعہ تک ڈیش بورڈ مکمل کریں گے۔"

    with patch.object(video_service, "run_pipeline", side_effect=fake_run_pipeline), \
         patch.object(video_service, "query_video", side_effect=fake_query_video), \
         patch.object(video_service, "delete_vector_store") as mock_delete_vs:

        # 1. Submit YouTube URL in Urdu
        yt_res = client.post(
            "/api/videos/youtube",
            json={"url": "https://www.youtube.com/watch?v=KuWj7_HO6i4", "language": "Urdu"},
            headers=auth_headers(token_user1),
        )
        assert yt_res.status_code == 202
        video_id = yt_res.json()["id"]

        final_status = wait_for_status(client, token_user1, video_id, {"completed", "failed"})
        assert final_status["status"] == "completed"

        # 2. Verify results, original transcript preservation, and dedicated endpoints
        detail = client.get(f"/api/videos/{video_id}", headers=auth_headers(token_user1))
        assert detail.status_code == 200
        d = detail.json()
        assert d["selected_language"] == "Urdu"
        assert d["title"] == "مصنوعی ذہانت کا خلاصہ"
        assert d["has_transcript"] is True
        assert len(d["suggested_questions"]) >= 1

        transcript = client.get(f"/api/videos/{video_id}/transcript", headers=auth_headers(token_user1))
        assert transcript.status_code == 200
        assert transcript.json()["content"] == "Original English transcript preserved without overwriting."

        for sub in ("summary", "action-items", "key-decisions", "open-questions"):
            r = client.get(f"/api/videos/{video_id}/{sub}", headers=auth_headers(token_user1))
            assert r.status_code == 200 and r.json()["content"]

        # 3. Ask questions in English and Roman Urdu -> answers follow selected Urdu language
        q1 = client.post(
            f"/api/chat/{video_id}",
            json={"question": "Who is completing the dashboard?"},
            headers=auth_headers(token_user1),
        )
        assert q1.status_code == 200
        assert "[Urdu Answer" in q1.json()["answer"]

        q2 = client.post(
            f"/api/chat/{video_id}",
            json={"question": "Dashboard kon complete karega?"},
            headers=auth_headers(token_user1),
        )
        assert q2.status_code == 200
        assert "[Urdu Answer" in q2.json()["answer"]

        # 4. Verify chat history persists
        hist = client.get(f"/api/chat/{video_id}/history", headers=auth_headers(token_user1))
        assert hist.status_code == 200
        assert len(hist.json()) == 2

        all_hist = client.get("/api/chat/history", headers=auth_headers(token_user1))
        assert all_hist.status_code == 200 and len(all_hist.json()) == 2

        # 4b. Translate Urdu answer to English (cached on 2nd call, original preserved, isolated from User 2)
        msg_id = q1.json()["id"]
        with patch.object(video_service, "translate_to_english", return_value="Ali will complete the dashboard by Friday.") as mock_tr:
            t1 = client.post(f"/api/chat/messages/{msg_id}/translate", headers=auth_headers(token_user1))
            assert t1.status_code == 200
            assert t1.json()["english_translation"] == "Ali will complete the dashboard by Friday."
            assert t1.json()["cached"] is False
            assert mock_tr.call_count == 1

            t2 = client.post(f"/api/chat/messages/{msg_id}/translate", headers=auth_headers(token_user1))
            assert t2.status_code == 200
            assert t2.json()["cached"] is True
            assert mock_tr.call_count == 1  # Served from cache, no 2nd API call

            # User 2 cannot translate User 1's message
            assert client.post(f"/api/chat/messages/{msg_id}/translate", headers=auth_headers(token_user2)).status_code == 404

        # 5. Strict User Isolation: User 2 cannot view, chat, or delete User 1's video
        assert client.get(f"/api/videos/{video_id}", headers=auth_headers(token_user2)).status_code == 404
        assert client.get(f"/api/videos/{video_id}/transcript", headers=auth_headers(token_user2)).status_code == 404
        assert client.post(
            f"/api/chat/{video_id}",
            json={"question": "Steal private info"},
            headers=auth_headers(token_user2),
        ).status_code == 404
        assert client.get(f"/api/chat/{video_id}/history", headers=auth_headers(token_user2)).status_code == 404
        assert client.delete(f"/api/videos/{video_id}", headers=auth_headers(token_user2)).status_code == 404
        assert client.get("/api/videos", headers=auth_headers(token_user2)).json() == []

        # 6. Upload local audio file
        upload_res = client.post(
            "/api/videos/upload",
            files={"file": ("sample.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
            data={"language": "English"},
            headers=auth_headers(token_user1),
        )
        assert upload_res.status_code == 202
        up_id = upload_res.json()["id"]
        assert wait_for_status(client, token_user1, up_id, {"completed", "failed"})["status"] == "completed"

        # 7. Delete video cleans up DB + ChromaDB collection
        del_res = client.delete(f"/api/videos/{video_id}", headers=auth_headers(token_user1))
        assert del_res.status_code == 200
        assert mock_delete_vs.called
        assert client.get(f"/api/videos/{video_id}", headers=auth_headers(token_user1)).status_code == 404


def test_validation_and_failed_processing_handling(client: TestClient):
    token = register_and_login(client, "Tester", "tester@example.com")

    # Invalid YouTube URL rejected
    bad_yt = client.post(
        "/api/videos/youtube",
        json={"url": "https://evil.example.com/watch?v=123", "language": "English"},
        headers=auth_headers(token),
    )
    assert bad_yt.status_code == 400

    # Unsupported file extension rejected
    bad_file = client.post(
        "/api/videos/upload",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        data={"language": "English"},
        headers=auth_headers(token),
    )
    assert bad_file.status_code == 400

    # Unsupported language rejected
    bad_lang = client.post(
        "/api/videos/youtube",
        json={"url": "https://www.youtube.com/watch?v=KuWj7_HO6i4", "language": "Klingon"},
        headers=auth_headers(token),
    )
    assert bad_lang.status_code == 400

    # Simulated pipeline failure marks status = failed with clean error message
    with patch.object(video_service, "run_pipeline", side_effect=RuntimeError("HTTP Error 403: Forbidden")):
        fail_res = client.post(
            "/api/videos/youtube",
            json={"url": "https://www.youtube.com/watch?v=KuWj7_HO6i4", "language": "English"},
            headers=auth_headers(token),
        )
        assert fail_res.status_code == 202
        vid = fail_res.json()["id"]
        st = wait_for_status(client, token, vid, {"completed", "failed"})
        assert st["status"] == "failed"
        assert "YouTube" in (st["error_message"] or "")


def test_frontend_static_files_served(client: TestClient):
    for path in ("/", "/css/styles.css", "/js/api.js", "/js/auth.js", "/js/dashboard.js", "/js/video.js", "/js/app.js"):
        res = client.get(path)
        assert res.status_code == 200, f"Failed to serve {path}: {res.status_code}"


def test_database_url_normalization():
    from app.config import normalize_database_url

    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg2://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host:5432/db") == "postgresql+psycopg2://u:p@host:5432/db"
    assert normalize_database_url("postgresql+psycopg2://u:p@host:5432/db") == "postgresql+psycopg2://u:p@host:5432/db"
    assert normalize_database_url("sqlite:///./local_dev.db") == "sqlite:///./local_dev.db"
