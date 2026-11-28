"""Comprehensive tests for IncidentOps routes, validation, persistence, security, and API."""

from __future__ import annotations

import importlib
import tempfile

from app import create_app


def _create_html_case(
    client,
    *,
    title: str = "Brute-force SSH attempts",
    description: str = "Multiple failed SSH logins observed on bastion-01.",
    severity: str = "High",
    status: str = "Open",
    assignee: str = "",
    follow_redirects: bool = False,
):
    return client.post(
        "/cases/new",
        data={
            "title": title,
            "description": description,
            "severity": severity,
            "status": status,
            "assignee": assignee,
        },
        follow_redirects=follow_redirects,
    )


def test_dashboard_empty_state_and_security_headers(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Incident Response Dashboard" in body
    assert "No matching incident cases" in body
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("Referrer-Policy") == "no-referrer"


def test_create_case_and_detail_view(client):
    resp = _create_html_case(
        client,
        title="Malware beacon detected on workstation-42",
        description="Outbound TLS connection to known C2 IP 198.51.100.77.",
        severity="Critical",
        status="Open",
        assignee="Jordan Reyes",
    )
    assert resp.status_code == 302
    assert "/cases/1" in resp.headers["Location"]

    detail = client.get("/cases/1")
    assert detail.status_code == 200
    html = detail.get_data(as_text=True)
    assert "INC-0001" in html
    assert "Malware beacon detected on workstation-42" in html
    assert "Critical" in html
    assert "Jordan Reyes" in html
    assert "Case created with severity Critical, status Open, assigned to Jordan Reyes" in html


def test_create_case_server_side_validation(client):
    cases = [
        # Blank title
        {
            "title": "   ",
            "description": "Valid description",
            "severity": "High",
            "status": "Open",
            "expected": "Title is required.",
        },
        # Blank description
        {
            "title": "Valid title",
            "description": "   ",
            "severity": "High",
            "status": "Open",
            "expected": "Description is required.",
        },
        # Invalid severity
        {
            "title": "Valid title",
            "description": "Valid description",
            "severity": "Extreme",
            "status": "Open",
            "expected": "Severity must be one of:",
        },
        # Invalid status
        {
            "title": "Valid title",
            "description": "Valid description",
            "severity": "High",
            "status": "Archived",
            "expected": "Status must be one of:",
        },
        # Overly long title
        {
            "title": "A" * 201,
            "description": "Valid description",
            "severity": "Low",
            "status": "Open",
            "expected": "Title must be 200 characters or fewer.",
        },
        # Overly long assignee
        {
            "title": "Valid title",
            "description": "Valid description",
            "severity": "Low",
            "status": "Open",
            "assignee": "B" * 121,
            "expected": "Assignee must be 120 characters or fewer.",
        },
    ]

    for payload in cases:
        expected = payload.pop("expected")
        resp = client.post("/cases/new", data=payload)
        assert resp.status_code == 400
        assert expected in resp.get_data(as_text=True)

    # Confirm nothing invalid was inserted
    assert client.get("/api/stats").get_json()["total"] == 0


def test_dashboard_counts_and_filters(client):
    _create_html_case(client, title="Case One Open", severity="Critical", status="Open", assignee="Alice", follow_redirects=True)
    _create_html_case(client, title="Case Two Investigating", severity="High", status="Investigating", assignee="Bob", follow_redirects=True)
    _create_html_case(client, title="Case Three Resolved", severity="Medium", status="Resolved", assignee="Alice", follow_redirects=True)
    _create_html_case(client, title="Case Four Closed", severity="Low", status="Closed", assignee="Cara", follow_redirects=True)

    stats = client.get("/api/stats").get_json()
    assert stats == {
        "total": 4,
        "open_total": 3,
        "closed_total": 1,
        "by_severity": {"Critical": 1, "High": 1, "Medium": 1, "Low": 1},
        "by_status": {"Open": 1, "Investigating": 1, "Resolved": 1, "Closed": 1},
    }

    # Open filter excludes Closed
    open_html = client.get("/?filter=open").get_data(as_text=True)
    assert "Case One Open" in open_html
    assert "Case Two Investigating" in open_html
    assert "Case Three Resolved" in open_html
    assert "Case Four Closed" not in open_html
    assert [c["title"] for c in client.get("/api/cases?filter=open").get_json()["cases"]] != []
    assert all(
        c["status"] != "Closed"
        for c in client.get("/api/cases?filter=open").get_json()["cases"]
    )

    # Closed filter shows only Closed
    closed_html = client.get("/?filter=closed").get_data(as_text=True)
    assert "Case Four Closed" in closed_html
    assert "Case One Open" not in closed_html
    assert "Case Two Investigating" not in closed_html
    closed_api = client.get("/api/cases?filter=closed").get_json()["cases"]
    assert [c["title"] for c in closed_api] == ["Case Four Closed"]

    # Status and severity filters
    inv_html = client.get("/?status=Investigating").get_data(as_text=True)
    assert "Case Two Investigating" in inv_html
    assert "Case One Open" not in inv_html

    crit_html = client.get("/?severity=Critical").get_data(as_text=True)
    assert "Case One Open" in crit_html
    assert "Case Two Investigating" not in crit_html

    # Text search across assignee/title/description
    search_html = client.get("/?q=Alice").get_data(as_text=True)
    assert "Case One Open" in search_html
    assert "Case Three Resolved" in search_html
    assert "Case Two Investigating" not in search_html

    # Invalid filter params fall back safely without 500
    safe_resp = client.get("/?filter=unknown&status=Nope&severity=Bogus")
    assert safe_resp.status_code == 200
    assert "Case One Open" in safe_resp.get_data(as_text=True)


def test_edit_triage_notes_and_activity_history(client):
    _create_html_case(
        client,
        title="Phishing email reported",
        description="User reported suspicious invoice attachment.",
        severity="Medium",
        status="Open",
        assignee="",
    )

    # Full edit GET and POST
    edit_page = client.get("/cases/1/edit")
    assert edit_page.status_code == 200

    bad_edit = client.post(
        "/cases/1/edit",
        data={
            "title": "",
            "description": "Updated description",
            "severity": "InvalidSev",
            "status": "Open",
            "assignee": "Samira",
        },
    )
    assert bad_edit.status_code == 400
    bad_html = bad_edit.get_data(as_text=True)
    assert "Title is required." in bad_html
    assert "Severity must be one of:" in bad_html

    good_edit = client.post(
        "/cases/1/edit",
        data={
            "title": "Phishing email reported - finance group",
            "description": "User reported suspicious macro-enabled invoice attachment.",
            "severity": "High",
            "status": "Investigating",
            "assignee": "Samira Patel",
        },
        follow_redirects=True,
    )
    assert good_edit.status_code == 200
    html = good_edit.get_data(as_text=True)
    assert "Phishing email reported - finance group" in html
    assert "Severity changed from Medium to High" in html
    assert "Status changed from Open to Investigating" in html
    assert "Assigned to Samira Patel" in html
    assert "Case title or description updated" in html

    # Invalid triage status returns 400
    bad_triage = client.post(
        "/cases/1/triage",
        data={"assignee": "Samira Patel", "status": "NotAStatus"},
    )
    assert bad_triage.status_code == 400
    assert "Status must be one of:" in bad_triage.get_data(as_text=True)

    # Invalid note returns 400
    bad_note = client.post(
        "/cases/1/notes",
        data={"note_type": "InvalidType", "author": "", "content": "  "},
    )
    assert bad_note.status_code == 400
    bad_note_html = bad_note.get_data(as_text=True)
    assert "Note content is required." in bad_note_html
    assert "Note type must be one of:" in bad_note_html

    # Valid note defaults author to assignee if blank
    good_note = client.post(
        "/cases/1/notes",
        data={
            "note_type": "Evidence",
            "author": "",
            "content": "SHA256: e3b0c44298fc1c149afbf4c8996fb924",
        },
        follow_redirects=True,
    )
    assert good_note.status_code == 200
    note_html = good_note.get_data(as_text=True)
    assert "SHA256: e3b0c44298fc1c149afbf4c8996fb924" in note_html
    assert "Evidence added by Samira Patel" in note_html


def test_missing_case_ids_and_invalid_methods(client):
    assert client.get("/cases/9999").status_code == 404
    assert client.get("/cases/9999/edit").status_code == 404
    assert client.post("/cases/9999/edit", data={}).status_code == 404
    assert client.post("/cases/9999/triage", data={"status": "Closed"}).status_code == 404
    assert client.post("/cases/9999/notes", data={"content": "test"}).status_code == 404
    assert client.get("/cases/abc").status_code == 404

    api_404 = client.get("/api/cases/9999")
    assert api_404.status_code == 404
    assert api_404.get_json()["error"] == "Case not found."

    assert client.put("/api/cases/9999", json={}).status_code == 404
    assert client.post("/api/cases/9999/notes", json={}).status_code == 404

    # State-changing endpoints must reject GET
    _create_html_case(client)
    assert client.get("/cases/1/triage").status_code == 405
    assert client.get("/cases/1/notes").status_code == 405


def test_xss_escaping_and_sql_injection_safety(client):
    xss_title = '<script>alert("xss-title")</script>'
    xss_desc = '<img src=x onerror=alert("xss-desc")>'
    sqli_assignee = "admin' OR '1'='1'; DROP TABLE cases; --"
    xss_note = "<script>fetch('http://evil.example')</script>"

    _create_html_case(
        client,
        title=xss_title,
        description=xss_desc,
        severity="High",
        status="Open",
        assignee=sqli_assignee,
    )
    client.post(
        "/cases/1/notes",
        data={"note_type": "Evidence", "author": "<b>Analyst</b>", "content": xss_note},
    )

    dash_html = client.get("/").get_data(as_text=True)
    assert xss_title not in dash_html
    assert "&lt;script&gt;alert(&#34;xss-title&#34;)&lt;/script&gt;" in dash_html

    detail_html = client.get("/cases/1").get_data(as_text=True)
    assert xss_title not in detail_html
    assert xss_desc not in detail_html
    assert xss_note not in detail_html
    assert "<b>Analyst</b>" not in detail_html
    assert "&lt;script&gt;fetch(&#39;http://evil.example&#39;)&lt;/script&gt;" in detail_html
    assert "DROP TABLE cases" in detail_html

    # SQL injection search string with wildcards is handled literally and safely
    sqli_search = client.get("/?q=%27%20OR%201%3D1%20--%20%25_%5C")
    assert sqli_search.status_code == 200
    assert client.get("/api/stats").get_json()["total"] == 1


def test_optional_json_rest_api_and_persistence(client, db_path):
    # Invalid JSON body rejected
    bad_body = client.post("/api/cases", data="not-json", content_type="application/json")
    assert bad_body.status_code == 400

    # Validation errors returned as JSON
    bad_fields = client.post("/api/cases", json={"title": "", "severity": "Invalid"})
    assert bad_fields.status_code == 400
    assert "errors" in bad_fields.get_json()

    # Create via API
    created = client.post(
        "/api/cases",
        json={
            "title": "API-created S3 bucket misconfiguration",
            "description": "Public read ACL detected on logs-archive bucket.",
            "severity": "High",
        },
    )
    assert created.status_code == 201
    case_json = created.get_json()
    assert case_json["status"] == "Open"
    assert case_json["code"] == "INC-0001"

    # PATCH update
    patched = client.patch(
        "/api/cases/1",
        json={"assignee": "Devon Cruz", "status": "Investigating"},
    )
    assert patched.status_code == 200
    assert patched.get_json()["status"] == "Investigating"
    assert patched.get_json()["assignee"] == "Devon Cruz"

    # Add note via API
    note_resp = client.post(
        "/api/cases/1/notes",
        json={"note_type": "Action", "content": "Blocked public ACL via bucket policy."},
    )
    assert note_resp.status_code == 201
    assert note_resp.get_json()["author"] == "Devon Cruz"

    # Simulate app restart against same SQLite DB
    restarted_app = create_app({"TESTING": True, "DATABASE": db_path})
    restarted_client = restarted_app.test_client()

    fetched = restarted_client.get("/api/cases/1")
    assert fetched.status_code == 200
    data = fetched.get_json()
    assert data["title"] == "API-created S3 bucket misconfiguration"
    assert data["status"] == "Investigating"
    assert len(data["notes"]) == 1
    assert len(data["activity"]) >= 3


def test_ui_assets_theme_toggle_initials_and_lifecycle_stepper(client):
    css_resp = client.get("/static/style.css")
    assert css_resp.status_code == 200
    assert "--bg-canvas" in css_resp.get_data(as_text=True)

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200
    assert "incidentops-theme" in js_resp.get_data(as_text=True)

    _create_html_case(
        client,
        title="Credential stuffing on SSO portal",
        description="Spike in failed logins across 18 accounts.",
        severity="High",
        status="Open",
        assignee="Maya Lin",
        follow_redirects=True,
    )

    dash_html = client.get("/").get_data(as_text=True)
    assert 'id="theme-toggle"' in dash_html
    assert "Total Cases" in dash_html
    assert "Critical &amp; High" in dash_html
    assert "ML" in dash_html

    detail_html = client.get("/cases/1").get_data(as_text=True)
    assert "Response Lifecycle" in detail_html
    assert 'aria-current="step"' in detail_html

    # One-click stage transition via lifecycle stepper POST
    step_resp = client.post(
        "/cases/1/triage",
        data={"assignee": "Maya Lin", "status": "Resolved"},
        follow_redirects=True,
    )
    assert step_resp.status_code == 200
    step_html = step_resp.get_data(as_text=True)
    assert "Status changed from Open to Resolved" in step_html
    assert 'class="stage-btn is-done"' in step_html


def test_vercel_entrypoint_and_tmp_database(monkeypatch, tmp_path):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_PATH", raising=False)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    vercel_app = create_app()
    assert vercel_app.config["DATABASE"] == str(tmp_path / "incident.db")

    v_client = vercel_app.test_client()
    assert v_client.get("/").status_code == 200
    assert v_client.get("/static/style.css").status_code == 200
    assert v_client.get("/static/app.js").status_code == 200

    created = v_client.post(
        "/api/cases",
        json={
            "title": "Vercel serverless smoke check",
            "description": "Verify SQLite initialization under /tmp on Vercel.",
            "severity": "Medium",
        },
    )
    assert created.status_code == 201
    fetched = v_client.get("/api/cases/1")
    assert fetched.status_code == 200
    assert fetched.get_json()["title"] == "Vercel serverless smoke check"

    # Verify main.py exports a callable Flask WSGI app for Vercel zero-config runtime
    import main as vercel_entry

    vercel_entry = importlib.reload(vercel_entry)
    assert callable(vercel_entry.app)
    entry_client = vercel_entry.app.test_client()
    stats_resp = entry_client.get("/api/stats")
    assert stats_resp.status_code == 200
    assert stats_resp.get_json()["total"] == 1


