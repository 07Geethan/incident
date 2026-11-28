"""Flask application factory for the IncidentOps case management system."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime
from typing import Any, Mapping, Optional

from flask import Flask, jsonify, render_template, request

from . import db, models
from .api import api_bp
from .routes import web_bp

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _format_dt_filter(value: Optional[str]) -> str:
    """Format stored UTC ISO timestamps into readable SOC display strings."""
    if not value:
        return ""
    try:
        dt = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return str(value)


def _initials_filter(name: Optional[str]) -> str:
    """Return 1-2 uppercase initials for an analyst or actor name."""
    cleaned = (name or "").strip()
    if not cleaned:
        return "?"
    parts = [part for part in cleaned.split() if part]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return parts[0][:2].upper()


def _avatar_tone_filter(name: Optional[str]) -> int:
    """Return a deterministic color slot (0..5) for an analyst avatar badge."""
    return sum(ord(ch) for ch in (name or "")) % 6


def create_app(test_config: Optional[Mapping[str, Any]] = None) -> Flask:
    """Create and configure the Flask application instance."""
    is_vercel = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
    flask_kwargs: dict[str, Any] = {
        "static_folder": os.path.join(_PROJECT_ROOT, "public", "static"),
        "static_url_path": "/static",
    }
    if is_vercel:
        flask_kwargs["instance_path"] = os.path.join(
            tempfile.gettempdir(), "incidentops_instance"
        )
    else:
        flask_kwargs["instance_relative_config"] = True

    app = Flask(__name__, **flask_kwargs)

    default_db = os.environ.get("DATABASE_PATH") or (
        os.path.join(tempfile.gettempdir(), "incident.db")
        if is_vercel
        else os.path.join(app.instance_path, "incident.db")
    )
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "local-dev-incident-key"),
        DATABASE=default_db,
    )

    if test_config is not None:
        app.config.from_mapping(test_config)

    db.init_app(app)

    app.jinja_env.filters["format_dt"] = _format_dt_filter
    app.jinja_env.filters["case_code"] = models.format_case_code
    app.jinja_env.filters["initials"] = _initials_filter
    app.jinja_env.filters["avatar_tone"] = _avatar_tone_filter

    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    @app.errorhandler(400)
    def handle_bad_request(error):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Bad request"}), 400
        return (
            render_template(
                "errors/400.html",
                error_code=400,
                error_title="Bad Request",
                error_message=getattr(error, "description", "Invalid request."),
            ),
            400,
        )

    @app.errorhandler(404)
    def handle_not_found(error):
        del error
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found"}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(error):
        del error
        if request.path.startswith("/api/"):
            return jsonify({"error": "Method not allowed"}), 405
        return (
            render_template(
                "errors/400.html",
                error_code=405,
                error_title="Method Not Allowed",
                error_message="This action requires a different HTTP method.",
            ),
            405,
        )

    return app
