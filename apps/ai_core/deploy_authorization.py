"""Opt-in chat gate following successful, owner-run official deployments."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings

REPO = "13640226/VORNEQ"
OWNER = "13640226"
OWNER_ID = 199411505
BOT_ID = 41898282
SERVICES = {"staging": "srv-dbm7dvc9v7es7393g70g",
            "production": "srv-dadn07eq1p3s73eccau0"}
SHA = re.compile(r"[0-9a-f]{40}\Z")
LOG_URL = re.compile(r"https://github\.com/13640226/VORNEQ/actions/runs/([1-9][0-9]*)/job/[1-9][0-9]*\Z")
MARKER = re.compile(r"authorized by ([A-Za-z0-9][A-Za-z0-9._-]{2,79})\Z")
_lock = Lock()
_cache = {}

# V11.1F-B1: navigation/presentation must never start a GitHub request. Inside
# ``cached_release_evidence_only()`` the release checks answer from the existing,
# time-bounded caches only; with no valid cached verdict they raise
# ``ReleaseEvidenceUnavailable`` BEFORE any network call and WITHOUT writing a
# cache entry, so the real admission path (chat page, APIs, workers) is unchanged.
_CACHE_ONLY = ContextVar("vorneq_release_evidence_cache_only", default=False)


class ReleaseEvidenceUnavailable(Exception):
    """No unexpired cached release verdict exists and network use is disallowed."""


@contextmanager
def cached_release_evidence_only():
    token = _CACHE_ONLY.set(True)
    try:
        yield
    finally:
        _CACHE_ONLY.reset(token)


@contextmanager
def _release_cache_lock():
    """Presentation never waits behind an in-flight network verification."""
    if not _lock.acquire(blocking=not _CACHE_ONLY.get()):
        raise ReleaseEvidenceUnavailable("release evidence cache busy")
    try:
        yield
    finally:
        _lock.release()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(path, token):
    request = Request("https://api.github.com/repos/" + REPO + path, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "VORNEQ-chat-deployment-proof",
    })
    with build_opener(NoRedirect()).open(request, timeout=3) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("oversized response")
    return json.loads(body)


def _owner(actor):
    return (isinstance(actor, dict) and actor.get("login") == OWNER
            and actor.get("id") == OWNER_ID and actor.get("type") == "User")


def _bot(actor):
    return (isinstance(actor, dict) and actor.get("login") == "github-actions[bot]"
            and actor.get("id") == BOT_ID and actor.get("type") == "Bot")


def _rows(path, token):
    rows = _get(path, token)
    if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError("missing deployment evidence")
    return rows


def _id(row):
    value = row.get("id")
    if type(value) is not int or value <= 0:
        raise ValueError("invalid deployment id")
    return value


class DeploymentDrift(ValueError):
    """The latest deployment record does not attest this release."""


def _latest(environment, sha, token):
    # No SHA filter: a stale rollback must not inherit an old grant.
    row = _rows("/deployments?" + urlencode({"environment": environment, "per_page": 10}), token)[0]
    if row.get("sha") != sha or row.get("environment") != environment:
        raise DeploymentDrift("deployment drift")
    return row


def _deployment_reason(environment, sha, token):
    if environment not in SERVICES or not isinstance(sha, str) or not SHA.fullmatch(sha) or not token:
        return "INVALID_VERIFICATION_INPUT"
    record = _latest(environment, sha, token)
    marker = MARKER.fullmatch(record.get("description") or "")
    if marker is None or not _bot(record.get("creator")):
        return "DEPLOYMENT_MARKER_OR_CREATOR_INVALID"
    state = _rows(f"/deployments/{_id(record)}/statuses?per_page=1", token)[0]
    if (state.get("state") != "success" or state.get("environment") != environment
            or state.get("description") != marker.group(1) + ": success"
            or not _bot(state.get("creator"))):
        return "DEPLOYMENT_STATUS_INVALID"
    job_record = _latest("deploy-" + environment, sha, token)
    app = job_record.get("performed_via_github_app") or {}
    if not _owner(job_record.get("creator")) or app.get("slug") != "github-actions" or app.get("id") != 15368:
        return "JOB_CREATOR_OR_APP_INVALID"
    job_state = _rows(f"/deployments/{_id(job_record)}/statuses?per_page=1", token)[0]
    match = LOG_URL.fullmatch(job_state.get("log_url") or "")
    if (job_state.get("state") != "success" or job_state.get("environment") != "deploy-" + environment
            or not _owner(job_state.get("creator")) or match is None):
        return "JOB_STATUS_OR_LOG_INVALID"
    run = _get("/actions/runs/" + match.group(1), token)
    if not isinstance(run, dict):
        return "WORKFLOW_RESPONSE_INVALID"
    valid = bool(run.get("id") == int(match.group(1)) and run.get("event") == "workflow_dispatch"
                and run.get("path") == ".github/workflows/deploy.yml"
                and run.get("head_branch") == "main" and run.get("head_sha") == sha
                and run.get("status") == "completed" and run.get("conclusion") == "success"
                and _owner(run.get("actor")) and _owner(run.get("triggering_actor"))
                and isinstance(run.get("created_at"), str)
                and isinstance(run.get("updated_at"), str)
                and isinstance(record.get("created_at"), str)
                and run["created_at"] <= record["created_at"] <= run["updated_at"])

    return "VERIFIED" if valid else "WORKFLOW_EVIDENCE_INVALID"


def verify_deployment(environment, sha, token):
    return _deployment_reason(environment, sha, token) == "VERIFIED"


def trusts_render_deployment():
    """WP-01B: Chat release follows the deployed SHA, if that SHA is a tested main commit.

    The in-app SHA pin re-locked Chat after every valid deploy
    (LEGACY_SHA_MISMATCH). With this explicit opt-in no per-SHA env edit is
    needed, but the deployed commit must still be proven to be
    (1) reachable from protected ``main`` and (2) green in the push-triggered
    ``CI`` and ``Security Audit`` workflows on ``main`` (see
    ``tested_main_commit``). Service identity, environment and DEBUG are
    checked as before. Paid image release is NOT affected.
    """
    return getattr(settings, "VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT", False) is True


REQUIRED_MAIN_WORKFLOWS = ("CI", "Security Audit")
_tested_cache = {}


def _tested_main_reason(sha, token):
    """Read-only GitHub proof that ``sha`` is a tested commit of main."""
    if not isinstance(sha, str) or not SHA.fullmatch(sha) or not token:
        return "INVALID_VERIFICATION_INPUT"
    compare = _get("/compare/" + sha + "...main", token)
    # base=sha, head=main: "ahead"/"identical" means sha is an ancestor of main.
    if not isinstance(compare, dict) or compare.get("status") not in ("ahead", "identical"):
        return "COMMIT_NOT_ON_MAIN"
    runs = _get("/actions/runs?" + urlencode({"head_sha": sha, "branch": "main",
                                               "event": "push", "per_page": 50}), token)
    rows = runs.get("workflow_runs") if isinstance(runs, dict) else None
    if not isinstance(rows, list):
        return "WORKFLOW_RESPONSE_INVALID"
    for name in REQUIRED_MAIN_WORKFLOWS:
        latest = _latest_run(rows, name, sha)
        # Only the LATEST run (highest run_number, then run_attempt) counts: an
        # older green run never outweighs a newer red, cancelled or unfinished one.
        if latest is None or latest.get("status") != "completed" or latest.get("conclusion") != "success":
            return "MAIN_CHECKS_NOT_GREEN"
    return "VERIFIED"


def _latest_run(rows, name, sha):
    candidates = []
    for r in rows:
        if not (isinstance(r, dict) and r.get("name") == name and r.get("head_sha") == sha
                and r.get("head_branch") == "main" and r.get("event") == "push"):
            continue
        number, attempt = r.get("run_number"), r.get("run_attempt", 1)
        if type(number) is not int or type(attempt) is not int:
            return None  # malformed evidence: fail closed
        candidates.append(((number, attempt), r))
    return max(candidates, key=lambda c: c[0])[1] if candidates else None


TESTED_POSITIVE_TTL_SECONDS = 600
TESTED_NEGATIVE_TTL_SECONDS = 30


def tested_main_commit(sha):
    """Cached: positive 10 min, negative 30 s. Missing token or any network/API
    error fails closed. The bounded positive TTL means a later red re-run of CI
    or Security Audit for the deployed SHA closes Chat within 10 minutes; the
    Emergency Stop remains the immediate kill switch."""
    token = os.environ.get("VORNEQ_AI_DEPLOY_READ_TOKEN", "")
    if not token:
        return "DEPLOY_READ_TOKEN_MISSING"
    key = (sha, hashlib.sha256(token.encode()).digest())
    with _release_cache_lock():
        saved = _tested_cache.get(key)
        if saved is not None and time.monotonic() < saved[0]:
            return saved[1]
        if _CACHE_ONLY.get():
            raise ReleaseEvidenceUnavailable("tested-main evidence not cached")
        try:
            reason = _tested_main_reason(sha, token)
        except Exception:
            reason = "TESTED_MAIN_EVIDENCE_UNAVAILABLE"
        ttl = TESTED_POSITIVE_TTL_SECONDS if reason == "VERIFIED" else TESTED_NEGATIVE_TTL_SECONDS
        _tested_cache.clear()
        _tested_cache[key] = (time.monotonic() + ttl, reason)
        return reason


def render_deployment_identity_ok(environment):
    live = os.environ.get("RENDER_GIT_COMMIT", "")
    return bool(environment in SERVICES and settings.VORNEQ_ENV == environment
                and settings.DEBUG is False
                and os.environ.get("RENDER_SERVICE_ID") == SERVICES[environment]
                and SHA.fullmatch(live))


def release_allowed(environment, authorized_sha):
    live = os.environ.get("RENDER_GIT_COMMIT", "")
    if trusts_render_deployment():
        return render_deployment_identity_ok(environment) and tested_main_commit(live) == "VERIFIED"
    if getattr(settings, "VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS", False) is not True:
        return bool(isinstance(authorized_sha, str) and SHA.fullmatch(authorized_sha)
                    and live == authorized_sha)
    if (environment not in SERVICES or settings.VORNEQ_ENV != environment
            or settings.DEBUG is not False or os.environ.get("RENDER_SERVICE_ID") != SERVICES[environment]
            or not SHA.fullmatch(live)):
        return False
    return _verified_release(environment, live)


def image_release_allowed(authorized_sha, *, worker=False):
    """Paid image release binding, independently opted in from chat.

    A separate worker must run the latest officially owner-deployed Staging
    web SHA. Its identity and paid worker grant are separately checked by the
    caller (and by the ledger); a web release alone never grants worker access.
    """
    live = os.environ.get("RENDER_GIT_COMMIT", "")
    if (getattr(settings, "VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS", False) is not True
            or getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "") != "openai"):
        return bool(isinstance(authorized_sha, str) and SHA.fullmatch(authorized_sha)
                    and live == authorized_sha)
    if (getattr(settings, "VORNEQ_ENV", "") != "staging"
            or getattr(settings, "DEBUG", True) is not False
            or not SHA.fullmatch(live)):
        return False
    service = SERVICES["staging"]
    if worker:
        service = getattr(settings, "VORNEQ_AI_IMAGE_WORKER_SERVICE_ID", "")
        if (not isinstance(service, str) or not re.fullmatch(r"srv-[a-z0-9]{20,32}", service)
                or service in SERVICES.values()):
            return False
    if os.environ.get("RENDER_SERVICE_ID") != service:
        return False
    return _verified_release("staging", live)


def _verified_release(environment, live):
    token = os.environ.get("VORNEQ_AI_DEPLOY_READ_TOKEN", "")
    if not token:
        return False
    key = (environment, live, hashlib.sha256(token.encode()).digest())
    with _release_cache_lock():
        saved = _cache.get(key)
        if saved is not None and time.monotonic() < saved[0]:
            return saved[1]
        if _CACHE_ONLY.get():
            raise ReleaseEvidenceUnavailable("deployment evidence not cached")
        try:
            allowed = verify_deployment(environment, live, token) is True
        except Exception:
            allowed = False
        _cache.clear()
        _cache[key] = (time.monotonic() + (60 if allowed else 10), allowed)
        return allowed
