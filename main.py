"""Vercel Python / WSGI entrypoint for IncidentOps."""

from __future__ import annotations

from app import create_app

app = create_app()
