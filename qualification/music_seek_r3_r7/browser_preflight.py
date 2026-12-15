"""Explicit preflight ONLY; does not launch Django tests or install a browser.

Use inside an independently provisioned, network-isolated synthetic LAB.
Expected system identifier must originate from that disposable cluster's
trusted provisioning record, never from a discovery against an unknown DB.
"""
import hashlib
import importlib.metadata
import os
import re
from pathlib import Path

LAB_URL = "postgres://seek_lab:synthetic-seek-lab-only@postgres:5432/seek_browser_lab"
LEDGER_URL = LAB_URL + "_ai_ledger"


def check_environment(env):
    if env.get("VORNEQ_SEEK_BROWSER_LAB") != "DISPOSABLE_SYNTHETIC_ONLY":
        raise RuntimeError("explicit lab consent required")
    if env.get("VORNEQ_ENV") != "development" or env.get("RENDER") or env.get("RENDER_SERVICE_ID"):
        raise RuntimeError("non-live development environment required")
    if env.get("DJANGO_SETTINGS_MODULE", "config.settings") != "config.settings":
        raise RuntimeError("unexpected settings module")
    if env.get("DATABASE_URL") != LAB_URL or env.get("VORNEQ_AI_LEDGER_DATABASE_URL") != LEDGER_URL:
        raise RuntimeError("both database URLs must be exact synthetic LAB identities")
    if not re.fullmatch("[0-9]{1,20}", env.get("SEEK_LAB_PG_SYSTEM_ID", "")):
        raise RuntimeError("independently provisioned cluster identifier required")
    if env.get("SEEK_BROWSER_ENGINE") not in ("chromium", "firefox"):
        raise RuntimeError("explicit browser engine required")
    if not re.fullmatch("[0-9a-f]{64}", env.get("SEEK_BROWSER_SHA256", "")):
        raise RuntimeError("approved browser binary digest required")


def run():
    check_environment(os.environ)
    import psycopg2
    for url, name in ((LAB_URL, "seek_browser_lab"), (LEDGER_URL, "seek_browser_lab_ai_ledger")):
        with psycopg2.connect(url, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), current_user, "
                            "current_setting('server_version_num'), current_setting('fsync'), "
                            "current_setting('synchronous_commit'), current_setting('full_page_writes'), "
                            "(SELECT system_identifier::text FROM pg_control_system())")
                observed = cur.fetchone()
                expected = (name, "seek_lab", "180007", "on", "on", "on",
                            os.environ["SEEK_LAB_PG_SYSTEM_ID"])
                if observed != expected:
                    raise RuntimeError("database identity or durability mismatch")
    if importlib.metadata.version("playwright") != os.environ["SEEK_PLAYWRIGHT_VERSION"]:
        raise RuntimeError("Playwright version mismatch")
    binary = Path(os.environ["SEEK_BROWSER_BINARY"]).resolve(strict=True)
    with binary.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != os.environ["SEEK_BROWSER_SHA256"]:
            raise RuntimeError("browser binary mismatch")
    print("SEEK_R7_PREFLIGHT_PASS: database and binary identity only", flush=True)


if __name__ == "__main__":
    run()
