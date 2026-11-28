<img src="assets/icon.svg" width="64" height="64" alt="">

# IncidentOps — Security Incident Response & Case Management System

A full-stack web application built with **Python Flask**, **SQLite**, **HTML/CSS**, and **Jinja templates** demonstrating a realistic Security Operations Center (SOC) incident lifecycle from initial triage through closure and database persistence across restarts.

> **Local Prototype Notice:** This application is built for local development and demonstration only. Authentication, role-based access control (RBAC), CSRF protection, and production database/TLS hardening are **not** implemented and are left as future work.

## Architecture

```text
Browser ──▶ Flask Routes (HTML & /api JSON) ──▶ Validation & Business Logic ──▶ SQLite ──▶ Rendered Jinja Dashboard
```

- **Presentation (`app/templates/`, `public/static/style.css`, `public/static/app.js`)**: Jinja2 templates with automatic HTML escaping, dark/light SOC themes, and progressive enhancements.
- **Routing (`app/routes.py`, `app/api.py`, `main.py`)**: Server-rendered HTML routes (`GET`/`POST`), optional JSON REST endpoints under `/api/`, and a zero-config WSGI entrypoint (`main.py`).
- **Validation & Domain Logic (`app/models.py`)**: Strict server-side input validation, parameterized SQL queries (`?`), filtered queries, and automatic audit logging.
- **Persistence (`app/db.py`, `app/schema.sql`)**: SQLite database stored on disk (default `instance/incident.db` locally, or `/tmp/incident.db` when running on Vercel; configurable via `DATABASE_PATH`) with foreign-key enforcement (`PRAGMA foreign_keys = ON`).

## Database Schema

- **`cases`**: `id`, `title`, `description`, `severity` (`Critical`, `High`, `Medium`, `Low`), `status` (`Open`, `Investigating`, `Resolved`, `Closed`), `assignee`, `created_at`, `updated_at`.
- **`notes`**: `id`, `case_id` (FK to `cases.id`), `author`, `note_type` (`Note`, `Evidence`, `Action`), `content`, `created_at`.
- **`activity_logs`**: `id`, `case_id` (FK to `cases.id`), `event_type`, `actor`, `details`, `created_at`.

## Setup & Running Locally

### Using `uv` (recommended)

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python run.py
```

### Using standard `venv` / `pip`

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python run.py
```

Open `http://127.0.0.1:5000` (or `PORT=5001` if macOS AirPlay Receiver occupies port `5000`). Optional environment variables:

- `DATABASE_PATH`: Path to SQLite file (defaults to `instance/incident.db` locally).
- `HOST`: Bind host (defaults to `127.0.0.1`).
- `PORT`: Bind port (defaults to `5000`).

## Running Automated Tests

```bash
.venv/bin/pytest -v
```

## Deploying on Vercel (Python Runtime)

The repository is pre-configured for Vercel's zero-config Flask Python runtime:

- **`main.py`**: Root WSGI entrypoint exposing the Flask `app` instance (`create_app()`) so Vercel preserves original request paths (`/` , `/cases/...`, `/api/...`) without rewrite overrides.
- **`public/static/`**: Serves CSS and JS directly through Vercel's static CDN while remaining available to Flask's `/static/` route locally.
- **`requirements.txt` & `.vercelignore`**: Installs only runtime dependencies (`Flask`) and excludes `.venv`, `tests`, and local SQLite files from the serverless bundle.

> **Serverless Persistence Caveat:** When `VERCEL=1` is set and `DATABASE_PATH` is unset, the app stores SQLite at `<tmp>/incident.db` (`/tmp/incident.db` on Vercel) because `/var/task` is read-only. Serverless `/tmp` storage is ephemeral and not shared across isolated instances or deployments; attach an external database (e.g., Postgres/Turso) for durable cloud persistence.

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
