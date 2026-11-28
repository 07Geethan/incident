"""Optional JSON REST endpoints for programmatic case management."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from .db import get_db
from .models import (
    ALLOWED_SCOPE_FILTERS,
    ALLOWED_SEVERITIES,
    ALLOWED_STATUSES,
    add_note,
    create_case,
    get_case,
    get_case_activity,
    get_case_notes,
    get_dashboard_counts,
    list_cases,
    update_case,
    validate_case_input,
    validate_note_input,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.get("/stats")
def api_stats():
    """Return overall dashboard counts by status and severity."""
    db = get_db()
    return jsonify(get_dashboard_counts(db)), 200


@api_bp.get("/cases")
def api_list_cases():
    """Return filtered incident cases alongside overall dashboard metrics."""
    db = get_db()
    raw_scope = request.args.get("filter", "all").strip().lower()
    scope = raw_scope if raw_scope in ALLOWED_SCOPE_FILTERS else "all"

    raw_status = request.args.get("status", "").strip()
    status_filter = raw_status if raw_status in ALLOWED_STATUSES else None

    raw_severity = request.args.get("severity", "").strip()
    severity_filter = raw_severity if raw_severity in ALLOWED_SEVERITIES else None

    query = request.args.get("q", "").strip() or None

    return (
        jsonify(
            {
                "cases": list_cases(
                    db,
                    scope=scope,
                    status=status_filter,
                    severity=severity_filter,
                    query=query,
                ),
                "counts": get_dashboard_counts(db),
            }
        ),
        200,
    )


@api_bp.post("/cases")
def api_create_case():
    """Create an incident case from a JSON body."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    cleaned, errors = validate_case_input(payload, is_create=True)
    if errors:
        return jsonify({"errors": errors}), 400

    db = get_db()
    created = create_case(db, cleaned)
    return jsonify(created), 201


@api_bp.get("/cases/<int:case_id>")
def api_get_case(case_id: int):
    """Fetch a single case with its notes and activity history."""
    db = get_db()
    case = get_case(db, case_id)
    if case is None:
        return jsonify({"error": "Case not found."}), 404

    return (
        jsonify(
            {
                **case,
                "notes": get_case_notes(db, case_id),
                "activity": get_case_activity(db, case_id),
            }
        ),
        200,
    )


@api_bp.route("/cases/<int:case_id>", methods=["PUT", "PATCH"])
def api_update_case(case_id: int):
    """Update an existing case via full PUT or partial PATCH JSON payload."""
    db = get_db()
    existing = get_case(db, case_id)
    if existing is None:
        return jsonify({"error": "Case not found."}), 404

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    if request.method == "PATCH":
        candidate = {
            "title": payload["title"] if "title" in payload else existing["title"],
            "description": (
                payload["description"]
                if "description" in payload
                else existing["description"]
            ),
            "severity": (
                payload["severity"] if "severity" in payload else existing["severity"]
            ),
            "status": payload["status"] if "status" in payload else existing["status"],
            "assignee": (
                payload["assignee"] if "assignee" in payload else existing["assignee"]
            ),
        }
    else:
        candidate = payload

    cleaned, errors = validate_case_input(candidate, is_create=False)
    if errors:
        return jsonify({"errors": errors}), 400

    updated, _ = update_case(db, case_id, cleaned)
    return jsonify(updated), 200


@api_bp.post("/cases/<int:case_id>/notes")
def api_add_note(case_id: int):
    """Add an investigation note or evidence record to a case via JSON."""
    db = get_db()
    existing = get_case(db, case_id)
    if existing is None:
        return jsonify({"error": "Case not found."}), 404

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    cleaned, errors = validate_note_input(
        payload,
        default_author=existing["assignee"],
    )
    if errors:
        return jsonify({"errors": errors}), 400

    note = add_note(db, case_id, cleaned)
    return jsonify(note), 201
