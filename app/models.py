"""Domain validation, query helpers, and persistence operations for incidents."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

ALLOWED_SEVERITIES: tuple[str, ...] = ("Critical", "High", "Medium", "Low")
ALLOWED_STATUSES: tuple[str, ...] = ("Open", "Investigating", "Resolved", "Closed")
ALLOWED_NOTE_TYPES: tuple[str, ...] = ("Note", "Evidence", "Action")
ALLOWED_SCOPE_FILTERS: tuple[str, ...] = ("all", "open", "closed")

MAX_TITLE_LEN = 200
MAX_DESCRIPTION_LEN = 5000
MAX_ASSIGNEE_LEN = 120
MAX_AUTHOR_LEN = 120
MAX_NOTE_CONTENT_LEN = 5000


def utc_now_iso() -> str:
    """Return the current UTC time formatted as ISO-8601 without fractional seconds."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_case_code(case_id: int) -> str:
    """Format a numeric case ID into a readable incident code like INC-0001."""
    return f"INC-{int(case_id):04d}"


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards so user queries match literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _extract_str(
    data: Mapping[str, Any],
    field: str,
    errors: dict[str, str],
) -> Optional[str]:
    """Extract and strip a string field, recording a validation error on non-strings."""
    raw = data.get(field)
    if raw is None:
        return ""
    if not isinstance(raw, str):
        errors[field] = f"{field.replace('_', ' ').capitalize()} must be text."
        return None
    return raw.strip()


def validate_case_input(
    data: Mapping[str, Any],
    *,
    is_create: bool = False,
) -> tuple[dict[str, str], dict[str, str]]:
    """Validate case fields from an HTML form or JSON payload."""
    errors: dict[str, str] = {}

    title = _extract_str(data, "title", errors)
    if title is not None:
        if not title:
            errors["title"] = "Title is required."
        elif len(title) > MAX_TITLE_LEN:
            errors["title"] = f"Title must be {MAX_TITLE_LEN} characters or fewer."

    description = _extract_str(data, "description", errors)
    if description is not None:
        if not description:
            errors["description"] = "Description is required."
        elif len(description) > MAX_DESCRIPTION_LEN:
            errors["description"] = (
                f"Description must be {MAX_DESCRIPTION_LEN} characters or fewer."
            )

    severity = _extract_str(data, "severity", errors)
    if severity is not None:
        if not severity:
            errors["severity"] = "Severity is required."
        elif severity not in ALLOWED_SEVERITIES:
            errors["severity"] = (
                f"Severity must be one of: {', '.join(ALLOWED_SEVERITIES)}."
            )

    if is_create and data.get("status") is None:
        status: Optional[str] = "Open"
    else:
        status = _extract_str(data, "status", errors)
        if status is not None and status not in ALLOWED_STATUSES:
            errors["status"] = (
                f"Status must be one of: {', '.join(ALLOWED_STATUSES)}."
            )

    assignee = _extract_str(data, "assignee", errors)
    if assignee is not None and len(assignee) > MAX_ASSIGNEE_LEN:
        errors["assignee"] = (
            f"Assignee must be {MAX_ASSIGNEE_LEN} characters or fewer."
        )

    cleaned = {
        "title": title or "",
        "description": description or "",
        "severity": severity or "",
        "status": status or "Open",
        "assignee": assignee or "",
    }
    return cleaned, errors


def validate_triage_input(
    data: Mapping[str, Any],
    current_case: Mapping[str, Any],
    *,
    allow_partial: bool = False,
) -> tuple[dict[str, str], dict[str, str]]:
    """Validate quick triage assignment and status updates."""
    errors: dict[str, str] = {}

    if allow_partial and "status" not in data:
        status: Optional[str] = str(current_case["status"])
    else:
        status = _extract_str(data, "status", errors)
        if status is not None and status not in ALLOWED_STATUSES:
            errors["status"] = (
                f"Status must be one of: {', '.join(ALLOWED_STATUSES)}."
            )

    if allow_partial and "assignee" not in data:
        assignee: Optional[str] = str(current_case["assignee"])
    else:
        assignee = _extract_str(data, "assignee", errors)
        if assignee is not None and len(assignee) > MAX_ASSIGNEE_LEN:
            errors["assignee"] = (
                f"Assignee must be {MAX_ASSIGNEE_LEN} characters or fewer."
            )

    cleaned = {
        "status": status or str(current_case["status"]),
        "assignee": assignee if assignee is not None else "",
    }
    return cleaned, errors


def validate_note_input(
    data: Mapping[str, Any],
    default_author: str = "",
) -> tuple[dict[str, str], dict[str, str]]:
    """Validate investigation note / evidence submission fields."""
    errors: dict[str, str] = {}

    content = _extract_str(data, "content", errors)
    if content is not None:
        if not content:
            errors["content"] = "Note content is required."
        elif len(content) > MAX_NOTE_CONTENT_LEN:
            errors["content"] = (
                f"Note content must be {MAX_NOTE_CONTENT_LEN} characters or fewer."
            )

    if data.get("note_type") is None:
        note_type: Optional[str] = "Note"
    else:
        note_type = _extract_str(data, "note_type", errors)
        if note_type is not None and note_type not in ALLOWED_NOTE_TYPES:
            errors["note_type"] = (
                f"Note type must be one of: {', '.join(ALLOWED_NOTE_TYPES)}."
            )

    author = _extract_str(data, "author", errors)
    if author is not None:
        if not author:
            author = default_author.strip() or "SOC Analyst"
        if len(author) > MAX_AUTHOR_LEN:
            errors["author"] = (
                f"Author must be {MAX_AUTHOR_LEN} characters or fewer."
            )

    cleaned = {
        "content": content or "",
        "note_type": note_type or "Note",
        "author": author or "SOC Analyst",
    }
    return cleaned, errors


def _serialize_case(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite case row into a plain serializable dictionary."""
    keys = row.keys()
    item: dict[str, Any] = {
        "id": row["id"],
        "code": format_case_code(row["id"]),
        "title": row["title"],
        "description": row["description"],
        "severity": row["severity"],
        "status": row["status"],
        "assignee": row["assignee"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if "note_count" in keys:
        item["note_count"] = row["note_count"]
    return item


def _serialize_note(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite note row into a plain dictionary."""
    return {
        "id": row["id"],
        "case_id": row["case_id"],
        "author": row["author"],
        "note_type": row["note_type"],
        "content": row["content"],
        "created_at": row["created_at"],
    }


def _serialize_activity(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite activity row into a plain dictionary."""
    return {
        "id": row["id"],
        "case_id": row["case_id"],
        "event_type": row["event_type"],
        "actor": row["actor"],
        "details": row["details"],
        "created_at": row["created_at"],
    }


def get_dashboard_counts(db: sqlite3.Connection) -> dict[str, Any]:
    """Compute overall case totals and breakdowns by severity and status."""
    by_status = {status: 0 for status in ALLOWED_STATUSES}
    by_severity = {severity: 0 for severity in ALLOWED_SEVERITIES}

    for row in db.execute(
        "SELECT status, COUNT(*) AS cnt FROM cases GROUP BY status"
    ).fetchall():
        if row["status"] in by_status:
            by_status[row["status"]] = row["cnt"]

    for row in db.execute(
        "SELECT severity, COUNT(*) AS cnt FROM cases GROUP BY severity"
    ).fetchall():
        if row["severity"] in by_severity:
            by_severity[row["severity"]] = row["cnt"]

    total = sum(by_status.values())
    closed_total = by_status["Closed"]
    open_total = total - closed_total

    return {
        "total": total,
        "open_total": open_total,
        "closed_total": closed_total,
        "by_severity": by_severity,
        "by_status": by_status,
    }


def list_cases(
    db: sqlite3.Connection,
    *,
    scope: str = "all",
    status: Optional[str] = None,
    severity: Optional[str] = None,
    query: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Return cases matching optional scope, status, severity, and text filters."""
    clauses: list[str] = []
    params: list[Any] = []

    if scope == "open":
        clauses.append("c.status != ?")
        params.append("Closed")
    elif scope == "closed":
        clauses.append("c.status = ?")
        params.append("Closed")

    if status and status in ALLOWED_STATUSES:
        clauses.append("c.status = ?")
        params.append(status)

    if severity and severity in ALLOWED_SEVERITIES:
        clauses.append("c.severity = ?")
        params.append(severity)

    cleaned_query = (query or "").strip()
    if cleaned_query:
        pattern = f"%{_escape_like(cleaned_query)}%"
        clauses.append(
            "(c.title LIKE ? ESCAPE '\\' "
            "OR c.description LIKE ? ESCAPE '\\' "
            "OR c.assignee LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT
            c.id,
            c.title,
            c.description,
            c.severity,
            c.status,
            c.assignee,
            c.created_at,
            c.updated_at,
            COUNT(n.id) AS note_count
        FROM cases c
        LEFT JOIN notes n ON n.case_id = c.id
        {where_sql}
        GROUP BY c.id
        ORDER BY c.updated_at DESC, c.id DESC
    """
    rows = db.execute(sql, params).fetchall()
    return [_serialize_case(row) for row in rows]


def get_case(db: sqlite3.Connection, case_id: int) -> Optional[dict[str, Any]]:
    """Fetch a single case by ID or return None if not found."""
    row = db.execute(
        """
        SELECT
            c.id,
            c.title,
            c.description,
            c.severity,
            c.status,
            c.assignee,
            c.created_at,
            c.updated_at,
            (SELECT COUNT(*) FROM notes n WHERE n.case_id = c.id) AS note_count
        FROM cases c
        WHERE c.id = ?
        """,
        (case_id,),
    ).fetchone()
    if row is None:
        return None
    return _serialize_case(row)


def get_case_notes(db: sqlite3.Connection, case_id: int) -> list[dict[str, Any]]:
    """Return chronological investigation notes for a case."""
    rows = db.execute(
        """
        SELECT id, case_id, author, note_type, content, created_at
        FROM notes
        WHERE case_id = ?
        ORDER BY created_at ASC, id ASC
        """,
        (case_id,),
    ).fetchall()
    return [_serialize_note(row) for row in rows]


def get_case_activity(db: sqlite3.Connection, case_id: int) -> list[dict[str, Any]]:
    """Return reverse-chronological activity audit events for a case."""
    rows = db.execute(
        """
        SELECT id, case_id, event_type, actor, details, created_at
        FROM activity_logs
        WHERE case_id = ?
        ORDER BY created_at DESC, id DESC
        """,
        (case_id,),
    ).fetchall()
    return [_serialize_activity(row) for row in rows]


def record_activity(
    db: sqlite3.Connection,
    case_id: int,
    event_type: str,
    details: str,
    actor: str = "System",
    timestamp: Optional[str] = None,
) -> None:
    """Insert an activity log entry inside the current transaction."""
    created_at = timestamp or utc_now_iso()
    db.execute(
        """
        INSERT INTO activity_logs (case_id, event_type, actor, details, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (case_id, event_type, actor, details, created_at),
    )


def create_case(
    db: sqlite3.Connection,
    cleaned: Mapping[str, str],
    actor: str = "Analyst",
) -> dict[str, Any]:
    """Create a new incident case, log creation activity, and commit."""
    now = utc_now_iso()
    cursor = db.execute(
        """
        INSERT INTO cases (title, description, severity, status, assignee, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cleaned["title"],
            cleaned["description"],
            cleaned["severity"],
            cleaned["status"],
            cleaned["assignee"],
            now,
            now,
        ),
    )
    case_id = int(cursor.lastrowid)
    assignee_note = (
        f", assigned to {cleaned['assignee']}" if cleaned["assignee"] else ""
    )
    record_activity(
        db,
        case_id,
        "case_created",
        (
            f"Case created with severity {cleaned['severity']}, "
            f"status {cleaned['status']}{assignee_note}"
        ),
        actor=actor.strip() or cleaned["assignee"] or "Analyst",
        timestamp=now,
    )
    db.commit()
    created = get_case(db, case_id)
    assert created is not None
    return created


def update_case(
    db: sqlite3.Connection,
    case_id: int,
    cleaned: Mapping[str, str],
    actor: Optional[str] = None,
) -> tuple[Optional[dict[str, Any]], bool]:
    """Update an existing case and record granular activity logs if changed."""
    existing = get_case(db, case_id)
    if existing is None:
        return None, False

    new_title = cleaned.get("title", existing["title"])
    new_description = cleaned.get("description", existing["description"])
    new_severity = cleaned.get("severity", existing["severity"])
    new_status = cleaned.get("status", existing["status"])
    new_assignee = cleaned.get("assignee", existing["assignee"])

    changed_fields = (
        new_title != existing["title"]
        or new_description != existing["description"]
        or new_severity != existing["severity"]
        or new_status != existing["status"]
        or new_assignee != existing["assignee"]
    )
    if not changed_fields:
        return existing, False

    now = utc_now_iso()
    event_actor = (
        (actor or "").strip()
        or new_assignee
        or existing["assignee"]
        or "Analyst"
    )

    db.execute(
        """
        UPDATE cases
        SET title = ?, description = ?, severity = ?, status = ?, assignee = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            new_title,
            new_description,
            new_severity,
            new_status,
            new_assignee,
            now,
            case_id,
        ),
    )

    if new_status != existing["status"]:
        record_activity(
            db,
            case_id,
            "status_changed",
            f"Status changed from {existing['status']} to {new_status}",
            actor=event_actor,
            timestamp=now,
        )

    if new_assignee != existing["assignee"]:
        if not existing["assignee"] and new_assignee:
            assignee_msg = f"Assigned to {new_assignee}"
        elif existing["assignee"] and not new_assignee:
            assignee_msg = f"Unassigned (was {existing['assignee']})"
        else:
            assignee_msg = (
                f"Assignee changed from {existing['assignee']} to {new_assignee}"
            )
        record_activity(
            db,
            case_id,
            "assignee_changed",
            assignee_msg,
            actor=event_actor,
            timestamp=now,
        )

    if new_severity != existing["severity"]:
        record_activity(
            db,
            case_id,
            "severity_changed",
            f"Severity changed from {existing['severity']} to {new_severity}",
            actor=event_actor,
            timestamp=now,
        )

    if new_title != existing["title"] or new_description != existing["description"]:
        record_activity(
            db,
            case_id,
            "case_updated",
            "Case title or description updated",
            actor=event_actor,
            timestamp=now,
        )

    db.commit()
    updated = get_case(db, case_id)
    assert updated is not None
    return updated, True


def add_note(
    db: sqlite3.Connection,
    case_id: int,
    cleaned: Mapping[str, str],
) -> Optional[dict[str, Any]]:
    """Attach an investigation note/evidence entry to an existing case."""
    existing = get_case(db, case_id)
    if existing is None:
        return None

    now = utc_now_iso()
    cursor = db.execute(
        """
        INSERT INTO notes (case_id, author, note_type, content, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            case_id,
            cleaned["author"],
            cleaned["note_type"],
            cleaned["content"],
            now,
        ),
    )
    note_id = int(cursor.lastrowid)

    db.execute(
        "UPDATE cases SET updated_at = ? WHERE id = ?",
        (now, case_id),
    )
    record_activity(
        db,
        case_id,
        "note_added",
        f"{cleaned['note_type']} added by {cleaned['author']}",
        actor=cleaned["author"],
        timestamp=now,
    )
    db.commit()

    row = db.execute(
        """
        SELECT id, case_id, author, note_type, content, created_at
        FROM notes
        WHERE id = ?
        """,
        (note_id,),
    ).fetchone()
    assert row is not None
    return _serialize_note(row)
