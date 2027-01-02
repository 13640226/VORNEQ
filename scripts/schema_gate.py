"""Evidence-bound database schema gate for deploys (MP-F06). NOT ACTIVE.

No workflow calls this file. ``deploy_control.py`` is unchanged and does not know it.

The gate answers one question: does the database that the service uses have the schema
that the commit needs? It never connects to a database and holds no database secret.
It combines three sources and denies on any gap or contradiction between them:

1. GitHub: the commit's migration files (read from the git tree, never executed), the
   identity of the workflow runs and the digests of their artifacts, the owner's comments;
2. a migration receipt, written by the migration run for exactly this commit;
3. a schema verification, written by a read-only job of the current deploy run.

A successful workflow run proves only that a run succeeded. ``/health/`` can only deny:
its HTTP status is ignored and "ok" is never counted as evidence.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _deploy_control():
    """Load the sibling file; ``python3 -I`` does not put this folder on the path."""
    name = "vorneq_deploy_control"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("deploy_control.py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


dc = _deploy_control()

VERSION = "vorneq.schema-gate/v1"
RECEIPT, VERIFICATION = "migration-receipt", "schema-verification"
REPOSITORY = "13640226/VORNEQ"
OWNER_ID = 199411505
DATABASES = ("ai_ledger", "default")
DEPLOY_WORKFLOW = "deploy.yml"
MIGRATE_JOB = "migrate"
MIGRATE_WORKFLOWS = {"staging": "migrate-staging.yml", "production": "migrate-production.yml"}
TARGETS_FILE = Path(__file__).with_name("schema_gate_targets.json")
# Each of these must be lifted by the owner for exactly this environment and commit.
BLOCKING_HOLDS = ("ARCHITECTURE_FREEZE", "LIVE_RELEASE_HOLD")

MAX_RECEIPT_AGE = timedelta(hours=24)
MAX_VERIFICATION_AGE = timedelta(minutes=10)
MAX_CLOCK_SKEW = timedelta(minutes=2)
DEPLOY_LIFETIME = timedelta(hours=2)  # the deploy job itself ends after 30 minutes
MAX_ARTIFACT_BYTES = 1024 * 1024

_MIGRATION_RE = re.compile(r"(?:[A-Za-z0-9_]+/)+migrations/(?!__init__\.py$)[A-Za-z0-9_]+\.py")
_DEPENDENCY_FILES = frozenset({"requirements.txt"})
_HEX40 = re.compile(r"[0-9a-f]{40}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_NAME = re.compile(r"[A-Za-z0-9_]{1,255}")
# Every text field of the evidence has a narrow alphabet, so no URL, address or message fits in.
_IDENTITY = {"vendor": re.compile(r"[a-z]{1,20}"), "name": re.compile(r"[A-Za-z0-9_]{1,63}"),
             "render_id": re.compile(r"dpg-[a-z0-9]{8,40}-[a-z]|other|unknown"), "cluster": _HEX64}
_SCHEMA_NAME = re.compile(r"[A-Za-z0-9_]{1,63}(?:\.[A-Za-z0-9_]{1,63})?")
_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")
_ID = r"[A-Za-z0-9][A-Za-z0-9._-]{2,79}"
_MIGRATE_AUTH_RE = re.compile(
    rf"OWNER-AUTH-MIGRATE\s+(?P<auth_id>{_ID})\s+(?P<env>staging|production)\s+@\s+(?P<sha>[0-9a-f]{{40}})")
_MIGRATE_REVOKE_RE = re.compile(rf"OWNER-AUTH-MIGRATE-REVOKE\s+(?P<auth_id>{_ID})")
_HOLD_RE = re.compile(
    r"OWNER-HOLD\s+(?P<name>[A-Z][A-Z_]{2,60})\s+"
    r"(?:(?P<active>ACTIVE)|LIFTED\s+(?P<env>staging|production)\s+@\s+(?P<sha>[0-9a-f]{40}))")


class GateDenied(dc.DeployRejected):
    """The deploy must not start. ``code`` is stable and safe to print."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


def need(condition: object, code: str, detail: str = "") -> None:
    if not condition:
        raise GateDenied(code, detail)


# ---------------------------------------------------------------------------
# Migration manifest
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Manifest:
    """Every migration file of a commit with its git blob id, plus the dependency files."""

    files: tuple[tuple[str, str], ...]

    @classmethod
    def build(cls, files) -> Manifest:
        chosen = sorted((path, blob) for path, blob in files if is_manifest_path(path))
        need(any(path not in _DEPENDENCY_FILES for path, _ in chosen), "MANIFEST_EMPTY")
        need(_DEPENDENCY_FILES <= {path for path, _ in chosen}, "MANIFEST_INCOMPLETE", "dependency file missing")
        need(len({path for path, _ in chosen}) == len(chosen), "MANIFEST_AMBIGUOUS")
        need(all(isinstance(blob, str) and _HEX40.fullmatch(blob) for _, blob in chosen), "MANIFEST_MALFORMED")
        return cls(tuple(chosen))

    @property
    def digest(self) -> str:
        return hashlib.sha256(json.dumps([VERSION, self.files], separators=(",", ":")).encode()).hexdigest()

    @property
    def migrations(self) -> dict[str, str]:
        return {path: blob for path, blob in self.files if path not in _DEPENDENCY_FILES}


def is_manifest_path(path: object) -> bool:
    return isinstance(path, str) and (path in _DEPENDENCY_FILES or bool(_MIGRATION_RE.fullmatch(path)))


def git_blob_id(content: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(content) + content, usedforsecurity=False).hexdigest()


def manifest_from_folder(root: Path) -> Manifest:
    """For the jobs that write evidence: the same manifest from a clean checkout."""
    files = []
    for folder, names, entries in os.walk(root):
        names[:] = [name for name in names if name != ".git"]
        for entry in entries:
            file = Path(folder, entry)
            path = file.relative_to(root).as_posix()
            if is_manifest_path(path):
                files.append((path, git_blob_id(file.read_bytes())))
    return Manifest.build(files)


# ---------------------------------------------------------------------------
# Strict evidence format
# ---------------------------------------------------------------------------

def parse_time(value: object, code: str = "EVIDENCE_MALFORMED") -> datetime:
    need(isinstance(value, str) and _TIME.fullmatch(value), code, "time")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise GateDenied(code, "time") from exc


def parse_json(raw: bytes) -> dict:
    def unique(pairs):
        need(len({key for key, _ in pairs}) == len(pairs), "EVIDENCE_MALFORMED", "duplicate key")
        return dict(pairs)

    def reject(_value):
        raise GateDenied("EVIDENCE_MALFORMED", "number")

    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=reject, parse_float=reject)
    except (ValueError, RecursionError) as exc:
        raise GateDenied("EVIDENCE_MALFORMED", "json") from exc
    need(isinstance(data, dict), "EVIDENCE_MALFORMED", "json")
    return data


def _keys(value: object, names: set[str], where: str) -> dict:
    need(isinstance(value, dict) and set(value) == names, "EVIDENCE_MALFORMED", where)
    return value


def _positive(value: object, where: str) -> None:
    need(type(value) is int and value > 0, "EVIDENCE_MALFORMED", where)


def _names(value: object, where: str) -> list[str]:
    need(isinstance(value, list) and all(isinstance(item, str) and len(item) <= 511 for item in value)
         and len(set(value)) == len(value), "EVIDENCE_MALFORMED", where)
    return value


def _applied(value: object) -> frozenset[tuple[str, str]]:
    result = []
    for item in _names(value, "applied"):
        app, dot, name = item.partition(".")
        need(dot and _NAME.fullmatch(app) and _NAME.fullmatch(name), "EVIDENCE_MALFORMED", "applied")
        result.append((app, name))
    return frozenset(result)


def check_format(payload: dict, kind: str) -> None:
    common = {"version", "kind", "repository", "environment", "commit", "manifest", "run", "created_at", "databases"}
    extra = {"authorization_id", "started_at", "finished_at", "result"} if kind == RECEIPT else set()
    _keys(payload, common | extra, kind)
    need(payload["version"] == VERSION and payload["kind"] == kind, "EVIDENCE_MALFORMED", "kind")
    if kind == RECEIPT:
        need(isinstance(payload["authorization_id"], str) and re.fullmatch(_ID, payload["authorization_id"]),
             "EVIDENCE_MALFORMED", "authorization_id")
    _keys(payload["run"], {"workflow", "id", "attempt"}, "run")
    _positive(payload["run"]["id"], "run id")
    _positive(payload["run"]["attempt"], "run attempt")
    need(isinstance(payload["manifest"], str) and _HEX64.fullmatch(payload["manifest"]), "EVIDENCE_MALFORMED", "manifest")
    databases = _keys(payload["databases"], set(DATABASES), "databases")
    fields = {"identity", "applied"} | ({"required", "missing"} if kind == VERIFICATION else set())
    for alias in DATABASES:
        entry = _keys(databases[alias], fields, alias)
        identity = _keys(entry["identity"], {"vendor", "name", "render_id", "cluster", "timeline"}, "identity")
        need(all(isinstance(identity[k], str) and pattern.fullmatch(identity[k]) for k, pattern in _IDENTITY.items()),
             "EVIDENCE_MALFORMED", "identity")
        _positive(identity["timeline"], "timeline")
        _applied(entry["applied"])
        if kind == VERIFICATION:
            missing = _keys(entry["missing"], {"tables", "columns", "constraints"}, "missing")
            for name, value in missing.items():
                need(all(_SCHEMA_NAME.fullmatch(item) for item in _names(value, name)), "EVIDENCE_MALFORMED", name)
            need(isinstance(entry["required"], list), "EVIDENCE_MALFORMED", "required")
            for item in entry["required"]:
                _keys(item, {"app", "name", "path", "blob"}, "required")
                need(all(isinstance(item[k], str) and _NAME.fullmatch(item[k]) for k in ("app", "name"))
                     and (item["path"] is None or is_manifest_path(item["path"]))
                     and isinstance(item["blob"], str) and _HEX40.fullmatch(item["blob"]),
                     "EVIDENCE_MALFORMED", "required")


# ---------------------------------------------------------------------------
# Owner statements
# ---------------------------------------------------------------------------

def _owner_comments(comments: object) -> list[dict]:
    """The owner's comments in order, identified by the immutable account id as well."""
    need(isinstance(comments, list), "COMMENTS_UNAVAILABLE")
    try:
        ordered = sorted(comments, key=lambda c: (c["created_at"], c["id"]))
        return [c for c in ordered if dc._is_owner(c, dc.DEFAULT_OWNER_LOGIN) and c["user"]["id"] == OWNER_ID]
    except (AttributeError, KeyError, TypeError) as exc:
        raise GateDenied("COMMENTS_MALFORMED") from exc


def _body(comment: dict) -> str:
    return (comment.get("body") or "").strip()


def _edited(comment: dict) -> bool:
    return comment.get("updated_at") != comment.get("created_at")


def check_holds(comments: object, environment: str, sha: str) -> None:
    """Silence means the hold is active. An edited comment can stop a release, never open it."""
    lifted: set[str] = set()
    for comment in _owner_comments(comments):
        body = _body(comment)
        if not body.startswith("OWNER-HOLD"):
            continue
        match = _HOLD_RE.fullmatch(body)
        need(match, "HOLD_UNCLEAR")
        if match["active"]:
            lifted.discard(match["name"])
        elif (match["env"], match["sha"]) == (environment, sha) and not _edited(comment):
            lifted.add(match["name"])
    still = sorted(set(BLOCKING_HOLDS) - lifted)
    need(not still, "HOLD_ACTIVE", ", ".join(still))


def check_migration_authorization(comments: object, environment: str, sha: str, auth_id: object,
                                  started_at: datetime) -> None:
    """The migration had its own owner authorization, given before it started and never revoked."""
    valid = False
    for comment in _owner_comments(comments):
        body = _body(comment)
        revoke = _MIGRATE_REVOKE_RE.fullmatch(body)
        if revoke and revoke["auth_id"] == auth_id:
            raise GateDenied("MIGRATION_AUTHORIZATION_REVOKED")
        match = _MIGRATE_AUTH_RE.fullmatch(body)
        if (match and not _edited(comment)
                and (match["auth_id"], match["env"], match["sha"]) == (auth_id, environment, sha)
                and parse_time(comment["created_at"], "COMMENTS_MALFORMED") <= started_at):
            valid = True
    need(valid, "MIGRATION_NOT_AUTHORIZED")


# ---------------------------------------------------------------------------
# Decision (no network)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Run:
    """A workflow run as GitHub describes it, not as the evidence claims it."""

    workflow: str
    id: int
    attempt: int
    started_at: datetime
    ended_at: datetime | None


@dataclass(frozen=True)
class Evidence:
    payload: dict
    run: Run


@dataclass(frozen=True)
class Facts:
    environment: str
    sha: str
    manifest: Manifest
    targets: dict
    comments: list
    receipt: Evidence
    verification: Evidence
    health: object
    now: datetime


def _check_origin(evidence: Evidence, kind: str, facts: Facts) -> datetime:
    payload, run = evidence.payload, evidence.run
    check_format(payload, kind)
    need(payload["repository"] == REPOSITORY, "WRONG_REPOSITORY", kind)
    need(payload["environment"] == facts.environment, "WRONG_ENVIRONMENT", kind)
    need(payload["commit"] == facts.sha, "WRONG_COMMIT", kind)
    need(payload["run"] == {"workflow": run.workflow, "id": run.id, "attempt": run.attempt}, "RUN_MISMATCH", kind)
    need(payload["manifest"] == facts.manifest.digest, "MANIFEST_MISMATCH", kind)
    created = parse_time(payload["created_at"])
    need(created <= facts.now + MAX_CLOCK_SKEW, "EVIDENCE_FROM_FUTURE", kind)
    need(run.started_at - MAX_CLOCK_SKEW <= created <= (run.ended_at or facts.now) + MAX_CLOCK_SKEW,
         "TIME_OUTSIDE_RUN", kind)
    return created


def _check_identity(facts: Facts) -> None:
    try:
        pinned = facts.targets["environments"][facts.environment]["databases"]
        expected = {alias: {key: pinned[alias][key] for key in ("name", "render_id", "cluster")} for alias in DATABASES}
    except (KeyError, TypeError) as exc:
        raise GateDenied("TARGET_NOT_PINNED") from exc
    need(all(isinstance(value, str) and value for entry in expected.values() for value in entry.values()),
         "TARGET_NOT_PINNED")
    receipt, verification = facts.receipt.payload["databases"], facts.verification.payload["databases"]
    for alias in DATABASES:
        for entry in (receipt[alias], verification[alias]):
            identity = entry["identity"]
            need(identity["vendor"] == "postgresql", "WRONG_DATABASE", alias)
            need({key: identity[key] for key in expected[alias]} == expected[alias], "WRONG_DATABASE", alias)
        # A point-in-time recovery starts a new timeline.
        need(receipt[alias]["identity"]["timeline"] == verification[alias]["identity"]["timeline"],
             "DATABASE_RESTORED", alias)
    # The running service must use the same database. Its answer can only deny.
    try:
        database = facts.health["database"]
        live = (database["vendor"], database["name"], database["render_id"])
    except (KeyError, TypeError) as exc:
        raise GateDenied("LIVE_DATABASE_UNKNOWN") from exc
    need(live == ("postgresql", expected["default"]["name"], expected["default"]["render_id"]), "LIVE_DATABASE_DIFFERS")


def _check_schema(facts: Facts) -> None:
    receipt, verification = facts.receipt.payload["databases"], facts.verification.payload["databases"]
    seen: dict[str, str] = {}
    required: dict[str, set] = {}
    for alias in DATABASES:
        entries = verification[alias]["required"]
        need(entries, "REQUIRED_EMPTY", alias)
        required[alias] = {(item["app"], item["name"]) for item in entries}
        need(len(required[alias]) == len(entries), "REQUIRED_AMBIGUOUS", alias)
        for item in entries:
            if item["path"] is not None:
                need(item["path"] not in seen and Path(item["path"]).stem == item["name"], "REQUIRED_AMBIGUOUS", alias)
                seen[item["path"]] = item["blob"]
    # The commit decides what is required, not the evidence.
    need(seen == facts.manifest.migrations, "REQUIRED_INCOMPLETE")
    known = set().union(*required.values())
    labels = {app for app, _ in known}
    for alias in DATABASES:
        then, now = _applied(receipt[alias]["applied"]), _applied(verification[alias]["applied"])
        need(required[alias] <= then, "RECEIPT_INCOMPLETE", alias)
        need(required[alias] <= now, "MIGRATION_MISSING", _some(required[alias] - now))
        need(then == now, "DATABASE_CHANGED_SINCE_RECEIPT", alias)
        ahead = {item for item in now if item[0] in labels} - known
        need(not ahead, "DATABASE_AHEAD", _some(ahead))
        missing = verification[alias]["missing"]
        for name in ("tables", "columns", "constraints"):
            need(not missing[name], "SCHEMA_MISMATCH", f"{alias}: {len(missing[name])} {name}")


def _some(items: set) -> str:
    return ", ".join(".".join(item) for item in sorted(items)[:5])


def evaluate(facts: Facts) -> dict:
    """Return a short record of what was proven, or raise ``GateDenied``."""
    need(facts.environment in dc.ENVIRONMENTS, "WRONG_ENVIRONMENT")
    need(dc.is_full_sha(facts.sha), "WRONG_COMMIT")
    need(facts.targets.get("version") == VERSION and facts.targets.get("repository") == REPOSITORY, "TARGET_NOT_PINNED")
    check_holds(facts.comments, facts.environment, facts.sha)
    receipt, verification = facts.receipt.payload, facts.verification.payload
    _check_origin(facts.receipt, RECEIPT, facts)
    verified = _check_origin(facts.verification, VERIFICATION, facts)
    need(receipt["result"] == "success", "MIGRATION_FAILED")
    started, finished = parse_time(receipt["started_at"]), parse_time(receipt["finished_at"])
    created = parse_time(receipt["created_at"])
    need(facts.receipt.run.started_at - MAX_CLOCK_SKEW <= started <= finished <= created, "TIME_CONTRADICTION")
    need(finished <= verified, "TIME_CONTRADICTION", "verified before the migration ended")
    need(facts.now - finished <= MAX_RECEIPT_AGE, "RECEIPT_STALE")
    need(facts.now - verified <= MAX_VERIFICATION_AGE, "VERIFICATION_STALE")
    check_migration_authorization(facts.comments, facts.environment, facts.sha, receipt["authorization_id"], started)
    _check_identity(facts)
    _check_schema(facts)
    return {"environment": facts.environment, "commit": facts.sha, "manifest": facts.manifest.digest,
            "migration_run": facts.receipt.run.id, "deploy_run": facts.verification.run.id}


# ---------------------------------------------------------------------------
# Reading the facts from GitHub
# ---------------------------------------------------------------------------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class EvidenceGitHub(dc.GitHub):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        need(self.repository == REPOSITORY, "WRONG_REPOSITORY")

    def manifest(self, sha: str) -> Manifest:
        commit = self.request("GET", f"/git/commits/{sha}")
        need(isinstance(commit, dict) and commit.get("sha") == sha, "MANIFEST_UNAVAILABLE")
        tree_id = (commit.get("tree") or {}).get("sha")
        need(dc.is_full_sha(tree_id), "MANIFEST_UNAVAILABLE")
        tree = self.request("GET", f"/git/trees/{tree_id}?recursive=1")
        need(isinstance(tree, dict) and tree.get("sha") == tree_id and tree.get("truncated") is False
             and isinstance(tree.get("tree"), list), "MANIFEST_UNAVAILABLE")
        entries = [entry for entry in tree["tree"] if is_manifest_path(entry.get("path"))]
        need(all(entry.get("type") == "blob" and entry.get("mode") in ("100644", "100755") for entry in entries),
             "MANIFEST_MALFORMED", "not a regular file")
        return Manifest.build((entry["path"], entry.get("sha")) for entry in entries)

    def _run(self, run: object, workflow: str) -> dict:
        """Owner-started run of a workflow file on main of this repository, not of a fork."""
        need(isinstance(run, dict), "RUN_UNTRUSTED", workflow)
        need(run.get("path") == f".github/workflows/{workflow}" and run.get("head_branch") == "main"
             and run.get("event") == "workflow_dispatch"
             and all((run.get(key) or {}).get("full_name") == REPOSITORY for key in ("repository", "head_repository"))
             and all((run.get(key) or {}).get("id") == OWNER_ID for key in ("actor", "triggering_actor"))
             and all(type(run.get(key)) is int and run[key] > 0 for key in ("id", "run_number", "run_attempt")),
             "RUN_UNTRUSTED", workflow)
        return run

    def latest_migration(self, environment: str, sha: str) -> Run:
        """The newest migration run of this environment at all; it must be for this commit."""
        workflow = MIGRATE_WORKFLOWS[environment]
        page = self.request("GET", f"/actions/workflows/{workflow}/runs?per_page=100")
        runs = page.get("workflow_runs") if isinstance(page, dict) else None
        need(isinstance(runs, list), "RUNS_UNAVAILABLE")
        need(runs, "RECEIPT_MISSING", "no migration run")
        need(all(isinstance(r, dict) and type(r.get("run_number")) is int for r in runs), "RUNS_UNAVAILABLE")
        need(all(r.get("status") == "completed" for r in runs), "MIGRATION_RUNNING")
        latest = self._run(max(runs, key=lambda r: r["run_number"]), workflow)
        need(latest.get("head_sha") == sha, "WRONG_COMMIT", "latest migration run")
        need(latest.get("conclusion") == "success", "MIGRATION_FAILED")
        # Not the run's updated_at: GitHub changes it even months after the end.
        jobs = self._complete_page(self.request(
            "GET", f"/actions/runs/{latest['id']}/attempts/{latest['run_attempt']}/jobs?per_page=100"), "jobs")
        done = [job for job in jobs if job.get("name") == MIGRATE_JOB]
        need(len(done) == 1 and done[0].get("run_id") == latest["id"]
             and done[0].get("run_attempt") == latest["run_attempt"] and done[0].get("head_sha") == sha,
             "RUN_UNTRUSTED", MIGRATE_JOB)
        need(done[0].get("conclusion") == "success", "MIGRATION_FAILED")
        return Run(workflow, latest["id"], latest["run_attempt"],
                   parse_time(latest.get("run_started_at"), "RUNS_UNAVAILABLE"),
                   parse_time(done[0].get("completed_at"), "RUNS_UNAVAILABLE"))

    def deploy_run(self, run_id: int, attempt: int) -> Run:
        """The current run. Only its own read-only job may have verified the schema."""
        run = self._run(self.request("GET", f"/actions/runs/{run_id}/attempts/{attempt}"), DEPLOY_WORKFLOW)
        need((run["id"], run["run_attempt"]) == (run_id, attempt) and run.get("status") == "in_progress",
             "RUN_UNTRUSTED", DEPLOY_WORKFLOW)
        return Run(DEPLOY_WORKFLOW, run_id, attempt, parse_time(run.get("run_started_at"), "RUNS_UNAVAILABLE"), None)

    def evidence(self, run: Run, kind: str, environment: str) -> Evidence:
        name = f"{kind}-{environment}-{run.attempt}"
        found = [a for a in self._complete_page(
            self.request("GET", f"/actions/runs/{run.id}/artifacts?per_page=100"), "artifacts") if a.get("name") == name]
        need(found, "RECEIPT_MISSING" if kind == RECEIPT else "VERIFICATION_MISSING")
        need(len(found) == 1, "EVIDENCE_AMBIGUOUS", kind)
        artifact = found[0]
        digest, size = artifact.get("digest"), artifact.get("size_in_bytes")
        need(artifact.get("expired") is False and type(artifact.get("id")) is int
             and (artifact.get("workflow_run") or {}).get("id") == run.id
             and isinstance(digest, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
             and type(size) is int and 0 < size <= MAX_ARTIFACT_BYTES, "ARTIFACT_UNTRUSTED", kind)
        raw = self.download(f"/actions/artifacts/{artifact['id']}/zip")
        need(hashlib.sha256(raw).hexdigest() == digest[7:], "ARTIFACT_UNTRUSTED", "digest")
        return Evidence(parse_json(_only_file(raw)), run)

    def download(self, path: str) -> bytes:
        """GitHub answers with a link to its storage. The token must not be sent there."""
        opener = urllib.request.build_opener(_NoRedirect)
        request = urllib.request.Request(f"{self.api_url}/repos/{self.repository}{path}", headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "vorneq-schema-gate"})
        try:
            with opener.open(request, timeout=30):
                raise GateDenied("ARTIFACT_UNTRUSTED", "no redirect")
        except urllib.error.HTTPError as exc:
            if exc.code != 302:
                raise
            location = exc.headers.get("Location") or ""
        need(urllib.parse.urlsplit(location).scheme == "https", "ARTIFACT_UNTRUSTED", "redirect")
        with opener.open(urllib.request.Request(location, headers={"User-Agent": "vorneq-schema-gate"}),
                         timeout=30) as response:
            raw = response.read(MAX_ARTIFACT_BYTES + 1)
        need(len(raw) <= MAX_ARTIFACT_BYTES, "ARTIFACT_UNTRUSTED", "size")
        return raw

    def check_no_other_deploy(self, environment: str, own_deployment_id: int, now: datetime) -> None:
        """Two runs that see each other both stop."""
        deployments = self.deployments(environment)
        need(isinstance(deployments, list) and all(isinstance(d, dict) for d in deployments), "DEPLOYMENTS_UNAVAILABLE")
        need(any(d.get("id") == own_deployment_id for d in deployments), "DEPLOYMENTS_UNAVAILABLE", "own record missing")
        for deployment in deployments:
            if (deployment.get("id") == own_deployment_id
                    or now - parse_time(deployment.get("created_at"), "DEPLOYMENTS_UNAVAILABLE") > DEPLOY_LIFETIME):
                continue
            statuses = self.deployment_statuses(deployment["id"])
            state = statuses[0].get("state") if statuses else None
            need(state in ("success", "failure", "error", "inactive"), "DEPLOY_RUNNING")


def _only_file(raw: bytes) -> bytes:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            need(len(members) == 1 and members[0].filename == "evidence.json"
                 and members[0].file_size <= MAX_ARTIFACT_BYTES, "EVIDENCE_MALFORMED", "archive")
            with archive.open(members[0]) as handle:
                content = handle.read(MAX_ARTIFACT_BYTES + 1)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError) as exc:
        if isinstance(exc, GateDenied):
            raise
        raise GateDenied("EVIDENCE_MALFORMED", "archive") from exc
    need(len(content) <= MAX_ARTIFACT_BYTES, "EVIDENCE_MALFORMED", "archive")
    return content


def fetch_health(base_url: str) -> object:
    """The public self-report, whatever its HTTP status; None if there is no usable answer."""
    request = urllib.request.Request(base_url.rstrip("/") + "/health/", headers={"User-Agent": "vorneq-schema-gate"})
    try:
        try:
            response = urllib.request.urlopen(request, timeout=20)  # noqa: S310 - configured https URL
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            return json.loads(response.read(65536).decode("utf-8"))
    except (OSError, ValueError):
        return None


def load_targets(path: Path = TARGETS_FILE) -> dict:
    try:
        return parse_json(path.read_bytes())
    except OSError as exc:
        raise GateDenied("TARGET_NOT_PINNED") from exc


def check(gh: EvidenceGitHub, environment: str, sha: str, *, run_id: int, run_attempt: int,
          own_deployment_id: int, auth_issue: int, health: object, targets: dict, clock=None) -> dict:
    """Collect and evaluate. Every failure, also of GitHub itself, ends as ``GateDenied``."""
    clock = clock or (lambda: datetime.now(timezone.utc))
    try:
        need(environment in dc.ENVIRONMENTS, "WRONG_ENVIRONMENT")
        need(dc.is_full_sha(sha), "WRONG_COMMIT")
        gh.check_no_other_deploy(environment, own_deployment_id, clock())
        receipt = gh.evidence(gh.latest_migration(environment, sha), RECEIPT, environment)
        verification = gh.evidence(gh.deploy_run(run_id, run_attempt), VERIFICATION, environment)
        manifest = gh.manifest(sha)
        # Read last, so a hold or revocation posted meanwhile still counts.
        comments = gh.issue_comments(auth_issue)
        return evaluate(Facts(environment, sha, manifest, targets, comments, receipt, verification, health, clock()))
    except GateDenied:
        raise
    except urllib.error.HTTPError as exc:
        raise GateDenied("GITHUB_DENIED" if exc.code in (401, 403, 404) else "GITHUB_UNAVAILABLE", str(exc.code)) from exc
    except OSError as exc:  # includes URLError and timeouts
        raise GateDenied("GITHUB_UNAVAILABLE", type(exc).__name__) from exc
    except dc.DeployRejected as exc:
        raise GateDenied("GITHUB_MALFORMED", str(exc)) from exc
    except Exception as exc:
        # An unforeseen shape of data is a reason to stop, not to continue.
        raise GateDenied("UNEXPECTED", type(exc).__name__) from exc


def authorize_release(gh: EvidenceGitHub, environment: str, sha: str, *, auth_issue: int, actor: str,
                      triggering_actor: str, expected_auth_id: str, own_deployment_id: int, run_id: int,
                      run_attempt: int, health: object, targets: dict, clock=None) -> str:
    """Candidate for the moment before the hook: every existing check, then this gate."""
    release = health.get("release") if isinstance(health, dict) else None
    auth_id = dc.preflight(gh, environment, sha, auth_issue, actor, triggering_actor,
                           live_release=release, own_deployment_id=own_deployment_id)
    need(auth_id == expected_auth_id, "DEPLOY_AUTHORIZATION_CHANGED")
    check(gh, environment, sha, run_id=run_id, run_attempt=run_attempt, own_deployment_id=own_deployment_id,
          auth_issue=auth_issue, health=health, targets=targets, clock=clock)
    # The schema check took several requests; the owner may have revoked in that time.
    decision = dc.decide_deploy(environment, sha, gh.issue_comments(auth_issue))
    need(decision.allowed and decision.auth_id == expected_auth_id, "DEPLOY_AUTHORIZATION_CHANGED")
    return auth_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VORNEQ schema gate (MP-F06), read-only, not active")
    commands = parser.add_subparsers(dest="command", required=True)
    local = commands.add_parser("manifest", help="print the manifest digest of a clean checkout")
    local.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    remote = commands.add_parser("check", help="decide; never triggers anything")
    remote.add_argument("--environment", required=True, choices=dc.ENVIRONMENTS)
    remote.add_argument("--sha", required=True)
    remote.add_argument("--deployment-id", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        if args.command == "manifest":
            print(manifest_from_folder(args.root.resolve()).digest)
            return 0
        gh = EvidenceGitHub(os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", ""))
        result = check(
            gh, args.environment, dc.normalize_sha(args.sha), run_id=int(os.environ["GITHUB_RUN_ID"]),
            run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]), own_deployment_id=args.deployment_id,
            auth_issue=int(os.environ.get("DEPLOY_AUTH_ISSUE", "448")),
            health=fetch_health(dc._base_url(args.environment)), targets=load_targets())
        print("SCHEMA_GATE_ALLOW " + json.dumps(result, sort_keys=True))
        return 0
    except (dc.DeployRejected, KeyError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, dc.DeployRejected) else f"CONFIGURATION: {type(exc).__name__}"
        print(f"SCHEMA_GATE_DENY {reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
