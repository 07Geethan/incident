"""Pytest fixtures for testing IncidentOps with isolated temporary SQLite databases."""

from __future__ import annotations

import pytest

from app import create_app


@pytest.fixture
def db_path(tmp_path) -> str:
    """Return an isolated per-test SQLite database file path."""
    return str(tmp_path / "test_incident.db")


@pytest.fixture
def app(db_path: str):
    """Create a Flask test application backed by the temporary SQLite database."""
    flask_app = create_app(
        {
            "TESTING": True,
            "DATABASE": db_path,
        }
    )
    return flask_app


@pytest.fixture
def client(app):
    """Return a Flask test client for HTTP route testing."""
    return app.test_client()
