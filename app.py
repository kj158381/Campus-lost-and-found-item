
"""
app.py — Campus Lost & Found
Flask application factory. Run with: python app.py
"""

import os
import logging
from datetime import datetime

from flask import Flask, g, session, render_template, request, jsonify, send_from_directory
from sqlalchemy import event, text
from sqlalchemy.engine import Engine

from config import Config, CATEGORIES, LOCATIONS, STATUS_LABELS
from database.models import db, User, Notification, Message
from utils.helpers import csrf_token, check_csrf, time_ago

logging.basicConfig(level=logging.INFO)


# SQLite-specific configuration.
# Do not execute SQLite PRAGMA commands on PostgreSQL.
@event.listens_for(Engine, "connect")
def _sqlite_pragmas(dbapi_conn, connection_record):
    if dbapi_conn.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(test_config=None):
    app = Flask(__name__)

    # Database configuration
    database_url = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{Config.DATABASE}"
    )

    # Normalize PostgreSQL connection URLs for psycopg2.
    if database_url.startswith("postgres://"):
        database_url = database_url.replace(
            "postgres://",
            "postgresql+psycopg2://",
            1
        )
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace(
            "postgresql://",
            "postgresql+psycopg2://",
            1
        )

    app.config.update(
        SECRET_KEY=Config.SECRET_KEY,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "1" if os.environ.get("RENDER") else "0") == "1",
        PERMANENT_SESSION_LIFETIME=Config.PERMANENT_SESSION_LIFETIME,
        MAX_CONTENT_LENGTH=Config.MAX_CONTENT_LENGTH,
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        DEMO_MODE=Config.DEMO_MODE,
    )

    # Test and staging callers can inject an isolated database and settings.
    # This is applied before db.init_app() and never changes production defaults.
    if test_config:
        app.config.update(test_config)

    # Create required directories.
    database_directory = os.path.dirname(Config.DATABASE)

    if database_directory:
        os.makedirs(database_directory, exist_ok=True)

    os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)

    # Initialize database.
    db.init_app(app)

    with app.app_context():
        db.create_all()

        if app.config.get("DEMO_MODE", False):
            from services.seed import seed_demo
            seed_demo()

    # Register blueprints.
    from blueprints import auth, main, items, claims, chat, admin, api, community

    for module in (auth, main, items, claims, chat, admin, api, community):
        app.register_blueprint(module.bp)

    # Request lifecycle.
    @app.before_request
    def load_user():
        g.user = None

        uid = session.get("uid")

        if uid:
            user = db.session.get(User, uid)

            if user and user.is_active_user:
                g.user = user
            else:
                session.clear()

        check_csrf()

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")

        return response

    @app.context_processor
    def inject():
        context = {
            "CATEGORIES": CATEGORIES,
            "LOCATIONS": LOCATIONS,
            "STATUS_LABELS": STATUS_LABELS,
            "csrf_token": csrf_token,
            "time_ago": time_ago,
            "user": g.get("user"),
            "unread_notes": 0,
            "unread_msgs": 0,
        }

        if g.get("user"):
            context["unread_notes"] = (
                Notification.query
                .filter_by(
                    user_id=g.user.id,
                    is_read=False
                )
                .count()
            )

            context["unread_msgs"] = (
                Message.query
                .filter_by(
                    recipient_id=g.user.id,
                    is_read=False
                )
                .count()
            )

        return context

    # Error handlers.
    def _err(code, title, message):
        if request.path.startswith("/api/"):
            return jsonify(error=message), code

        return render_template(
            "error.html",
            code=code,
            title=title,
            msg=message
        ), code

    app.register_error_handler(
        400,
        lambda e: _err(
            400, "Bad request",
            getattr(e, "description", "Bad request.")
        )
    )

    app.register_error_handler(
        403,
        lambda e: _err(
            403, "Access denied",
            "You don't have permission to view this page."
        )
    )

    app.register_error_handler(
        404,
        lambda e: _err(
            404, "Page not found",
            "We couldn't find what you were looking for."
        )
    )

    app.register_error_handler(
        413,
        lambda e: _err(
            413, "File too large",
            "Images must be under 5 MB."
        )
    )

    app.register_error_handler(
        500,
        lambda e: _err(
            500, "Something went wrong",
            "An unexpected error occurred. Please try again."
        )
    )

    @app.get("/healthz")
    def healthz():
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify(status="ok", database="connected"), 200
        except Exception:
            app.logger.exception("Health check database query failed")
            db.session.rollback()
            return jsonify(status="degraded", database="unavailable"), 503

    @app.get("/service-worker.js")
    def service_worker():
        response = send_from_directory(app.static_folder, "sw.js", mimetype="application/javascript")
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Cache-Control"] = "no-cache"
        return response

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5001"))

    print(
        f"\n  Campus Lost & Found running at http://localhost:{port}\n"
        "  Demo logins: student@campus.edu / student123"
        " | admin@campus.edu / admin123\n"
    )

    app.run(
        host="0.0.0.0",
        port=port,
        debug=os.environ.get("FLASK_DEBUG", "1") == "1"
    )
