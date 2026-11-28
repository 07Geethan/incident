"""Server-rendered HTML routes for the SOC incident response workflow."""

from __future__ import annotations

from typing import Any, Optional

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from .db import get_db
from .models import (
    ALLOWED_NOTE_TYPES,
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
    validate_triage_input,
)

web_bp = Blueprint("web", __name__)


def _render_case_detail(
    case_id: int,
    *,
    status_code: int = 200,
    triage_errors: Optional[dict[str, str]] = None,
    triage_form: Optional[dict[str, Any]] = None,
    note_errors: Optional[dict[str, str]] = None,
    note_form: Optional[dict[str, Any]] = None,
):
    """Render the case detail page with current case data and optional form errors."""
    db = get_db()
    case = get_case(db, case_id)
    if case is None:
        abort(404)

    notes = get_case_notes(db, case_id)
    activity = get_case_activity(db, case_id)

    return (
        render_template(
            "case_detail.html",
            case=case,
            notes=notes,
            activity=activity,
            severities=ALLOWED_SEVERITIES,
            statuses=ALLOWED_STATUSES,
            note_types=ALLOWED_NOTE_TYPES,
            triage_errors=triage_errors or {},
            triage_form=triage_form
            or {"assignee": case["assignee"], "status": case["status"]},
            note_errors=note_errors or {},
            note_form=note_form
            or {"note_type": "Note", "author": "", "content": ""},
        ),
        status_code,
    )


@web_bp.get("/")
def dashboard():
    """Render the analyst dashboard with summary metrics and filterable cases."""
    db = get_db()
    raw_scope = request.args.get("filter", "all").strip().lower()
    scope = raw_scope if raw_scope in ALLOWED_SCOPE_FILTERS else "all"

    raw_status = request.args.get("status", "").strip()
    status_filter = raw_status if raw_status in ALLOWED_STATUSES else ""

    raw_severity = request.args.get("severity", "").strip()
    severity_filter = raw_severity if raw_severity in ALLOWED_SEVERITIES else ""

    search_query = request.args.get("q", "").strip()

    counts = get_dashboard_counts(db)
    cases = list_cases(
        db,
        scope=scope,
        status=status_filter or None,
        severity=severity_filter or None,
        query=search_query or None,
    )

    return render_template(
        "dashboard.html",
        cases=cases,
        counts=counts,
        active_filter=scope,
        active_status=status_filter,
        active_severity=severity_filter,
        search_query=search_query,
        severities=ALLOWED_SEVERITIES,
        statuses=ALLOWED_STATUSES,
    )


@web_bp.route("/cases/new", methods=["GET", "POST"])
def new_case():
    """Display the new incident creation form and handle case creation POSTs."""
    if request.method == "GET":
        return render_template(
            "case_form.html",
            form_data={
                "title": "",
                "description": "",
                "severity": "Medium",
                "status": "Open",
                "assignee": "",
            },
            errors={},
            severities=ALLOWED_SEVERITIES,
            statuses=ALLOWED_STATUSES,
        )

    cleaned, errors = validate_case_input(request.form, is_create=True)
    form_data = {
        "title": request.form.get("title", ""),
        "description": request.form.get("description", ""),
        "severity": request.form.get("severity", ""),
        "status": request.form.get("status", "Open"),
        "assignee": request.form.get("assignee", ""),
    }
    if errors:
        return (
            render_template(
                "case_form.html",
                form_data=form_data,
                errors=errors,
                severities=ALLOWED_SEVERITIES,
                statuses=ALLOWED_STATUSES,
            ),
            400,
        )

    db = get_db()
    created = create_case(db, cleaned)
    flash(f"Created case {created['code']}: {created['title']}", "success")
    return redirect(url_for("web.case_detail", case_id=created["id"]))


@web_bp.get("/cases/<int:case_id>")
def case_detail(case_id: int):
    """Render the full incident detail view with notes, triage, and activity history."""
    return _render_case_detail(case_id)


@web_bp.route("/cases/<int:case_id>/edit", methods=["GET", "POST"])
def edit_case(case_id: int):
    """Display and process the full edit form for an existing incident."""
    db = get_db()
    case = get_case(db, case_id)
    if case is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "case_edit.html",
            case=case,
            form_data=case,
            errors={},
            severities=ALLOWED_SEVERITIES,
            statuses=ALLOWED_STATUSES,
        )

    cleaned, errors = validate_case_input(request.form, is_create=False)
    form_data = {
        "id": case["id"],
        "code": case["code"],
        "title": request.form.get("title", ""),
        "description": request.form.get("description", ""),
        "severity": request.form.get("severity", ""),
        "status": request.form.get("status", ""),
        "assignee": request.form.get("assignee", ""),
    }
    if errors:
        return (
            render_template(
                "case_edit.html",
                case=case,
                form_data=form_data,
                errors=errors,
                severities=ALLOWED_SEVERITIES,
                statuses=ALLOWED_STATUSES,
            ),
            400,
        )

    updated, changed = update_case(db, case_id, cleaned)
    assert updated is not None
    flash(
        f"Updated case {updated['code']}." if changed else "No changes made.",
        "success" if changed else "info",
    )
    return redirect(url_for("web.case_detail", case_id=case_id))


@web_bp.post("/cases/<int:case_id>/triage")
def triage_case(case_id: int):
    """Handle quick assignment and status transitions from the case detail page."""
    db = get_db()
    case = get_case(db, case_id)
    if case is None:
        abort(404)

    cleaned, errors = validate_triage_input(request.form, case)
    triage_form = {
        "assignee": request.form.get("assignee", ""),
        "status": request.form.get("status", ""),
    }
    if errors:
        return _render_case_detail(
            case_id,
            status_code=400,
            triage_errors=errors,
            triage_form=triage_form,
        )

    updated, changed = update_case(db, case_id, cleaned)
    assert updated is not None
    flash(
        f"Updated triage state for {updated['code']} ({updated['status']})."
        if changed
        else "Triage state unchanged.",
        "success" if changed else "info",
    )
    return redirect(url_for("web.case_detail", case_id=case_id))


@web_bp.post("/cases/<int:case_id>/notes")
def create_case_note(case_id: int):
    """Attach an investigation note, evidence item, or action log to a case."""
    db = get_db()
    case = get_case(db, case_id)
    if case is None:
        abort(404)

    cleaned, errors = validate_note_input(
        request.form,
        default_author=case["assignee"],
    )
    note_form = {
        "note_type": request.form.get("note_type", "Note"),
        "author": request.form.get("author", ""),
        "content": request.form.get("content", ""),
    }
    if errors:
        return _render_case_detail(
            case_id,
            status_code=400,
            note_errors=errors,
            note_form=note_form,
        )

    note = add_note(db, case_id, cleaned)
    assert note is not None
    flash(f"{note['note_type']} added to {case['code']}.", "success")
    return redirect(url_for("web.case_detail", case_id=case_id))
