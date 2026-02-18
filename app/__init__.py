"""
ReadyPackets Portal — Main Application Factory
================================================
Full-stack web portal with client/admin portals, cloud storage,
payment processing, notifications, and automation.
"""

import os
import logging
from datetime import timedelta
from logging.handlers import RotatingFileHandler

from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from flask_mail import Mail
from flask_wtf.csrf import CSRFProtect
from flask_cors import CORS
from celery import Celery
from redis import Redis

# ── Extensions (initialized without app) ──
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
bcrypt = Bcrypt()
mail = Mail()
csrf = CSRFProtect()
redis_client = None
_redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery(__name__, broker=_redis_url, backend=_redis_url)


def create_app(config_override=None):
    """Application factory."""
    app = Flask(__name__, static_folder="static", template_folder="templates")

    # ── Configuration ──
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-fallback-key"),
        SQLALCHEMY_DATABASE_URI=os.getenv(
            "DATABASE_URL", "sqlite:///readypackets.db"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 300},
        # Sessions
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # Mail
        MAIL_SERVER=os.getenv("MAIL_SERVER", "smtp.gmail.com"),
        MAIL_PORT=int(os.getenv("MAIL_PORT", 587)),
        MAIL_USE_TLS=True,
        MAIL_USERNAME=os.getenv("MAIL_USERNAME"),
        MAIL_PASSWORD=os.getenv("MAIL_PASSWORD"),
        MAIL_DEFAULT_SENDER=os.getenv("MAIL_DEFAULT_SENDER", "noreply@readypackets.com"),
        # Upload
        MAX_CONTENT_LENGTH=100 * 1024 * 1024,  # 100MB
        UPLOAD_FOLDER=os.path.join(os.path.dirname(__file__), "uploads"),
        ALLOWED_EXTENSIONS={
            "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
            "txt", "csv", "png", "jpg", "jpeg", "gif", "zip", "rar",
            "mp4", "webm", "mp3", "wav", "ogg", "m4a",
        },
        # Square
        SQUARE_ACCESS_TOKEN=os.getenv("SQUARE_ACCESS_TOKEN", ""),
        SQUARE_ENVIRONMENT=os.getenv("SQUARE_ENVIRONMENT", "sandbox"),
        SQUARE_LOCATION_ID=os.getenv("SQUARE_LOCATION_ID", ""),
        # Cloud storage
        CLOUD_STORAGE_PROVIDER=os.getenv("CLOUD_STORAGE_PROVIDER", "local"),
        WASABI_ACCESS_KEY=os.getenv("WASABI_ACCESS_KEY", ""),
        WASABI_SECRET_KEY=os.getenv("WASABI_SECRET_KEY", ""),
        WASABI_BUCKET=os.getenv("WASABI_BUCKET", "readypackets"),
        WASABI_REGION=os.getenv("WASABI_REGION", "us-east-1"),
        GOOGLE_DRIVE_CREDENTIALS=os.getenv("GOOGLE_DRIVE_CREDENTIALS", ""),
        ONEDRIVE_CLIENT_ID=os.getenv("ONEDRIVE_CLIENT_ID", ""),
        ONEDRIVE_CLIENT_SECRET=os.getenv("ONEDRIVE_CLIENT_SECRET", ""),
        # Celery
        CELERY_BROKER_URL=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
        CELERY_RESULT_BACKEND=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    )

    if config_override:
        app.config.update(config_override)

    # ── Initialize extensions ──
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    bcrypt.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"

    # ── Redis ──
    global redis_client
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    try:
        redis_client = Redis.from_url(redis_url, decode_responses=True)
    except Exception:
        redis_client = None

    # ── Celery ──
    celery_app.conf.update(
        broker_url=app.config["CELERY_BROKER_URL"],
        result_backend=app.config["CELERY_RESULT_BACKEND"],
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        beat_schedule={
            "cleanup-expired-sessions": {
                "task": "app.services.tasks.cleanup_expired_sessions",
                "schedule": timedelta(hours=1),
            },
            "send-status-notifications": {
                "task": "app.services.tasks.send_pending_notifications",
                "schedule": timedelta(minutes=5),
            },
            "database-backup": {
                "task": "app.services.tasks.backup_database",
                "schedule": timedelta(hours=24),
            },
        },
    )

    class ContextTask(celery_app.Task):
        def __call__(self, *args, **kwargs):
            with app.app_context():
                return self.run(*args, **kwargs)

    celery_app.Task = ContextTask

    # ── Logging ──
    setup_logging(app)

    # ── Register Blueprints ──
    from app.blueprints.auth import auth_bp
    from app.blueprints.public import public_bp
    from app.blueprints.client import client_bp
    from app.blueprints.admin import admin_bp
    from app.blueprints.api import api_bp

    app.register_blueprint(public_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(client_bp, url_prefix="/portal")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(api_bp, url_prefix="/api")

    # ── User Loader ──
    from app.models.user import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    # ── Health Check ──
    @app.route("/health")
    def health():
        return jsonify(status="healthy", service="readypackets-portal"), 200

    # ── Security Logging Middleware ──
    @app.before_request
    def log_request():
        app.logger.info(
            "REQUEST | %s %s | IP: %s | UA: %s",
            request.method,
            request.path,
            request.remote_addr,
            request.headers.get("User-Agent", "unknown")[:100],
        )

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        return response

    # ── Create DB tables ──
    with app.app_context():
        from app.models import user, order, document, notification, audit_log, questionnaire, message
        db.create_all()

    return app


def setup_logging(app):
    """Configure comprehensive logging for security and operations."""
    log_dir = os.path.join(os.path.dirname(__file__), "logs")
    os.makedirs(log_dir, exist_ok=True)

    log_level = getattr(logging, os.getenv("LOG_LEVEL", "INFO"))

    # Application log
    app_handler = RotatingFileHandler(
        os.path.join(log_dir, "app.log"), maxBytes=10_000_000, backupCount=10
    )
    app_handler.setFormatter(
        logging.Formatter(
            "[%(asctime)s] %(levelname)s in %(module)s: %(message)s"
        )
    )
    app_handler.setLevel(log_level)

    # Security log (separate)
    sec_handler = RotatingFileHandler(
        os.path.join(log_dir, "security.log"), maxBytes=10_000_000, backupCount=20
    )
    sec_handler.setFormatter(
        logging.Formatter(
            "[%(asctime)s] SECURITY | %(message)s"
        )
    )
    sec_handler.setLevel(logging.WARNING)

    # Audit log
    audit_handler = RotatingFileHandler(
        os.path.join(log_dir, "audit.log"), maxBytes=10_000_000, backupCount=30
    )
    audit_handler.setFormatter(
        logging.Formatter("[%(asctime)s] AUDIT | %(message)s")
    )

    app.logger.addHandler(app_handler)
    app.logger.addHandler(sec_handler)
    app.logger.addHandler(audit_handler)
    app.logger.setLevel(log_level)

    # Also set up a dedicated security logger
    security_logger = logging.getLogger("security")
    security_logger.addHandler(sec_handler)
    security_logger.setLevel(logging.INFO)
