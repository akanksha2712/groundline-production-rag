from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_client(tmp_path):
    settings = Settings(demo_mode=True, data_dir=tmp_path)
    return TestClient(create_app(settings))


def test_demo_startup_seeds_documents_and_answers(tmp_path):
    with make_client(tmp_path) as client:
        health = client.get("/api/health")
        documents = client.get("/api/documents")
        answer = client.post(
            "/api/ask", json={"question": "When should we roll back a deployment?"}
        )

        assert health.status_code == 200
        assert health.json()["mode"] == "demo"
        assert len(documents.json()) == 3
        assert answer.status_code == 200
        assert answer.json()["citations"]
        assert "grounding_score" in answer.json()
        assert answer.json()["metrics"]["cache_hit"] is False


def test_repeat_question_uses_cache_and_feedback_updates_analytics(tmp_path):
    question = {"question": "What is the policy for production secrets?"}
    with make_client(tmp_path) as client:
        first = client.post("/api/ask", json=question).json()
        second = client.post("/api/ask", json=question).json()
        feedback = client.post(
            "/api/feedback",
            json={"query_id": second["query_id"], "rating": "helpful", "comment": "Clear"},
        )
        analytics = client.get("/api/analytics").json()

        assert first["metrics"]["cache_hit"] is False
        assert second["metrics"]["cache_hit"] is True
        assert feedback.status_code == 200
        assert analytics["query_count"] == 2
        assert analytics["helpful_rate"] == 1.0


def test_upload_invalid_file_is_rejected(tmp_path):
    with make_client(tmp_path) as client:
        response = client.post(
            "/api/documents",
            files={"file": ("malware.exe", b"not a document" * 20, "application/octet-stream")},
        )
        assert response.status_code == 422

