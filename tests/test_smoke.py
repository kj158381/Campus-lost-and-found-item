import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("DEMO_MODE", "0")
os.environ.setdefault("SECRET_KEY", "test-only-secret")

from app import create_app


def test_health_endpoint_checks_database():
    app = create_app()
    app.config.update(TESTING=True)
    response = app.test_client().get("/healthz")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_manifest_is_available():
    app = create_app()
    app.config.update(TESTING=True)
    response = app.test_client().get("/static/manifest.webmanifest")
    assert response.status_code == 200
    assert "Campus Lost & Found" in response.get_data(as_text=True)


def test_service_worker_is_root_scoped():
    app = create_app()
    app.config.update(TESTING=True)
    response = app.test_client().get("/service-worker.js")
    assert response.status_code == 200
    assert response.headers.get("Service-Worker-Allowed") == "/"


def _registered_client():
    import re
    app = create_app()
    app.config.update(TESTING=True)
    client = app.test_client()
    page = client.get("/register")
    token = re.search(r'name="_csrf" value="([^"]+)"', page.get_data(as_text=True)).group(1)
    client.post("/register", data={
        "_csrf": token,
        "name": "Test Student",
        "email": "student-test@example.edu",
        "department": "Computer Science",
        "password": "test-password-123",
    }, follow_redirects=True)
    return client


def test_student_community_pages_render():
    client = _registered_client()
    for path in ("/saved", "/campus-map", "/rewards", "/verification", "/assistant"):
        response = client.get(path)
        assert response.status_code == 200, path


def test_visual_similarity_is_deterministic():
    from services.image_matching import visual_similarity
    signature = "ffffffffffffffff:808080"
    assert visual_similarity(signature, signature) == 1.0


def test_assistant_has_safe_guided_fallback(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from services.assistant import answer_question
    answer, mode = answer_question("How do I submit a claim?")
    assert mode == "guided"
    assert "claim" in answer.lower()
