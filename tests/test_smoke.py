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
