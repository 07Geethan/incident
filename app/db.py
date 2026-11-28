"""SQLite connection lifecycle and schema initialization helpers."""

from __future__ import annotations

import os
import sqlite3
from typing import Optional

from flask import Flask, current_app, g


def _apply_schema(conn: sqlite3.Connection) -> None:
    """Execute schema.sql idempotently on the given SQLite connection."""
    with current_app.open_resource("schema.sql") as schema_file:
        conn.executescript(schema_file.read().decode("utf-8"))


def get_db() -> sqlite3.Connection:
    """Return the request-scoped SQLite connection, opening it if needed."""
    if "db" not in g:
        db_path = current_app.config["DATABASE"]
        needs_init = db_path != ":memory:" and not os.path.exists(db_path)
        if db_path != ":memory:":
            db_dir = os.path.dirname(os.path.abspath(db_path))
            if db_dir:
                os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        g.db = conn
        if needs_init:
            _apply_schema(conn)
    return g.db


def close_db(error: Optional[BaseException] = None) -> None:
    """Close the request-scoped SQLite connection if open."""
    del error
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Initialize database tables and indexes idempotently from schema.sql."""
    _apply_schema(get_db())


def init_app(app: Flask) -> None:
    """Register database teardown hook and ensure schema exists on startup."""
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
