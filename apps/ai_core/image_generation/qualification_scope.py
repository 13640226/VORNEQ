"""Owner-bound single paid request for the dedicated Staging image worker."""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.db import connection

from apps.audit.models import AuditEvent
from apps.core import c02_owner_release as github
from . import policy, worker_preflight

ISSUE = 448
HEADER = "VORNEQ_IMAGE_WORKER_QUALIFICATION_V1"
DECISION = "AUTHORIZE_ONE_STAGING_IMAGE_WORKER_REQUEST"
COMMENT_KEY = "VORNEQ_IMAGE_WORKER_QUALIFICATION_COMMENT_ID"
TOKEN_KEY = "VORNEQ_AI_DEPLOY_READ_TOKEN"
MAX_AGE = timedelta(minutes=15)
FIELDS = frozenset({
    "decision", "sha", "service_id", "job_id", "actor_id", "prompt_sha256",
    "model_id", "size", "max_cost_microusd", "max_jobs", "expires_at",
    "provider_project_budget_usd",
})


@dataclass(frozen=True)
class Scope:
    comment_id: int
    sha: str
    job_id: uuid.UUID
    actor_id: int
    prompt_sha256: str
    model_id: str
    size: str
    max_cost: int
    expires_at: datetime
    body_sha256: str

    @property
    def receipt_id(self):
        return uuid.uuid5(uuid.NAMESPACE_URL,
                          f"https://github.com/{github.REPOSITORY}/issues/{ISSUE}#issuecomment-{self.comment_id}/image-worker")

    def matches(self, job):
        return (
            job.pk == self.job_id and job.owner_id == self.actor_id
            and job.provider == "openai" and job.model_id == self.model_id
            and job.image_size == self.size and job.prompt_digest == self.prompt_sha256
            and hashlib.sha256(job.prompt.encode("utf-8")).hexdigest() == self.prompt_sha256
        )


def validate(comment, *, comment_id, sha, now):
    """Validate a response fetched through the fixed GitHub TLS endpoint."""
    def require(condition):
        if not condition:
            raise ValueError("qualification refused")

    require(isinstance(comment, dict) and type(comment.get("id")) is int
            and comment["id"] == comment_id and type(comment_id) is int and comment_id > 0)
    base = f"https://api.github.com/repos/{github.REPOSITORY}"
    require(comment.get("url") == f"{base}/issues/comments/{comment_id}"
            and comment.get("issue_url") == f"{base}/issues/{ISSUE}"
            and comment.get("html_url") == f"https://github.com/{github.REPOSITORY}/issues/{ISSUE}#issuecomment-{comment_id}")
    user = comment.get("user")
    require(isinstance(user, dict) and user.get("login") == github.OWNER_LOGIN
            and type(user.get("id")) is int and user["id"] == github.OWNER_USER_ID
            and user.get("type") == "User" and comment.get("author_association") == "OWNER")
    created = github._github_time(comment.get("created_at"))
    updated = github._github_time(comment.get("updated_at"))
    require(created == updated and created <= now < created + MAX_AGE)
    body = comment.get("body")
    require(isinstance(body, str) and len(body) <= 4096)
    parts = body.strip().split("\n", 1)
    require(len(parts) == 2 and parts[0] == HEADER)
    data = json.loads(parts[1], object_pairs_hook=github._object_pairs)
    require(isinstance(data, dict) and set(data) == FIELDS)
    require(isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}", sha)
            and data["sha"] == sha and data["service_id"] == worker_preflight.SERVICE
            and data["decision"] == DECISION)
    require(type(data["actor_id"]) is int and data["actor_id"] > 0
            and type(data["max_jobs"]) is int and data["max_jobs"] == 1
            and type(data["max_cost_microusd"]) is int and 1 <= data["max_cost_microusd"] <= 100_000
            and type(data["provider_project_budget_usd"]) is int
            and 1 <= data["provider_project_budget_usd"] <= 20)
    job = uuid.UUID(data["job_id"])
    require(job.version == 4 and str(job) == data["job_id"])
    require(isinstance(data["prompt_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", data["prompt_sha256"])
            and data["model_id"] == getattr(settings, "VORNEQ_AI_IMAGE_MODEL", "")
            and isinstance(data["model_id"], str) and data["model_id"] in policy.MODELS
            and data["size"] == "1024x1024")
    expires = github._time(data["expires_at"])
    require(now < expires <= created + MAX_AGE)
    return Scope(comment_id, sha, job, data["actor_id"], data["prompt_sha256"],
                 data["model_id"], data["size"], data["max_cost_microusd"], expires,
                 hashlib.sha256(body.encode("utf-8")).hexdigest())


def load_scope():
    """Fresh owner comment, existing official Deploy gate and closed-by-default hold."""
    if (not worker_preflight.dedicated_service() or worker_preflight.release_hold_active()
            or getattr(settings, "VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS", False) is not True
            or not policy.paid_worker_enabled()):
        return None
    raw = os.getenv(COMMENT_KEY, "")
    sha = os.getenv("RENDER_GIT_COMMIT", "")
    if not re.fullmatch(r"[1-9][0-9]{0,17}", raw) or os.getenv("VORNEQ_IMAGE_WORKER_RELEASE_SHA") != sha:
        return None
    try:
        scope = validate(github.fetch_github_comment(int(raw), os.getenv(TOKEN_KEY, "")),
                         comment_id=int(raw), sha=sha, now=datetime.now(timezone.utc))
        cap = policy.max_request_micro()
        return scope if cap is not None and cap <= scope.max_cost else None
    except (ValueError, TypeError, AttributeError, OverflowError):
        return None


def still_valid(scope, job):
    return scope.matches(job) and load_scope() == scope


def consumed(scope):
    return AuditEvent.objects.using(connection.alias).filter(event_id=scope.receipt_id).exists()


def consume(scope):
    """Commit unique append-only receipt in the same transaction as the first claim."""
    if not connection.in_atomic_block:
        raise RuntimeError("qualification receipt requires claim transaction")
    _, created = AuditEvent.objects.using(connection.alias).get_or_create(
        event_id=scope.receipt_id,
        defaults={
            "event_name": "staging.image_worker_single_request_consumed",
            "actor": {"kind": "github_owner", "comment_id": scope.comment_id},
            "target": {"service": worker_preflight.SERVICE, "job_id": str(scope.job_id)},
            "outcome": "granted", "reason_code": "IMAGE_WORKER_QUALIFICATION_RECEIPT",
            "correlation_id": str(scope.receipt_id), "retention_class": "security",
            "metadata": {"sha": scope.sha, "owner_body_sha256": scope.body_sha256,
                         "max_cost_microusd": scope.max_cost},
        },
    )
    return created
