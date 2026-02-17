"""ReadyPackets Portal — Test Suite."""
import pytest


def test_health_check():
    """Verify app factory creates a working app."""
    import os
    os.environ.setdefault("SECRET_KEY", "test-key")
    os.environ.setdefault("DATABASE_URL", "sqlite:///test.db")
    os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

    from app import create_app
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})

    with app.test_client() as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json["status"] == "healthy"


def test_home_page():
    """Verify public home page loads."""
    import os
    os.environ.setdefault("SECRET_KEY", "test-key")
    os.environ.setdefault("DATABASE_URL", "sqlite:///test.db")

    from app import create_app
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})

    with app.test_client() as client:
        response = client.get("/")
        assert response.status_code == 200
