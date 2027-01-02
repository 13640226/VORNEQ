"""MP-F06: scripts/schema_gate.py with synthetic evidence. No network, no live database."""
import copy
import dataclasses
import hashlib
import io
import json
import re
import tempfile
import urllib.error
import zipfile
from datetime import datetime, timedelta, timezone
from email.message import Message
from pathlib import Path
from unittest import TestCase, mock

from django.core.management import CommandError, call_command
from django.db import connection, connections
from django.test import TransactionTestCase

from apps.core.management.commands.schema_gate_evidence import load_gate

sg = load_gate()
dc = sg.dc
ROOT = Path(sg.__file__).resolve().parents[1]
SHA, OTHER = "a" * 40, "b" * 40
NOW = datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)
OWNER = {"login": dc.DEFAULT_OWNER_LOGIN, "id": sg.OWNER_ID, "type": "User"}
MIGRATION_RUN, DEPLOY_RUN, DEPLOYMENT = 700, 800, 900
# Migrations of the first release that needs this gate (PR #967), among older ones.
FILES = [(path, sg.git_blob_id(path.encode())) for path in (
    "requirements.txt", "apps/ai_ledger/migrations/0001_initial.py", "apps/core/migrations/0011_batch.py",
    "apps/core/migrations/0012_product_release.py", "marketplace/migrations/0002_review.py",
    "marketplace/migrations/0003_product_release.py")]


def at(minutes):
    return (NOW + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def zipped(payload, name="evidence.json"):
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, raw)
    return buffer.getvalue()


class FakeGitHub(sg.EvidenceGitHub):
    """Answers like the REST API from plain dictionaries."""

    def __init__(self, world):
        super().__init__("synthetic", sg.REPOSITORY)
        self.world, self.calls = world, []

    def request(self, method, path, payload=None):
        self.calls.append(path)
        assert method == "GET", "the gate must never write"
        answer = self.world.answer(path)
        if isinstance(answer, Exception):
            raise answer
        return copy.deepcopy(answer)

    def download(self, path):
        self.calls.append(path)
        run = self.world.artifacts[int(path.split("/")[3])]
        return run["raw"]


class World:
    """A consistent staging release; tests break one thing at a time."""

    environment = "staging"

    def __init__(self):
        self.files = list(FILES)
        self.sha = SHA
        self.health = {"status": "ok", "schema_all_apps": "ok", "release": "c" * 40,
                       "database": {"vendor": "postgresql", "name": "app", "render_id": "dpg-synthetic00-a"}}
        self.targets = {"version": sg.VERSION, "repository": sg.REPOSITORY, "environments": {"staging": {"databases": {
            alias: {key: value for key, value in self.identity(alias).items() if key not in ("vendor", "timeline")}
            for alias in sg.DATABASES}}}}
        self.comments = [
            self.comment(1, f"OWNER-AUTH-MIGRATE MIGRATE-01 staging @ {SHA}", -50),
            self.comment(2, f"OWNER-AUTH-DEPLOY DEPLOY-01 staging @ {SHA}", -20),
            *(self.comment(3 + n, f"OWNER-HOLD {name} LIFTED staging @ {SHA}", -19)
              for n, name in enumerate(sg.BLOCKING_HOLDS))]
        self.migrations = [self.run(MIGRATION_RUN, "migrate-staging.yml", -40, "success")]
        self.deploy = self.run(DEPLOY_RUN, "deploy.yml", -5, None)
        self.deployments = [{"id": DEPLOYMENT, "created_at": at(-4), "description": "authorized by DEPLOY-01"}]
        self.statuses = {DEPLOYMENT: [{"state": "in_progress"}]}
        self.receipt = self.payload(sg.RECEIPT, self.migrations[0], -30) | {
            "authorization_id": "MIGRATE-01", "started_at": at(-35), "finished_at": at(-31), "result": "success"}
        self.verification = self.payload(sg.VERIFICATION, self.deploy, -2)
        self.job = {"name": "migrate", "run_id": MIGRATION_RUN, "run_attempt": 1, "head_sha": SHA,
                    "conclusion": "success", "completed_at": at(-30)}
        self.artifacts, self.errors, self.truncated = {}, {}, False
        self.edit_artifact = lambda artifact: artifact
        self.clock = lambda: NOW

    @staticmethod
    def identity(alias):
        return {"vendor": "postgresql", "name": "app" if alias == "default" else "app_ai_ledger",
                "render_id": "dpg-synthetic00-a", "cluster": "c" * 64, "timeline": 1}

    @staticmethod
    def comment(cid, body, minutes, **changes):
        return {"id": cid, "body": body, "user": dict(OWNER), "author_association": "OWNER",
                "created_at": at(minutes), "updated_at": at(minutes)} | changes

    def run(self, run_id, workflow, minutes, conclusion, **changes):
        return {"id": run_id, "run_number": run_id, "run_attempt": 1, "path": f".github/workflows/{workflow}",
                "head_branch": "main", "head_sha": self.sha, "event": "workflow_dispatch",
                "repository": {"full_name": sg.REPOSITORY}, "head_repository": {"full_name": sg.REPOSITORY},
                "actor": dict(OWNER), "triggering_actor": dict(OWNER), "run_started_at": at(minutes),
                "updated_at": at(minutes + 90_000), "conclusion": conclusion,     # as seen on old real runs
                "status": "completed" if conclusion else "in_progress"} | changes

    def manifest(self):
        return sg.Manifest.build(self.files)

    def payload(self, kind, run, minutes):
        databases = {}
        applied = sorted(f"{path.split('/')[-3]}.{Path(path).stem}" for path, _ in self.files if "/" in path)
        for alias in sg.DATABASES:
            databases[alias] = {"identity": self.identity(alias), "applied": [*applied, "auth.0001_initial"]}
            if kind == sg.VERIFICATION:
                databases[alias] |= {
                    "missing": {"tables": [], "columns": [], "constraints": []},
                    "required": [
                        {"app": path.split("/")[-3], "name": Path(path).stem, "path": path, "blob": blob}
                        for path, blob in self.files
                        if "/" in path and ("ai_ledger" in path) == (alias == "ai_ledger")]}
        databases["default"].get("required", []).append(
            {"app": "auth", "name": "0001_initial", "path": None, "blob": "d" * 40})
        return {"version": sg.VERSION, "kind": kind, "repository": sg.REPOSITORY, "environment": self.environment,
                "commit": SHA, "manifest": self.manifest().digest, "created_at": at(minutes), "databases": databases,
                "run": {"workflow": run["path"].rsplit("/", 1)[1], "id": run["id"], "attempt": run["run_attempt"]}}

    def _artifacts(self, run_id):
        kind, payload = ((sg.RECEIPT, self.receipt) if run_id != DEPLOY_RUN else (sg.VERIFICATION, self.verification))
        if payload is None:
            return {"total_count": 0, "artifacts": []}
        raw = zipped(payload)
        artifact = self.edit_artifact({
            "id": run_id * 10, "name": f"{kind}-{self.environment}-1", "expired": False, "size_in_bytes": len(raw),
            "digest": "sha256:" + hashlib.sha256(raw).hexdigest(), "workflow_run": {"id": run_id}, "raw": raw})
        self.artifacts[artifact["id"]] = artifact
        return {"total_count": 1, "artifacts": [artifact]}

    def answer(self, path):
        for part, error in self.errors.items():
            if part in path:
                return error
        if path == f"/git/commits/{SHA}":
            return {"sha": SHA, "tree": {"sha": "e" * 40}}
        if path.startswith("/git/trees/"):
            return {"sha": "e" * 40, "truncated": self.truncated, "tree": [
                {"path": name, "sha": blob, "type": "blob", "mode": "100644"} for name, blob in self.files]}
        if path.startswith("/issues/448/comments"):
            return self.comments
        if path.startswith("/actions/workflows/migrate-staging.yml/runs"):
            return {"total_count": len(self.migrations), "workflow_runs": self.migrations}
        if path == f"/actions/runs/{MIGRATION_RUN}/attempts/1/jobs?per_page=100":
            return {"total_count": 1, "jobs": [self.job]}
        if path == f"/actions/runs/{DEPLOY_RUN}/attempts/1":
            return self.deploy
        if match := re.fullmatch(r"/actions/runs/(\d+)/artifacts\?per_page=100", path):
            return self._artifacts(int(match[1]))
        if path.startswith("/deployments?"):
            return self.deployments
        if match := re.match(r"/deployments/(\d+)/statuses", path):
            return self.statuses[int(match[1])]
        raise AssertionError(f"unexpected request {path}")

    def check(self, environment=None, sha=SHA):
        return sg.check(FakeGitHub(self), environment or self.environment, sha, run_id=DEPLOY_RUN, run_attempt=1,
                        own_deployment_id=DEPLOYMENT, auth_issue=448, health=self.health, targets=self.targets,
                        clock=lambda: self.clock())


class GateCase(TestCase):
    def setUp(self):
        self.w = World()

    def denied(self, code, world=None, **arguments):
        with self.assertRaises(sg.GateDenied) as caught:
            (world or self.w).check(**arguments)
        self.assertEqual(caught.exception.code, code, str(caught.exception))
        return str(caught.exception)

    def each(self, code, **changes):
        """Every change alone, each on a fresh world, must be denied with this code."""
        for name, change in changes.items():
            with self.subTest(name):
                world = World()
                change(world)
                self.denied(code, world)


def db(world, kind, alias="default"):
    return getattr(world, kind)["databases"][alias]


class AcceptanceTests(GateCase):
    """AT-01 to AT-20 follow the numbering of the owner direction of 2027-01-01."""

    def test_at01_valid_evidence(self):
        result = self.w.check()
        self.assertEqual(result, {"environment": "staging", "commit": SHA, "manifest": self.w.manifest().digest,
                                  "migration_run": MIGRATION_RUN, "deploy_run": DEPLOY_RUN})

    def test_at02_missing_migration(self):
        for name in ("marketplace.0003_product_release", "core.0012_product_release", "auth.0001_initial"):
            with self.subTest(name):
                world = World()
                db(world, "verification")["applied"].remove(name)
                self.assertIn(name, self.denied("MIGRATION_MISSING", world))
        # Evidence that does not even mention the migration of the commit.
        entry = db(self.w, "verification")
        entry["required"] = [item for item in entry["required"] if item["name"] != "0012_product_release"]
        self.denied("REQUIRED_INCOMPLETE")

    def test_at03_partially_completed_migration(self):
        db(self.w, "receipt")["applied"].remove("core.0012_product_release")
        self.denied("RECEIPT_INCOMPLETE")
        self.each(
            "MIGRATION_MISSING",
            ledger=lambda w: db(w, "verification", "ai_ledger")["applied"].remove("ai_ledger.0001_initial"))

    def test_at04_failed_migration(self):
        self.each(
            "MIGRATION_FAILED",
            failed=lambda w: w.migrations[0].update(conclusion="failure"),
            cancelled=lambda w: w.migrations[0].update(conclusion="cancelled"),
            skipped=lambda w: w.migrations[0].update(conclusion="skipped"),
            job_skipped=lambda w: w.job.update(conclusion="skipped"),
            says_failed=lambda w: w.receipt.update(result="failed"),
            failed_after_success=lambda w: w.migrations.append(w.run(701, "migrate-staging.yml", -20, "failure")))
        self.w.migrations.append(self.w.run(701, "migrate-staging.yml", -20, None))
        self.denied("MIGRATION_RUNNING")
        self.w.migrations, self.w.receipt = [], None
        self.denied("RECEIPT_MISSING")

    def test_at05_wrong_database(self):
        for kind in ("receipt", "verification"):
            for alias in sg.DATABASES:
                for key, value in (("name", "other"), ("render_id", "dpg-other0000-a"), ("cluster", "f" * 64), ("vendor", "sqlite")):
                    with self.subTest(kind=kind, alias=alias, key=key):
                        world = World()
                        db(world, kind, alias)["identity"][key] = value
                        self.denied("WRONG_DATABASE", world)

    def test_at05_running_service_uses_another_database(self):
        self.each(
            "LIVE_DATABASE_DIFFERS",
            name=lambda w: w.health["database"].update(name="other"),
            instance=lambda w: w.health["database"].update(render_id="dpg-other0000-a"),
            unknown=lambda w: w.health["database"].update(name="unknown"))
        for health in (None, {}, [], {"database": None}, {"database": {"name": "app"}}):
            self.w.health = health
            self.denied("LIVE_DATABASE_UNKNOWN")

    def test_at05_unpinned_target_denies(self):
        def unpin(world, **values):
            world.targets["environments"]["staging"]["databases"]["default"].update(values)
        self.each(
            "TARGET_NOT_PINNED",
            null=lambda w: unpin(w, cluster=None), empty=lambda w: unpin(w, name=""),
            alias=lambda w: w.targets["environments"]["staging"]["databases"].pop("ai_ledger"),
            environment=lambda w: w.targets["environments"].clear(),
            repository=lambda w: w.targets.update(repository="x/y"), version=lambda w: w.targets.pop("version"))

    def test_shipped_targets_are_unpinned(self):
        """Until the owner pins real identities, every real request is denied."""
        self.w.targets = sg.load_targets()
        self.denied("TARGET_NOT_PINNED")
        self.assertEqual(set(self.w.targets["environments"]), set(dc.ENVIRONMENTS))

    def test_at06_wrong_environment(self):
        self.each(
            "WRONG_ENVIRONMENT",
            receipt=lambda w: w.receipt.update(environment="production"),
            verification=lambda w: w.verification.update(environment="production"))
        self.denied("WRONG_ENVIRONMENT", environment="prod")
        self.each("RUN_UNTRUSTED", workflow=lambda w: w.migrations[0].update(path=".github/workflows/migrate-production.yml"))

    def test_at07_wrong_commit(self):
        self.each(
            "WRONG_COMMIT",
            receipt=lambda w: w.receipt.update(commit=OTHER),
            verification=lambda w: w.verification.update(commit=OTHER),
            run=lambda w: w.migrations[0].update(head_sha=OTHER),
            newer_run_elsewhere=lambda w: w.migrations.append(
                w.run(701, "migrate-staging.yml", -20, "success", head_sha=OTHER)))
        for sha in ("a" * 39, "A" * 40, "main", None):
            self.denied("WRONG_COMMIT", sha=sha)

    def test_at08_stale_evidence(self):
        limit = -sg.MAX_VERIFICATION_AGE.total_seconds() / 60
        self.w.deploy["run_started_at"] = at(-20)
        self.w.verification["created_at"] = at(limit)
        self.w.check()                                            # exactly at the limit
        self.w.verification["created_at"] = at(limit - 1)
        self.denied("VERIFICATION_STALE")
        world = World()
        for key, minutes in (("started_at", -1445), ("finished_at", -1441), ("created_at", -1440)):
            world.receipt[key] = at(minutes)
        world.migrations[0].update(run_started_at=at(-1446))
        world.job["completed_at"] = at(-1440)
        world.comments[0].update(created_at=at(-1500), updated_at=at(-1500))
        self.denied("RECEIPT_STALE", world)

    def test_evidence_from_the_future_or_outside_its_run(self):
        self.each("EVIDENCE_FROM_FUTURE", verification=lambda w: w.verification.update(created_at=at(3)))
        self.each(
            "TIME_OUTSIDE_RUN",
            before=lambda w: w.receipt.update(created_at=at(-43)), after=lambda w: w.receipt.update(created_at=at(-27)),
            verification=lambda w: w.verification.update(created_at=at(-8)))
        self.each(
            "TIME_CONTRADICTION",
            reversed=lambda w: w.receipt.update(started_at=at(-31), finished_at=at(-35)),
            before_run=lambda w: w.receipt.update(started_at=at(-45)),
            finished_later=lambda w: w.receipt.update(finished_at=at(-29)))

    def test_verification_must_follow_the_migration(self):
        self.w.migrations[0].update(run_started_at=at(-3))
        self.w.job["completed_at"] = at(0)
        self.w.receipt.update(started_at=at(-3), finished_at=at(-1), created_at=at(-1))
        self.denied("TIME_CONTRADICTION")

    def test_at09_forged_receipt(self):
        def artifact(**changes):
            return lambda w: setattr(w, "edit_artifact", lambda a: a | changes if a["id"] == 7000 else a)
        self.each(
            "ARTIFACT_UNTRUSTED",
            content=artifact(raw=zipped({"forged": True})), no_digest=artifact(digest=None), weak=artifact(digest="md5:1"),
            expired=artifact(expired=True), other_run=artifact(workflow_run={"id": 1}), no_run=artifact(workflow_run=None),
            size=artifact(size_in_bytes=sg.MAX_ARTIFACT_BYTES + 1), size_type=artifact(size_in_bytes="9"),
            id_type=artifact(workflow_run={"id": "700"}))
        self.each(
            "RUN_UNTRUSTED",
            fork=lambda w: w.migrations[0].update(head_repository={"full_name": "x/VORNEQ"}),
            branch=lambda w: w.migrations[0].update(head_branch="feature"),
            workflow=lambda w: w.migrations[0].update(path=".github/workflows/other.yml"),
            event=lambda w: w.migrations[0].update(event="push"),
            actor=lambda w: w.migrations[0].update(actor=OWNER | {"id": 1}),
            rerun_by_other=lambda w: w.migrations[0].update(triggering_actor=OWNER | {"id": 1}),
            job_of_other_run=lambda w: w.job.update(run_id=1), job_of_other_attempt=lambda w: w.job.update(run_attempt=2),
            job_of_other_commit=lambda w: w.job.update(head_sha=OTHER), no_migrate_job=lambda w: w.job.update(name="x"),
            deploy_actor=lambda w: w.deploy.update(actor=None),
            deploy_finished=lambda w: w.deploy.update(status="completed"))
        self.each("RECEIPT_MISSING", name=artifact(name="migration-receipt-staging-2"))

    def test_at10_replayed_receipt(self):
        self.each(
            "RUN_MISMATCH",
            other_run=lambda w: w.receipt["run"].update(id=699),
            other_attempt=lambda w: w.receipt["run"].update(attempt=2),
            other_workflow=lambda w: w.receipt["run"].update(workflow="deploy.yml"),
            verification_of_earlier_deploy=lambda w: w.verification["run"].update(id=799))
        # A receipt presented as verification and the reverse.
        self.each(
            "EVIDENCE_MALFORMED",
            as_verification=lambda w: setattr(w, "verification", w.receipt),
            as_receipt=lambda w: setattr(w, "receipt", w.verification))

    def test_at11_manifest_mismatch(self):
        self.each(
            "MANIFEST_MISMATCH",
            receipt=lambda w: w.receipt.update(manifest="0" * 64),
            verification=lambda w: w.verification.update(manifest="0" * 64),
            edited_migration=lambda w: w.files.__setitem__(3, (w.files[3][0], "0" * 40)),
            new_migration=lambda w: w.files.append(("apps/core/migrations/0013_x.py", "0" * 40)),
            dependencies=lambda w: w.files.__setitem__(0, ("requirements.txt", "0" * 40)))
        # Same digest claimed, but the list inside differs from the commit.
        db(self.w, "verification")["required"][0]["blob"] = "0" * 40
        self.denied("REQUIRED_INCOMPLETE")

    def test_at12_github_unavailable(self):
        paths = ("/deployments?", "/deployments/900/statuses", "migrate-staging.yml", "/actions/runs/700/artifacts",
                 "/actions/runs/800/attempts", "/git/commits", "/git/trees", "/issues/448")
        other = [{"id": 901, "created_at": at(-3)}]
        for error in (urllib.error.URLError("down"), TimeoutError(), ConnectionResetError(),
                      urllib.error.HTTPError("u", 502, "bad", Message(), None),
                      urllib.error.HTTPError("u", 429, "slow", Message(), None)):
            for path in paths:
                with self.subTest(error=type(error).__name__, path=path):
                    world = World()
                    world.deployments += other
                    world.statuses[901] = [{"state": "success"}]
                    world.errors = {path.replace("900", "901"): error}
                    self.denied("GITHUB_UNAVAILABLE", world)

    def test_at13_github_denies_permission(self):
        for status in (401, 403, 404):
            for path in ("migrate-staging.yml", "/actions/runs/700/artifacts", "/git/trees", "/issues/448", "/deployments?"):
                with self.subTest(status=status, path=path):
                    world = World()
                    world.errors = {path: urllib.error.HTTPError("u", status, "no", Message(), None)}
                    self.denied("GITHUB_DENIED", world)

    def test_at14_schema_differs_despite_a_successful_receipt(self):
        for part in ("tables", "columns", "constraints"):
            for alias in sg.DATABASES:
                with self.subTest(part=part, alias=alias):
                    world = World()
                    db(world, "verification", alias)["missing"][part].append("marketplace_deliveryhold")
                    self.assertNotIn("deliveryhold", self.denied("SCHEMA_MISMATCH", world))

    def test_at15_health_200_is_no_evidence(self):
        self.assertEqual((self.w.health["status"], self.w.health["schema_all_apps"]), ("ok", "ok"))
        self.w.verification = None
        self.denied("VERIFICATION_MISSING")
        world = World()
        db(world, "verification")["missing"]["tables"].append("t")
        self.denied("SCHEMA_MISMATCH", world)

    def test_at16_database_rolled_back_after_the_receipt(self):
        self.each("DATABASE_RESTORED", recovery=lambda w: db(w, "verification")["identity"].update(timeline=2))
        self.each("MIGRATION_MISSING", dump=lambda w: db(w, "verification")["applied"].remove("core.0012_product_release"))
        self.each(
            "DATABASE_CHANGED_SINCE_RECEIPT",
            other=lambda w: db(w, "verification")["applied"].append("axes.0001_initial"),
            removed=lambda w: db(w, "receipt")["applied"].append("axes.0001_initial"))

    def test_database_ahead_of_the_commit(self):
        for kind in ("receipt", "verification"):
            db(self.w, kind)["applied"].append("core.0013_later")
        self.assertIn("core.0013_later", self.denied("DATABASE_AHEAD"))

    def test_at17_concurrent_deploys(self):
        def other(world, state, minutes=-3):
            world.deployments.insert(0, {"id": 901, "created_at": at(minutes), "description": "authorized by X"})
            world.statuses[901] = [{"state": state}] if state else []
        self.each("DEPLOY_RUNNING", **{
            str(state): (lambda w, state=state: other(w, state))
            for state in ("in_progress", "queued", "pending", "surprise", None)})
        for state, minutes in (("success", -3), ("failure", -3), ("in_progress", -121)):    # ended, or long dead
            world = World()
            other(world, state, minutes)
            world.check()
        self.each("DEPLOYMENTS_UNAVAILABLE", own=lambda w: w.deployments.clear(),
                  time=lambda w: w.deployments.append({"id": 901}))

    def test_at18_revoked_or_missing_migration_authorization(self):
        self.each("MIGRATION_AUTHORIZATION_REVOKED", revoked=lambda w: w.comments.append(
            w.comment(9, "OWNER-AUTH-MIGRATE-REVOKE MIGRATE-01", -1)))
        self.each(
            "MIGRATION_NOT_AUTHORIZED",
            none=lambda w: w.comments.pop(0),
            edited=lambda w: w.comments[0].update(updated_at=at(-49)),
            after_the_fact=lambda w: w.comments[0].update(created_at=at(-34), updated_at=at(-34)),
            deploy_id_used=lambda w: w.receipt.update(authorization_id="DEPLOY-01"),
            other_env=lambda w: w.comments[0].update(body=f"OWNER-AUTH-MIGRATE MIGRATE-01 production @ {SHA}"),
            other_sha=lambda w: w.comments[0].update(body=f"OWNER-AUTH-MIGRATE MIGRATE-01 staging @ {OTHER}"),
            not_owner=lambda w: w.comments[0].update(author_association="COLLABORATOR"),
            same_login_other_account=lambda w: w.comments[0].update(user=OWNER | {"id": 1}))

    def test_at19_active_hold(self):
        for index, name in enumerate(sg.BLOCKING_HOLDS, 2):
            self.each(
                "HOLD_ACTIVE",
                silence=lambda w: w.comments.pop(index),
                set_again=lambda w: w.comments.append(w.comment(9, f"OWNER-HOLD {name} ACTIVE", -1)),
                set_again_edited=lambda w: w.comments.append(
                    w.comment(9, f"OWNER-HOLD {name} ACTIVE", -2, updated_at=at(-1))),
                edited_lift=lambda w: w.comments[index].update(updated_at=at(-1)),
                other_commit=lambda w: w.comments[index].update(body=f"OWNER-HOLD {name} LIFTED staging @ {OTHER}"),
                other_environment=lambda w: w.comments[index].update(body=f"OWNER-HOLD {name} LIFTED production @ {SHA}"),
                lifted_by_other=lambda w: w.comments[index].update(user=OWNER | {"id": 1}))
        self.each("HOLD_UNCLEAR", typo=lambda w: w.comments.append(w.comment(9, "OWNER-HOLD LIVE_RELEASE_HOLD AKTIV", -1)))

    def test_hold_set_while_the_gate_is_reading(self):
        self.w.verification["created_at"] = at(0)
        original, world = self.w.answer, self.w

        def answer(path):
            if path.startswith("/git/trees/"):
                world.comments.append(world.comment(9, "OWNER-HOLD LIVE_RELEASE_HOLD ACTIVE", 0))
            return original(path)
        self.w.answer = answer
        self.denied("HOLD_ACTIVE")

    def test_at20_malformed_evidence(self):
        def nested(world, kind, *path, value):
            target = getattr(world, kind)
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
        cases = {}
        for kind in ("receipt", "verification"):
            for path, value in (
                (("version",), "v0"), (("kind",), "x"), (("run",), None), (("run", "id"), "700"), (("run", "id"), True),
                (("run", "attempt"), 0), (("databases",), []), (("databases", "default"), None), (("extra",), 1),
                (("databases", "third"), {}), (("databases", "default", "applied"), "core.0012"),
                (("databases", "default", "applied"), ["core"]), (("databases", "default", "applied"), ["a.1", "a.1"]),
                (("databases", "default", "applied"), [1]), (("databases", "default", "identity", "timeline"), True),
                (("databases", "default", "identity", "name"), None), (("created_at",), "yesterday"),
                (("created_at",), "2027-02-30T00:00:00Z"), (("manifest",), "xyz"),
            ):
                cases[f"{kind} {path} {value}"] = lambda w, k=kind, p=path, v=value: nested(w, k, *p, value=v)
        for value in (None, [None], [{"app": "core"}],
                      [{"app": "core", "name": "x/y", "path": None, "blob": "0" * 40}],
                      [{"app": "core", "name": "x", "path": 1, "blob": "0" * 40}]):
            cases[f"required {value}"] = lambda w, v=value: nested(w, "verification", "databases", "default", "required", value=v)
        for name, value in (("applied", ["core."]), ("applied", [".x"]), ("applied", ["co-re.x"]), ("applied", ["a." + "x" * 600])):
            cases[f"{name} {value[0][:9]}"] = lambda w, n=name, v=value: nested(w, "receipt", "databases", "default", n, value=v)
        for key, value in (("name", ""), ("name", 5), ("cluster", "")):
            cases[f"identity {key} {value!r}"] = lambda w, k=key, v=value: nested(
                w, "receipt", "databases", "default", "identity", k, value=v)
        cases["blob"] = lambda w: nested(w, "verification", "databases", "default", "required", 0, "blob", value="main")
        cases["blob type"] = lambda w: nested(w, "verification", "databases", "default", "required", 0, "blob", value=7)
        cases["app type"] = lambda w: nested(w, "verification", "databases", "default", "required", 0, "app", value=7)
        cases["manifest type"] = lambda w: nested(w, "receipt", "manifest", value=7)
        cases["missing"] = lambda w: nested(w, "verification", "databases", "default", "missing", value={"tables": []})
        cases["missing false"] = lambda w: nested(w, "verification", "databases", "default", "missing", "tables", value=False)
        self.each("EVIDENCE_MALFORMED", **cases)

    def test_at20_raw_bytes(self):
        good = json.dumps(self.w.receipt)
        for raw in (b"", b"[]", b"null", b"\xff", b"{", good.replace('{"version"', '{"version": "x", "version"', 1).encode(),
                    b'{"a": NaN}', b'{"a": 1.5}', b"[" * 100_000):
            with self.subTest(raw[:20]), self.assertRaises(sg.GateDenied) as caught:
                sg.parse_json(raw)
            self.assertEqual(caught.exception.code, "EVIDENCE_MALFORMED")
        two = io.BytesIO()
        with zipfile.ZipFile(two, "w") as archive:
            archive.writestr("evidence.json", "{}")
            archive.writestr("more", "")
        bomb = zipped(b" " * (sg.MAX_ARTIFACT_BYTES + 1))
        for raw in (b"no zip", zipped({}, "../evidence.json"), two.getvalue(), bomb):
            with self.assertRaises(sg.GateDenied) as caught:
                sg._only_file(raw)
            self.assertEqual(caught.exception.code, "EVIDENCE_MALFORMED")

    def test_at20_unexpected_answers(self):
        tree = {"sha": "e" * 40, "truncated": False, "tree": []}
        run = self.w.migrations[0]
        for code, path, answers in (
            ("MANIFEST_UNAVAILABLE", "/git/commits", ([], None, {"sha": OTHER, "tree": {"sha": "e" * 40}}, {"sha": SHA},
                                                      {"sha": SHA, "tree": {"sha": "main"}})),
            ("MANIFEST_UNAVAILABLE", "/git/trees", ([], tree | {"sha": "f" * 40}, tree | {"tree": None}, {"tree": []})),
            ("RUNS_UNAVAILABLE", "migrate-staging.yml", (None, [], {}, {"workflow_runs": {}}, {"workflow_runs": [None]},
                                                         {"workflow_runs": [run | {"run_number": "7"}]})),
            ("RUN_UNTRUSTED", "migrate-staging.yml", tuple({"workflow_runs": [run | change]} for change in (
                {"id": "700"}, {"id": 0}, {"run_attempt": None}, {"run_attempt": True}))),
            ("RUN_UNTRUSTED", "/actions/runs/800/attempts", (None, [], self.w.deploy | {"id": 801},
                                                             self.w.deploy | {"run_attempt": 2})),
            ("COMMENTS_MALFORMED", "/issues/448", ([None], [{}], [{"id": 1, "created_at": None}, {"id": 2, "created_at": ""}])),
            ("GITHUB_MALFORMED", "/issues/448", ({}, None)),
            ("GITHUB_MALFORMED", "/actions/runs/700/artifacts", ({"total_count": 2, "artifacts": []}, [], None)),
            ("DEPLOYMENTS_UNAVAILABLE", "/deployments?", ([None], [], {"message": "x"})),
        ):
            for answer in answers:
                with self.subTest(path=path, answer=str(answer)[:60]):
                    world = World()
                    world.errors = {path: answer}
                    self.denied(code, world)
        with mock.patch.object(sg, "evaluate", side_effect=RuntimeError("bug")):
            self.denied("UNEXPECTED")

    def test_contradictions_inside_the_requirements(self):
        def required(world, alias="default"):
            return db(world, "verification", alias)["required"]

        def rename(world):
            required(world)[0]["name"] = "0099_other"
        self.each("REQUIRED_EMPTY", empty=lambda w: required(w, "ai_ledger").clear())
        self.each(
            "REQUIRED_AMBIGUOUS",
            twice=lambda w: required(w).append(dict(required(w)[0])),
            path_twice=lambda w: required(w).append(required(w)[0] | {"app": "x"}),
            other_alias=lambda w: required(w, "ai_ledger").append(dict(required(w)[0])),
            renamed=rename)
        self.each("WRONG_REPOSITORY", receipt=lambda w: w.receipt.update(repository="x/VORNEQ"),
                  verification=lambda w: w.verification.update(repository="x/VORNEQ"))

    def test_statement_for_another_id_changes_nothing(self):
        self.w.comments += [self.w.comment(9, "OWNER-AUTH-MIGRATE-REVOKE MIGRATE-02", -1),
                            self.w.comment(10, "OWNER-HOLD SOMETHING_ELSE ACTIVE", -1)]
        self.w.check()

    def test_evaluate_does_not_rely_on_its_caller(self):
        gh = FakeGitHub(self.w)
        facts = sg.Facts("staging", SHA, self.w.manifest(), self.w.targets, self.w.comments,
                         gh.evidence(gh.latest_migration("staging", SHA), sg.RECEIPT, "staging"),
                         gh.evidence(gh.deploy_run(DEPLOY_RUN, 1), sg.VERIFICATION, "staging"), self.w.health, NOW)
        sg.evaluate(facts)
        for code, change in (("WRONG_ENVIRONMENT", {"environment": "prod"}), ("WRONG_COMMIT", {"sha": "a" * 7}),
                             ("COMMENTS_UNAVAILABLE", {"comments": None})):
            with self.assertRaises(sg.GateDenied) as caught:
                sg.evaluate(dataclasses.replace(facts, **change))
            self.assertEqual(caught.exception.code, code)
        for value in (None, "2027-1-1T1:1:1Z", "2027-01-01T00:00:00+00:00"):
            with self.assertRaises(sg.GateDenied):
                sg.parse_time(value)

    def test_duplicate_artifact(self):
        original = self.w._artifacts
        self.w._artifacts = lambda run: {"total_count": 2, "artifacts": original(run)["artifacts"] * 2}
        self.denied("EVIDENCE_AMBIGUOUS")


class ConfidentialityTests(GateCase):
    """SG-C01 to SG-C07 of the handoff V1.1; SG-C08 to SG-C15 are AT-02, 05, 14, 07, 08, 09, 17 and 18."""

    SENTINEL = "synthetic-sentinel-pw"
    URL = f"postgres://mark:{SENTINEL}@mark-host.invalid:5432/app"

    def places(self):
        """Every text value of both kinds of evidence, as (kind, path)."""
        def walk(value, path):
            if isinstance(value, dict):
                for key, item in value.items():
                    yield from walk(item, (*path, key))
            elif isinstance(value, list):
                for index in range(min(len(value), 2)):
                    yield from walk(value[index], (*path, index))
            elif isinstance(value, str) or value is None:
                yield path
        for kind in ("receipt", "verification"):
            for path in walk(getattr(World(), kind), ()):
                yield kind, path

    def test_sgc01_sgc02_public_names_are_accepted(self):
        for world in (self.w,):
            for alias, name in (("default", "vorneq"), ("ai_ledger", "vorneq_ai_ledger")):
                for kind in ("receipt", "verification"):
                    db(world, kind, alias)["identity"]["name"] = name
                world.targets["environments"]["staging"]["databases"][alias]["name"] = name
            world.health["database"]["name"] = "vorneq"
            world.check()

    def test_sgc03_to_sgc05_credential_in_any_field_is_rejected(self):
        places = list(self.places())
        self.assertGreater(len(places), 30)
        for kind, path in places:
            for value in (self.SENTINEL, self.URL):
                with self.subTest(kind=kind, path=path):
                    world = World()
                    target = getattr(world, kind)
                    for key in path[:-1]:
                        target = target[key]
                    target[path[-1]] = value
                    with self.assertRaises(sg.GateDenied) as caught:
                        world.check()
                    self.assertFalse(self.SENTINEL in str(caught.exception), "denial repeats the value")

    def test_sgc03_missing_objects_cannot_carry_text(self):
        for part in ("tables", "columns", "constraints"):
            db(self.w, "verification")["missing"][part] = [self.URL]
            self.assertFalse(self.SENTINEL in self.denied("EVIDENCE_MALFORMED"), "denial repeats the value")
            self.w = World()

    def test_sgc05_format_alone_rejects_addresses(self):
        """Before any comparison, so the value is refused even where nothing is known about it."""
        receipt, verification = World().receipt, World().verification
        for payload, path, value in (
            *((payload, ("databases", "default", "identity", key), self.URL)
              for payload in (receipt, verification) for key in ("vendor", "name", "render_id", "cluster")),
            (receipt, ("databases", "default", "applied"), [f"unknown.{self.URL}"]),
            (verification, ("databases", "default", "required", 0, "path"), self.URL),
            (receipt, ("authorization_id",), self.URL), (receipt, ("authorization_id",), None),
        ):
            changed = copy.deepcopy(payload)
            target = changed
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            with self.subTest(path), self.assertRaises(sg.GateDenied) as caught:
                sg.check_format(changed, payload["kind"])
            self.assertEqual(caught.exception.code, "EVIDENCE_MALFORMED")

    def test_sgc06_additional_fields_are_rejected(self):
        for name in ("password", "user", "host", "DATABASE_URL", "environ", self.SENTINEL):
            for where in ((), ("run",), ("databases",), ("databases", "default"), ("databases", "default", "identity"),
                          ("databases", "default", "missing"), ("databases", "default", "required", 0)):
                world = World()
                target = world.verification
                for key in where:
                    target = target[key]
                target[name] = self.SENTINEL
                with self.subTest(name=name, where=where):
                    self.assertFalse(self.SENTINEL in self.denied("EVIDENCE_MALFORMED", world), "denial repeats the value")

    def test_sgc07_errors_of_github_are_not_repeated(self):
        for error in (urllib.error.URLError(self.URL), urllib.error.HTTPError(self.URL, 500, self.SENTINEL, Message(), None),
                      OSError(self.URL), RuntimeError(self.URL), KeyError(self.SENTINEL)):
            self.w.errors = {"/git/trees": error}
            with self.assertRaises(sg.GateDenied) as caught:
                self.w.check()
            self.assertFalse(self.SENTINEL in str(caught.exception), "denial repeats the value")


class ManifestTests(GateCase):
    def test_future_migrations_need_no_change_of_the_gate(self):
        self.w.files += [("apps/brandnew/migrations/0001_initial.py", "1" * 40), ("library/migrations/0009_x.py", "2" * 40)]
        self.w.receipt = self.w.payload(sg.RECEIPT, self.w.migrations[0], -30) | {
            k: self.w.receipt[k] for k in ("authorization_id", "started_at", "finished_at", "result")}
        self.w.verification = self.w.payload(sg.VERIFICATION, self.w.deploy, -2)
        self.w.check()
        db(self.w, "verification")["applied"].remove("brandnew.0001_initial")
        self.denied("MIGRATION_MISSING")
        source = Path(sg.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(source, r"0003|0012|marketplace")

    def test_tree_must_be_complete_and_regular(self):
        self.w.truncated = True
        self.denied("MANIFEST_UNAVAILABLE")
        original = World.answer
        for change in ({"mode": "120000"}, {"type": "commit"}):
            world = World()

            def answer(path, world=world, change=change):
                found = original(world, path)
                if path.startswith("/git/trees/"):
                    found["tree"][2].update(change)
                return found
            world.answer = answer
            self.denied("MANIFEST_MALFORMED", world)
        self.each("MANIFEST_INCOMPLETE", no_dependencies=lambda w: w.files.pop(0))
        self.each("MANIFEST_EMPTY", nothing=lambda w: w.files.__delitem__(slice(1, None)))
        self.each("MANIFEST_MALFORMED", short=lambda w: w.files.__setitem__(1, (w.files[1][0], "abc")),
                  type=lambda w: w.files.__setitem__(1, (w.files[1][0], None)))
        self.each("MANIFEST_AMBIGUOUS", twice=lambda w: w.files.append(w.files[1]))

    def test_which_files_count(self):
        for path in ("requirements.txt", "marketplace/migrations/0003_x.py", "apps/core/migrations/custom.py"):
            self.assertTrue(sg.is_manifest_path(path))
        for path in ("migrations/0001.py", "apps/core/migrations/__init__.py", "apps/core/migrations/a/b.py",
                     "docs/requirements.txt", "apps/core/migrations/0001.sql", None):
            self.assertFalse(sg.is_manifest_path(path))

    def test_folder_and_git_agree_on_blob_ids(self):
        self.assertEqual(sg.git_blob_id(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")
        with tempfile.TemporaryDirectory() as folder:
            for path in ("requirements.txt", "a/migrations/0001_x.py", "a/migrations/__init__.py", ".git/migrations/x.py"):
                file = Path(folder, path)
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(path.encode())
            found = sg.manifest_from_folder(Path(folder))
        self.assertEqual([path for path, _ in found.files], ["a/migrations/0001_x.py", "requirements.txt"])


class ReleaseOrderTests(GateCase):
    """authorize_release keeps every check of deploy_control.py and adds the gate."""

    def authorize(self, preflight=None, expected="DEPLOY-01"):
        gh = FakeGitHub(self.w)
        with mock.patch.object(dc, "preflight", preflight or (lambda *a, **k: "DEPLOY-01")):
            return sg.authorize_release(
                gh, "staging", SHA, auth_issue=448, actor=OWNER["login"], triggering_actor=OWNER["login"],
                expected_auth_id=expected, own_deployment_id=DEPLOYMENT, run_id=DEPLOY_RUN, run_attempt=1,
                health=self.w.health, targets=self.w.targets, clock=lambda: NOW)

    def test_both_must_agree(self):
        self.assertEqual(self.authorize(), "DEPLOY-01")
        with self.assertRaisesRegex(dc.DeployRejected, "not contained"):
            self.authorize(mock.Mock(side_effect=dc.DeployRejected("sha is not contained in main")))
        with self.assertRaisesRegex(sg.GateDenied, "DEPLOY_AUTHORIZATION_CHANGED"):
            self.authorize(expected="DEPLOY-02")
        self.w.verification = None
        with self.assertRaisesRegex(sg.GateDenied, "VERIFICATION_MISSING"):
            self.authorize()

    def test_at18_deploy_authorization_revoked_during_the_check(self):
        original, world, reads = self.w.answer, self.w, []

        def answer(path):
            if path.startswith("/issues/448"):
                reads.append(1)
                if len(reads) == 2:
                    world.comments.append(world.comment(9, "OWNER-AUTH-DEPLOY-REVOKE DEPLOY-01", 0))
            return original(path)
        self.w.answer = answer
        with self.assertRaisesRegex(sg.GateDenied, "DEPLOY_AUTHORIZATION_CHANGED"):
            self.authorize()

    def test_new_deploy_authorization_during_the_check(self):
        original, world, reads = self.w.answer, self.w, []

        def answer(path):
            if path.startswith("/issues/448"):
                reads.append(1)
                if len(reads) == 2:
                    world.comments.append(world.comment(9, f"OWNER-AUTH-DEPLOY DEPLOY-02 staging @ {SHA}", 0))
            return original(path)
        self.w.answer = answer
        with self.assertRaisesRegex(sg.GateDenied, "DEPLOY_AUTHORIZATION_CHANGED"):
            self.authorize()

    def test_real_preflight_still_decides_first(self):
        with self.assertRaisesRegex(dc.DeployRejected, "started by the owner"):
            sg.authorize_release(
                FakeGitHub(self.w), "staging", SHA, auth_issue=448, actor="x", triggering_actor="x",
                expected_auth_id="DEPLOY-01", own_deployment_id=DEPLOYMENT, run_id=DEPLOY_RUN, run_attempt=1,
                health=self.w.health, targets=self.w.targets)


class TransportTests(TestCase):
    def setUp(self):
        self.gh = sg.EvidenceGitHub("synthetic-token", sg.REPOSITORY)

    def open_with(self, *answers):
        self.sent, answers = [], list(answers)

        def opened(request, timeout):
            self.sent.append(request)
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        return mock.patch.object(sg.urllib.request, "build_opener", lambda *handlers: mock.Mock(open=opened))

    @staticmethod
    def redirect(location, code=302):
        headers = Message()
        headers["Location"] = location
        return urllib.error.HTTPError("u", code, "found", headers, None)

    def test_token_is_not_sent_to_the_storage(self):
        with self.open_with(self.redirect("https://storage.invalid/x"), io.BytesIO(b"zip")):
            self.assertEqual(self.gh.download("/actions/artifacts/1/zip"), b"zip")
        self.assertIn("synthetic-token", self.sent[0].headers["Authorization"])
        self.assertFalse("synthetic-token" in str(self.sent[1].headers) + self.sent[1].full_url, "token left GitHub")

    def test_unexpected_downloads(self):
        big = io.BytesIO(b"x" * (sg.MAX_ARTIFACT_BYTES + 1))
        for answers in ([io.BytesIO(b"direct")], [self.redirect("http://storage.invalid/x")], [self.redirect("")],
                        [self.redirect("https://storage.invalid/x"), big]):
            with self.open_with(*answers), self.assertRaises(sg.GateDenied):
                self.gh.download("/actions/artifacts/1/zip")
        with self.open_with(self.redirect("", 403)), self.assertRaises(urllib.error.HTTPError):
            self.gh.download("/actions/artifacts/1/zip")

    def test_other_repository(self):
        with self.assertRaises(sg.GateDenied):
            sg.EvidenceGitHub("t", "x/VORNEQ")

    def test_health_reads_the_body_of_any_status(self):
        body = b'{"database": {"name": "app"}}'
        error = urllib.error.HTTPError("u", 503, "degraded", Message(), io.BytesIO(body))
        with mock.patch.object(sg.urllib.request, "urlopen", side_effect=error):
            self.assertEqual(sg.fetch_health("https://x.invalid")["database"]["name"], "app")
        for problem in ({"side_effect": urllib.error.URLError("down")}, {"return_value": io.BytesIO(b"<html>")}):
            with mock.patch.object(sg.urllib.request, "urlopen", **problem):
                self.assertIsNone(sg.fetch_health("https://x.invalid"))


class CommandLineTests(TestCase):
    def run_main(self, *arguments, **environ):
        err = io.StringIO()
        with mock.patch.dict(sg.os.environ, environ, clear=True), mock.patch("sys.stderr", err), \
                mock.patch.object(sg.urllib.request, "urlopen", side_effect=urllib.error.URLError("offline")):
            return sg.main(list(arguments)), err.getvalue()

    def test_missing_configuration_denies(self):
        arguments = ("check", "--environment", "staging", "--sha", SHA, "--deployment-id", "1")
        base = {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": sg.REPOSITORY}
        complete = base | {"GITHUB_RUN_ID": "1", "GITHUB_RUN_ATTEMPT": "1", "STAGING_BASE_URL": "https://x.invalid"}
        for environ in ({}, base, base | {"GITHUB_RUN_ID": "x", "GITHUB_RUN_ATTEMPT": "1"}, complete):
            code, text = self.run_main(*arguments, **environ)
            self.assertEqual(code, 1)
            self.assertTrue(text.startswith("SCHEMA_GATE_DENY "), text)
        self.assertIn("GITHUB_UNAVAILABLE", text)

    def test_gate_is_not_active(self):
        for file in (ROOT / ".github" / "workflows").glob("*.yml"):
            self.assertNotIn("schema_gate", file.read_text(encoding="utf-8"), file.name)
        self.assertNotIn("schema_gate", (ROOT / "scripts" / "deploy_control.py").read_text(encoding="utf-8"))


class EvidenceCommandTests(TransactionTestCase):
    """The command against the disposable PostgreSQL of the test run."""

    databases = {"default", "ai_ledger"}

    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL only")
        # Other tests of a full run leave parts of the shared schema unapplied (C02 stage C: memory).
        for alias in sorted(self.databases):
            call_command("migrate", database=alias, verbosity=0)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name, "evidence.json")

    def write(self, kind, **extra):
        call_command("schema_gate_evidence", kind, environment="staging", commit=SHA, workflow="deploy.yml", run_id=1,
                     run_attempt=1, output=self.file, stdout=io.StringIO(), **extra)
        return sg.parse_json(self.file.read_bytes())

    def sql(self, statement, alias="default"):
        with connections[alias].cursor() as cursor:
            cursor.execute(statement)

    def test_real_schema_is_described_completely(self):
        payload = self.write(sg.VERIFICATION)
        manifest = sg.manifest_from_folder(ROOT)
        self.assertEqual(payload["manifest"], manifest.digest)
        found = {item["path"]: item["blob"] for entry in payload["databases"].values() for item in entry["required"]
                 if item["path"]}
        self.assertEqual(found, manifest.migrations)
        for entry in payload["databases"].values():
            self.assertEqual(entry["missing"], {"tables": [], "columns": [], "constraints": []})
        receipt = self.write(sg.RECEIPT, started_at=at(0), authorization_id="MIGRATE-01")
        for alias in sg.DATABASES:
            for key in ("identity", "applied"):
                self.assertEqual(receipt["databases"][alias][key], payload["databases"][alias][key])

    def test_evidence_names_no_user_password_or_host(self):
        # Unmistakable values on the open connections: in CI user and password equal the product name.
        marks = {"USER": "mark-user", "PASSWORD": "mark-password", "HOST": "mark-host.invalid", "PORT": "59999"}
        for alias in self.databases:
            connections[alias].ensure_connection()
        with mock.patch.dict(connections["default"].settings_dict, marks), \
                mock.patch.dict(connections["ai_ledger"].settings_dict, marks):
            for kind, extra in ((sg.VERIFICATION, {}), (sg.RECEIPT, {"started_at": at(0), "authorization_id": "MIGRATE-01"})):
                payload = self.write(kind, **extra)
                text = self.file.read_text(encoding="utf-8")
                # Fixed message: a failing test must not print the evidence into a public log.
                self.assertFalse(any(mark in text for mark in marks.values()), "evidence contains a connection value")
                self.assertEqual(payload["databases"]["default"]["identity"]["render_id"], "other")

    def test_sgc04_secret_in_a_public_field_writes_nothing(self):
        """The last guard of the command, if a secret ever reached a field that accepts it."""
        from apps.core.management.commands import schema_gate_evidence as command
        sentinel = "syntheticsentinelpw"       # fits the alphabet of a name
        places = {"_identity": {"vendor": "postgresql", "name": f"db_{sentinel}", "render_id": "other",
                                "cluster": "c" * 64, "timeline": 1},
                  "_applied": [f"app.{sentinel}"],
                  "_missing": {"tables": [sentinel], "columns": [], "constraints": []}}
        with mock.patch.dict(connections["default"].settings_dict, {"PASSWORD": sentinel}):
            for name, value in places.items():
                with self.subTest(name), mock.patch.object(command, name, return_value=value), \
                        self.assertRaises(CommandError) as caught:
                    self.write(sg.VERIFICATION)
                self.assertFalse(sentinel in str(caught.exception), "the error repeats the secret")
                self.assertFalse(self.file.exists())
        with mock.patch.dict("os.environ", {"SYNTHETIC_TOKEN": "staging"}), self.assertRaises(CommandError):
            self.write(sg.VERIFICATION)                  # short: only as a whole value

    def test_sgc07_database_errors_name_no_host_or_user(self):
        from django.db import OperationalError

        from apps.core.management.commands import schema_gate_evidence as command
        message = 'connection to server at "mark-host.invalid", user "mark-user" failed'
        with mock.patch.object(command, "_applied", side_effect=OperationalError(message)), \
                self.assertRaises(CommandError) as caught:
            self.write(sg.VERIFICATION)
        self.assertEqual(str(caught.exception), "database error: OperationalError")
        self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(caught.exception.__suppress_context__)

    def test_differences_are_found(self):
        from django.apps import apps
        model = next(m for m in apps.get_app_config("core").get_models() if m._meta.constraints)
        table, name = model._meta.db_table, model._meta.constraints[0].name
        # Undone at the end: the other tests of this process share the database.
        for change, undo, part, expected in (
            ("ALTER TABLE core_entitlement RENAME COLUMN granted_at TO granted_x",
             "ALTER TABLE core_entitlement RENAME COLUMN granted_x TO granted_at", "columns", "core_entitlement.granted_at"),
            ("ALTER TABLE core_entitlement RENAME TO core_x", "ALTER TABLE core_x RENAME TO core_entitlement",
             "tables", "core_entitlement"),
            (f'ALTER INDEX "{name}" RENAME TO moved_x' if self.is_index(name) else
             f'ALTER TABLE "{table}" RENAME CONSTRAINT "{name}" TO moved_x',
             f'ALTER INDEX moved_x RENAME TO "{name}"' if self.is_index(name) else
             f'ALTER TABLE "{table}" RENAME CONSTRAINT moved_x TO "{name}"', "constraints", f"{table}.{name}"),
        ):
            with self.subTest(part):
                self.sql(change)
                try:
                    missing = self.write(sg.VERIFICATION)["databases"]["default"]["missing"]
                finally:
                    self.sql(undo)
                self.assertIn(expected, missing[part])

    def is_index(self, name):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM pg_class WHERE relname = %s AND relkind = 'i'", [name])
            return cursor.fetchone() is not None

    def test_no_receipt_for_an_incomplete_migration(self):
        for alias, app in (("default", "core"), ("ai_ledger", "ai_ledger")):
            with connections[alias].cursor() as cursor:
                cursor.execute("DELETE FROM django_migrations WHERE app = %s AND name LIKE '0002%%' RETURNING app, name, applied", [app])
                row = cursor.fetchone()
            try:
                with self.subTest(alias), self.assertRaisesRegex(CommandError, "not applied, no receipt"):
                    self.write(sg.RECEIPT, started_at=at(0), authorization_id="MIGRATE-01")
                self.assertFalse(self.file.exists())
            finally:
                with connections[alias].cursor() as cursor:
                    cursor.execute("INSERT INTO django_migrations (app, name, applied) VALUES (%s, %s, %s)", row)

    def test_arguments_of_the_two_kinds_do_not_mix(self):
        for kind, extra in ((sg.RECEIPT, {}), (sg.RECEIPT, {"started_at": at(0)}),
                            (sg.VERIFICATION, {"started_at": at(0), "authorization_id": "X-1"})):
            with self.assertRaises(CommandError):
                self.write(kind, **extra)
