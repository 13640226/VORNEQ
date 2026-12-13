"""Hosted cutover policy candidate; no network, credentials or live trigger.

Observation authenticity is a boundary: callers must obtain it from independent
trusted adapters. Render metadata alone cannot meet this policy. No caller
can obtain a live authorization from this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from scripts.worker_release_governance import DIGEST, ID, SERVICE, SHA, WEB_SERVICE, Hold, timestamp, utc

WORKSPACE = "tea-da71asm1egvs73f1fec0"
RECEIPT_SERVICE = "dpg-dc27cpijnfac7393cdtg-a"
RECEIPT_DB = "vorneq_migration_receipts"
OLD_DB = "vorneq_staging_db_9i8v_r51y"
MAX_AGE = timedelta(seconds=60)


def _matches(pattern, value):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


@dataclass(frozen=True)
class RuntimeObservation:
    workspace: str
    worker_service: str
    web_service: str
    old_deployment: str
    old_sha: str
    target_sha: str
    web_sha: str
    barrier_id: str
    epoch: int
    observed_at: str
    auto_deploy_off: bool
    platform_restart_barrier: bool
    inventory_complete: bool
    old_processes: int
    legacy_consumers: int
    active_jobs: int
    unresolved_reservations: int
    gates_closed: bool
    backup_verified: bool
    schema_verified: bool
    receipt_resource: str
    receipt_database: str
    receipt_acl_verified: bool
    independent_witness_verified: bool


def validate_runtime_candidate(obs, now):
    if not isinstance(obs, RuntimeObservation):
        raise Hold("HOSTED_RUNTIME_MISSING")
    if (obs.workspace, obs.worker_service, obs.web_service,
            obs.receipt_resource, obs.receipt_database) != (
            WORKSPACE, SERVICE, WEB_SERVICE, RECEIPT_SERVICE, RECEIPT_DB):
        raise Hold("HOSTED_RESOURCE_IDENTITY_MISMATCH")
    if (not all(_matches(SHA, sha) for sha in (obs.old_sha, obs.target_sha, obs.web_sha))
            or obs.old_sha == obs.target_sha or obs.web_sha != obs.target_sha
            or not _matches(ID, obs.old_deployment) or not _matches(ID, obs.barrier_id)
            or type(obs.epoch) is not int or obs.epoch < 1):
        raise Hold("HOSTED_RELEASE_BINDING_MISMATCH")
    if not timedelta(0) <= utc(now) - timestamp(obs.observed_at) <= MAX_AGE:
        raise Hold("HOSTED_RUNTIME_STALE")
    if any(v is not True for v in (
            obs.auto_deploy_off, obs.platform_restart_barrier, obs.inventory_complete,
            obs.gates_closed, obs.backup_verified, obs.schema_verified,
            obs.receipt_acl_verified, obs.independent_witness_verified)):
        raise Hold("HOSTED_RUNTIME_PROOF_INCOMPLETE")
    if any(type(n) is not int or n != 0 for n in (
            obs.old_processes, obs.legacy_consumers, obs.active_jobs, obs.unresolved_reservations)):
        raise Hold("HOSTED_ACTIVE_OR_UNKNOWN_WORK")
    return "SYNTHETIC_POLICY_PASS_LIVE_HOLD"


def audit_render_metadata(service, deployment, database):
    """Negative evidence only. Never converts metadata into process proof."""
    if not all(isinstance(item, dict) for item in (service, deployment, database)):
        raise Hold("HOSTED_METADATA_UNAVAILABLE")
    if (service.get("id"), service.get("ownerId"), database.get("id")) != (
            SERVICE, WORKSPACE, RECEIPT_SERVICE):
        raise Hold("HOSTED_METADATA_IDENTITY_MISMATCH")
    details = service.get("serviceDetails")
    command = details.get("envSpecificDetails") if isinstance(details, dict) else None
    if not isinstance(command, dict):
        raise Hold("HOSTED_METADATA_INCOMPLETE")
    blockers = ["PROCESS_INVENTORY_UNPROVEN", "RESTART_BARRIER_UNPROVEN",
                "RECEIPT_SQL_ACL_UNPROVEN", "INDEPENDENT_WITNESS_UNPROVEN"]
    if service.get("autoDeploy") != "no" or service.get("autoDeployTrigger") != "off":
        blockers.append("AUTO_DEPLOY_NOT_VERIFIED_OFF")
    if service.get("suspended") != "suspended":
        blockers.append("WORKER_NOT_VERIFIED_SUSPENDED")
    start = command.get("startCommand")
    if not isinstance(start, str) or "sleep infinity" in start:
        blockers.append("WORKER_STARTUP_HEALTH_UNPROVEN")
    if command.get("buildCommand") != "bash scripts/build_ai_worker.sh":
        blockers.append("WORKER_BUILD_PARITY_UNPROVEN")
    if deployment.get("status") != "live":
        blockers.append("WORKER_DEPLOYMENT_UNVERIFIED")
    return tuple(blockers)


def validate_witness_binding(auth, sha, epoch, digest):
    if (not _matches(ID, auth) or not _matches(SHA, sha)
            or type(epoch) is not int or epoch != 1 or not _matches(DIGEST, digest)):
        raise Hold("HOSTED_WITNESS_BINDING_INVALID")
    return auth, sha, epoch, digest
