<img src="assets/icon.svg" width="64" height="64" alt="">

# IncidentOps — Security Incident Response & Case Management System

A local full-stack web application built with **Python Flask**, **SQLite**, **HTML/CSS**, and **Jinja templates** demonstrating a realistic Security Operations Center (SOC) incident lifecycle from initial triage through closure and database persistence across restarts.

> **Local Prototype Notice:** This application is built for local development and demonstration only. Authentication, role-based access control (RBAC), CSRF protection, and production WSGI/TLS deployment are **not** implemented and are left as future work.

## Architecture

```text
Browser ──▶ Flask Routes (HTML & /api JSON) ──▶ Validation & Business Logic ──▶ SQLite ──▶ Rendered Jinja Dashboard
```

- **Presentation (`app/templates/`, `app/static/style.css`)**: Jinja2 templates with automatic HTML escaping and a responsive SOC operations interface.
- **Routing (`app/routes.py`, `app/api.py`)**: Server-rendered HTML routes (`GET`/`POST`) plus optional JSON REST endpoints under `/api/`.
- **Validation & Domain Logic (`app/models.py`)**: Strict server-side input validation, parameterized SQL queries (`?`), filtered queries, and automatic audit logging.
- **Persistence (`app/db.py`, `app/schema.sql`)**: SQLite database stored on disk (default `instance/incident.db`, configurable via `DATABASE_PATH`) with foreign-key enforcement (`PRAGMA foreign_keys = ON`).

## Database Schema

- **`cases`**: `id`, `title`, `description`, `severity` (`Critical`, `High`, `Medium`, `Low`), `status` (`Open`, `Investigating`, `Resolved`, `Closed`), `assignee`, `created_at`, `updated_at`.
- **`notes`**: `id`, `case_id` (FK to `cases.id`), `author`, `note_type` (`Note`, `Evidence`, `Action`), `content`, `created_at`.
- **`activity_logs`**: `id`, `case_id` (FK to `cases.id`), `event_type`, `actor`, `details`, `created_at`.

## Setup & Running Locally

### Using `uv` (recommended)

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python run.py
```

### Using standard `venv` / `pip`

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Open `http://127.0.0.1:5000` in your browser. Optional environment variables:

- `DATABASE_PATH`: Path to SQLite file (defaults to `instance/incident.db`).
- `HOST`: Bind host (defaults to `127.0.0.1`).
- `PORT`: Bind port (defaults to `5000`).

## Running Automated Tests

```bash
.venv/bin/pytest -v
```

## Expected Demonstration Walkthrough

1. Click **+ New Case** and create a suspicious-login incident (e.g., *Suspicious Impossible-Travel Login*, severity `High`, status `Open`).
2. On the case detail page, use **Triage & Assignment** to assign an analyst (e.g., `Maya Lin`) and move status to `Investigating`.
3. Under **Investigation Notes & Evidence**, add an `Evidence` entry (e.g., anomalous login IP, ASN, MFA denial details).
4. Transition the case through `Resolved` and `Closed` (or update via **Edit Case Details**).
5. Stop `run.py` (`Ctrl+C`), restart `.venv/bin/python run.py`, and filter by **Closed Cases** on the dashboard — the case, analyst assignment, evidence note, and full activity history persist in SQLite.

## Optional JSON REST Endpoints

- `GET /api/stats` — Summary counts by open/closed, severity, and status.
- `GET /api/cases` — List cases with optional `?filter=all|open|closed`, `?status=`, `?severity=`, `?q=`.
- `POST /api/cases` — Create a case (`201`).
- `GET /api/cases/<id>` — Fetch case details, notes, and activity history (`200` / `404`).
- `PUT /api/cases/<id>`, `PATCH /api/cases/<id>` — Update an existing case (`200` / `400` / `404`).
- `POST /api/cases/<id>/notes` — Append an investigation note or evidence item (`201` / `400` / `404`).
