"""Test-only guard for the existing disposable PostgreSQL CI job."""
import os
from django.conf import settings
from django.db import connections

def require_disposable():
    if (getattr(settings, "VORNEQ_ENV", None) != "development"
            or os.environ.get("VORNEQ_QUARANTINE_CI_DB_TEST_MODE") != "DISPOSABLE_DJANGO_TEST_ONLY"
            or any(os.environ.get(k) for k in ("VORNEQ_AI_LEDGER_DATABASE_URL", "AI_LEDGER_DATABASE_URL",
                                                "RENDER", "RENDER_SERVICE_ID", "OPENAI_API_KEY",
                                                "VORNEQ_AI_PRODUCTION_BOUNDED_PILOT"))):
        raise RuntimeError("R3E requires isolated synthetic CI")
    for alias, expected in (("default", "test_vorneq"), ("ai_ledger", "test_vorneq_ai_ledger")):
        connection = connections[alias]
        if (connection.vendor != "postgresql" or connection.settings_dict["NAME"] != expected
                or connection.settings_dict["HOST"] != "postgres"):
            raise RuntimeError("R3E disposable database configuration mismatch")
        with connection.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('fsync'), current_setting('synchronous_commit')")
            if cur.fetchone() != (expected, "on", "on"):
                raise RuntimeError("R3E disposable database durability mismatch")
