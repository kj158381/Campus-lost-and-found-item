"""Database-backed account and workflow regression tests.

Every test gets a fresh in-memory SQLite database. No production credentials,
records, or external database are used.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("DEMO_MODE", "0")
os.environ.setdefault("SECRET_KEY", "test-only-secret")

import pytest
from app import create_app
from database.models import (
    db, User, Item, SavedItem, VerificationRequest, Message,
    Notification, RewardEntry,
)


@pytest.fixture()
def app(tmp_path):
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "isolated-test-secret",
        "SQLALCHEMY_DATABASE_URI": "sqlite://",
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "DEMO_MODE": False,
        "SESSION_COOKIE_SECURE": False,
        "UPLOAD_FOLDER": str(tmp_path),
    })
    with application.app_context():
        db.drop_all()
        db.create_all()
        owner = User(name="Test Owner", email="owner@example.edu", role="student")
        owner.set_password("correct-horse-123")
        student = User(name="Test Student", email="student@example.edu", role="student")
        student.set_password("correct-horse-123")
        admin = User(name="Test Admin", email="admin@example.edu", role="admin")
        admin.set_password("correct-horse-123")
        db.session.add_all([owner, student, admin])
        db.session.flush()
        item = Item(
            kind="found", title="Blue water bottle",
            description="Found near the library", category="other",
            location="Main Library", user_id=owner.id,
        )
        db.session.add(item)
        db.session.commit()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def csrf(client, path="/login"):
    response = client.get(path)
    assert response.status_code == 200
    with client.session_transaction() as session:
        return session["_csrf"]


def login(client, email="student@example.edu", password="correct-horse-123"):
    token = csrf(client)
    return client.post("/login", data={
        "_csrf": token, "email": email, "password": password,
    }, follow_redirects=False)


def test_login_authenticates_database_user_and_rejects_wrong_password(client):
    response = login(client)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/dashboard")

    other = client.application.test_client()
    bad = login(other, password="wrong-password")
    assert bad.status_code == 200
    assert b"Incorrect email or password" in bad.data


def test_saved_items_create_and_remove_database_rows(app, client):
    login(client)
    token = csrf(client, "/saved")
    with app.app_context():
        item_id = Item.query.filter_by(title="Blue water bottle").one().id

    response = client.post(f"/items/{item_id}/save", data={
        "_csrf": token, "next": "/saved",
    })
    assert response.status_code == 302
    with app.app_context():
        assert SavedItem.query.count() == 1

    response = client.post(f"/items/{item_id}/save", data={
        "_csrf": token, "next": "/saved",
    })
    assert response.status_code == 302
    with app.app_context():
        assert SavedItem.query.count() == 0


def test_verification_request_is_persisted_for_logged_in_user(app, client):
    login(client)
    token = csrf(client, "/verification")
    response = client.post("/verification", data={
        "_csrf": token,
        "campus_email": "student@college.edu",
        "department": "Computer Science",
        "note": "Test verification request",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        row = VerificationRequest.query.one()
        assert row.campus_email == "student@college.edu"
        assert row.status == "pending"


def test_chat_api_persists_message_and_notification(app, client):
    login(client, email="owner@example.edu")
    token = csrf(client, "/chat")
    with app.app_context():
        item = Item.query.filter_by(title="Blue water bottle").one()
        student = User.query.filter_by(email="student@example.edu").one()
        item_id, student_id = item.id, student.id

    response = client.post(
        f"/api/chat/{item_id}/{student_id}/messages",
        json={"body": "I think this bottle belongs to me."},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 200
    assert response.get_json()["message"]["body"] == "I think this bottle belongs to me."
    with app.app_context():
        assert Message.query.count() == 1
        notice = Notification.query.filter_by(user_id=student_id).one()
        assert notice.kind == "message"


def test_rewards_page_reads_database_points(app, client):
    login(client)
    with app.app_context():
        student = User.query.filter_by(email="student@example.edu").one()
        db.session.add(RewardEntry(
            user_id=student.id, points=25, reason="Test reward",
            reference_key="test:reward:student",
        ))
        db.session.commit()

    response = client.get("/rewards")
    assert response.status_code == 200
    assert b"Helpful Member" in response.data or b"25" in response.data


def test_admin_routes_reject_students_and_allow_admins(client):
    login(client)
    forbidden = client.get("/admin/moderation")
    assert forbidden.status_code == 403

    admin_client = client.application.test_client()
    login(admin_client, email="admin@example.edu")
    allowed = admin_client.get("/admin/moderation")
    assert allowed.status_code == 200


def test_protected_account_pages_require_authentication(client):
    for path in ("/saved", "/rewards", "/verification", "/chat"):
        response = client.get(path)
        assert response.status_code == 302, path
        assert "/login" in response.headers["Location"]
