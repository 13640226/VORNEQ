"""Say clearly after a deploy whether the database still needs a migration.

Migrations run by hand in the Render Shell after the deploy, because the Shell only has the
deployed code. Until then pages can answer with error 500 while ``/health/`` stays at 200 and
the deploy run is green. This helper reads the field ``schema_all_apps`` of the public
``/health/`` page and writes the result into the run.

Information only: it never fails the run, never changes the recorded deployment and is no
authorization for a migration. Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request

RUNBOOK = "docs/runbooks/production-migrations-shell.md"
# The values of config/schema_health.py that a missing migration can cause.
PENDING = frozenset({"missing_table", "missing_column", "pending_migration"})
# Everything else the page may say. Other text is never repeated in the log.
KNOWN = PENDING | {"ok", "unavailable", "wrong_alias", "contract_missing", "contract_error"}
MAX_BYTES = 65536


def read_health(base_url: str) -> dict:
    """The JSON of /health/, or {} if there is none. 503 also carries it."""
    request = urllib.request.Request(base_url.rstrip("/") + "/health/", headers={"User-Agent": "vorneq-deploy-control"})
    try:
        try:
            response = urllib.request.urlopen(request, timeout=20)  # noqa: S310 - https, checked in main
        except urllib.error.HTTPError as error:
            response = error
        with response:
            data = json.loads(response.read(MAX_BYTES).decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def schema_state(data: dict, sha: str) -> str | None:
    """The state, but only if the deployed commit itself answered."""
    release, state = data.get("release"), data.get("schema_all_apps")
    if not isinstance(release, str) or len(release) < 7 or not sha.startswith(release):
        return None
    return state if isinstance(state, str) and state in KNOWN else None


def observe(base_url: str, sha: str, attempts: int = 4, pause: float = 35) -> str | None:
    """Ask again while the answer is unclear; an outage is cached for 30 seconds by the page."""
    state = None
    for number in range(attempts):
        if number:
            time.sleep(pause)
        state = schema_state(read_health(base_url), sha)
        if state not in (None, "unavailable"):
            break
    return state


def message(environment: str, state: str | None) -> tuple[str, str, str]:
    """(level, title, text) for the annotation and the summary."""
    if state == "ok":
        return "notice", f"{environment}: Datenbank passt zum Code", "Keine Migration offen."
    if state in PENDING:
        return ("warning", f"{environment}: MIGRATION FEHLT ({state})",
                "Der neue Code läuft, die Datenbank ist noch alt. Seiten können mit Fehler 500 enden, obwohl dieser Lauf "
                f"grün ist. Jetzt Preflight und Migration nach {RUNBOOK} ausführen, oder den vorherigen Commit ausrollen. "
                "Dieser Hinweis ist keine Freigabe.")
    return ("warning", f"{environment}: Stand der Datenbank unklar ({state or 'keine passende Antwort'})",
            f"Bitte /health/ ansehen: schema_all_apps muss ok sein. Sonst gilt {RUNBOOK}.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Notice about open migrations after a deploy")
    parser.add_argument("--environment", choices=("staging", "production"), required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args(argv)
    base_url = os.environ.get("BASE_URL", "")
    usable = base_url.startswith("https://") and re.fullmatch(r"[0-9a-f]{40}", args.sha)
    level, title, text = message(args.environment, observe(base_url, args.sha) if usable else None)
    print(f"::{level} title={title}::{text}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"## {'✅' if level == 'notice' else '⚠️'} {title}\n\n{text}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
