"""End-to-end verification of the expected suspicious-login demonstration & restart persistence."""

from __future__ import annotations

from app import create_app


def test_suspicious_login_end_to_end_and_restart_persistence(client, db_path):
    # 1. Create a suspicious-login case
    create_resp = client.post(
        "/cases/new",
        data={
            "title": "Suspicious Impossible-Travel Login for j.doe@corp.local",
            "description": (
                "Identity provider flagged consecutive logins from Toronto (AS577) "
                "and Frankfurt (AS24940) within 11 minutes without VPN."
            ),
            "severity": "High",
            "status": "Open",
            "assignee": "",
        },
        follow_redirects=False,
    )
    assert create_resp.status_code == 302
    assert create_resp.headers["Location"].endswith("/cases/1")

    # 2. Assign it to an analyst and move status to Investigating
    triage_resp = client.post(
        "/cases/1/triage",
        data={
            "assignee": "Maya Lin",
            "status": "Investigating",
        },
        follow_redirects=True,
    )
    assert triage_resp.status_code == 200
    assert "Maya Lin" in triage_resp.get_data(as_text=True)
    assert "Investigating" in triage_resp.get_data(as_text=True)

    # 3. Add investigation evidence
    evidence_text = (
        "Source IP 203.0.113.45 matched known residential proxy exit node; "
        "revoked active OAuth refresh tokens and enforced MFA reset."
    )
    note_resp = client.post(
        "/cases/1/notes",
        data={
            "note_type": "Evidence",
            "author": "Maya Lin",
            "content": evidence_text,
        },
        follow_redirects=True,
    )
    assert note_resp.status_code == 200
    assert evidence_text in note_resp.get_data(as_text=True)

    # 4. Transition status through Resolved to Closed
    resolved_resp = client.post(
        "/cases/1/triage",
        data={"assignee": "Maya Lin", "status": "Resolved"},
        follow_redirects=True,
    )
    assert resolved_resp.status_code == 200

    closed_resp = client.post(
        "/cases/1/triage",
        data={"assignee": "Maya Lin", "status": "Closed"},
        follow_redirects=True,
    )
    assert closed_resp.status_code == 200
    assert "Closed" in closed_resp.get_data(as_text=True)

    # 5. Simulate restarting the application against the same SQLite database file
    restarted_app = create_app({"TESTING": True, "DATABASE": db_path})
    restarted_client = restarted_app.test_client()

    # Dashboard closed filter shows the record; open filter does not
    closed_dash = restarted_client.get("/?filter=closed")
    assert closed_dash.status_code == 200
    closed_html = closed_dash.get_data(as_text=True)
    assert "INC-0001" in closed_html
    assert "Suspicious Impossible-Travel Login for j.doe@corp.local" in closed_html
    assert "Maya Lin" in closed_html

    open_dash = restarted_client.get("/?filter=open")
    assert "Suspicious Impossible-Travel Login for j.doe@corp.local" not in open_dash.get_data(
        as_text=True
    )

    # Detail page and REST API retain case, evidence, and full activity history
    detail_after_restart = restarted_client.get("/cases/1")
    assert detail_after_restart.status_code == 200
    detail_html = detail_after_restart.get_data(as_text=True)
    assert evidence_text in detail_html
    assert "Status changed from Resolved to Closed" in detail_html
    assert "Status changed from Investigating to Resolved" in detail_html
    assert "Evidence added by Maya Lin" in detail_html
    assert "Assigned to Maya Lin" in detail_html

    api_case = restarted_client.get("/api/cases/1").get_json()
    assert api_case["status"] == "Closed"
    assert api_case["assignee"] == "Maya Lin"
    assert len(api_case["notes"]) == 1
    assert api_case["notes"][0]["note_type"] == "Evidence"
    assert len(api_case["activity"]) == 6
