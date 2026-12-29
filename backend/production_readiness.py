"""Read-only production deployment gate for CivicResolve.

This module deliberately reports blockers instead of implying that configuring
one environment variable makes the current SQLite/demo-oriented code production-ready.
No secret values, URLs, account identifiers, or connection strings are returned.
"""
from __future__ import annotations

import os
from typing import Mapping

from postgresql_migration import inspect_postgresql_url


def _configured(value: str | None) -> bool:
    return bool((value or "").strip())


def evaluate_readiness(env: Mapping[str, str] | None = None) -> dict:
    values = os.environ if env is None else env
    cors = [item.strip() for item in values.get("CIVICRESOLVE_CORS_ORIGINS", "*").split(",") if item.strip()]
    cors_ok = bool(cors) and "*" not in cors and all(item.startswith("https://") for item in cors)
    pepper = values.get("CIVICRESOLVE_OTP_PEPPER", "")
    redis_configured = _configured(values.get("SESSION_REDIS_URL"))
    gemini_configured = len(values.get("GEMINI_API_KEY", "").strip()) > 15
    postgres = inspect_postgresql_url(values.get("DATABASE_URL"))

    checks = [
        {
            "id": "postgresql_data_layer",
            "ready": False,
            "severity": "critical",
            "detail": "PostgreSQL schema, data-copy and operational rehearsal tooling exist, but the live FastAPI/agent runtime still uses SQLite APIs. Runtime dialect compatibility and a real cutover are not complete.",
        },
        {
            "id": "postgresql_integration_tests",
            "ready": False,
            "severity": "critical",
            "detail": "A disposable PostgreSQL integration test is available, but it must pass in CI or against an authorised test database before release.",
        },
        {
            "id": "exact_https_cors_allowlist",
            "ready": cors_ok,
            "severity": "high",
            "detail": "Exact HTTPS frontend origins are configured." if cors_ok else "Set CIVICRESOLVE_CORS_ORIGINS to the exact HTTPS frontend origin(s); wildcard CORS is not production-safe.",
        },
        {
            "id": "shared_session_store",
            "ready": redis_configured,
            "severity": "high",
            "detail": "A shared session store is configured." if redis_configured else "Configure SESSION_REDIS_URL for shared sessions before multi-worker production use.",
        },
        {
            "id": "otp_pepper",
            "ready": len(pepper) >= 32,
            "severity": "high",
            "detail": "A sufficiently long OTP pepper is configured." if len(pepper) >= 32 else "Set CIVICRESOLVE_OTP_PEPPER to a unique random secret of at least 32 characters.",
        },
        {
            "id": "demo_authentication_removed",
            "ready": False,
            "severity": "critical",
            "detail": "Demo citizen/officer/supervisor login paths and demo credentials remain in the application code and need a production identity-mode change.",
        },
        {
            "id": "gemini_configuration",
            "ready": gemini_configured,
            "severity": "medium",
            "detail": "Gemini API key is configured without exposing its value." if gemini_configured else "GEMINI_API_KEY is not configured.",
        },
        {
            "id": "backup_restore_drill",
            "ready": False,
            "severity": "critical",
            "detail": "A verified live-database backup and successful restore drill must be evidenced outside this application before cutover.",
        },
    ]
    return {
        "overall_ready": all(item["ready"] for item in checks),
        "ready_checks": sum(1 for item in checks if item["ready"]),
        "total_checks": len(checks),
        "checks": checks,
        "database_url_configured": postgres.configured,
        "postgresql_url_valid": postgres.valid,
        "note": "This is a configuration/code preflight, not a certification or proof of production security. Live backup, restore, provider and browser checks require independent verification.",
    }
