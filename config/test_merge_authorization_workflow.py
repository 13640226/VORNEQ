"""Runs the inline programs of merge-authorization.yml, not only their text.

MAE-WF-01: the resolver step read ``github.event_path`` from its env block. The
runner evaluates that block before it writes the event file, so the first step
of every job received an empty path. Text assertions on the workflow could not
see this. These tests execute the real step programs, and then the evaluator,
against an in-memory GitHub API.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import textwrap
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = (ROOT / ".github/workflows/merge-authorization.yml").read_text(encoding="utf-8")
_SPEC = importlib.util.spec_from_file_location(
    "vorneq_merge_authorization_workflow", ROOT / "scripts/merge_authorization.py")
ma = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ma
_SPEC.loader.exec_module(ma)

REPO = "13640226/VORNEQ"
REPO_ID = 1353191076
PR = 950
HEAD, BASE, OTHER = "a" * 40, "c" * 40, "b" * 40
REF = f"{REPO}/.github/workflows/merge-authorization.yml@refs/heads/main"
T0, T1 = "2026-12-30T01:00:00Z", "2026-12-30T01:05:00Z"

PR_JOB, GROUP_JOB = WORKFLOW.split("  evaluate:\n", 1)[1].split("  evaluate_merge_group:\n", 1)


def step(job, name):
    """Return one step's text; fail if the name is missing or ambiguous."""
    found = [part for part in re.split(r"(?m)^      - ", job)[1:]
             if part.startswith(f"name: {name}\n")]
    if len(found) != 1:
        raise AssertionError(f"expected exactly one step {name!r}, found {len(found)}")
    return found[0]


def program(job, name):
    source = re.search(r"python3 - <<'PY'\n(.*?)\n          PY\b", step(job, name), re.S).group(1)
    return compile(textwrap.dedent(source), name, "exec")


RESOLVE_PR = program(PR_JOB, "Resolve immutable evaluator SHA")
RESOLVE_GROUP = program(GROUP_JOB, "Resolve immutable merge-group base SHA")
INVALIDATE = program(PR_JOB, "Invalidate stale success after incomplete evaluation")


def pull(**changes):
    value = {"number": PR, "state": "open", "draft": False,
             "head": {"sha": HEAD, "repo": {"id": REPO_ID}},
             "base": {"sha": BASE, "ref": "main", "repo": {"id": REPO_ID}}}
    value.update(changes)
    return value


def authorization(sha=HEAD, base=BASE, **changes):
    value = {"id": 1, "body": f"OWNER-AUTH-MERGE OWNER-TEST-01 PR #{PR} @ {sha} BASE @ {base}",
             "user": {"login": "13640226", "type": "User", "id": 199411505},
             "author_association": "OWNER", "created_at": T0, "updated_at": T0}
    value.update(changes)
    return value


def revocation():
    return authorization(id=2, body=f"OWNER-AUTH-REVOKE PR #{PR}", created_at=T1, updated_at=T1)


class Response(io.BytesIO):
    headers: dict = {}


class FakeGitHub:
    """Only the endpoints the workflow uses; anything else is an error."""

    def __init__(self, event_name="pull_request_target", comments=(), live=None):
        self.event_name, self.comments = event_name, list(comments)
        self.pull = live or pull()
        self.statuses, self.fail = [], ()

    def seed(self, state):
        self.statuses.append({"id": len(self.statuses) + 1, "context": "merge-authorization",
                              "state": state, "description": "seed", "target_url": None})

    @property
    def state(self):
        return self.statuses[-1]["state"] if self.statuses else None

    def __call__(self, request, timeout=None):
        method = request.get_method()
        prefix = f"https://api.github.com/repos/{REPO}"
        if not request.full_url.startswith(prefix + "/"):
            raise AssertionError(f"unexpected URL {request.full_url}")
        path = request.full_url[len(prefix):].split("?")[0]
        if any(m == method and re.fullmatch(p, path) for m, p in self.fail):
            raise urllib.error.URLError("simulated outage")
        return Response(json.dumps(self.answer(method, path, request.data)).encode())

    def answer(self, method, path, data):
        if method == "POST" and path == f"/statuses/{HEAD}":
            self.statuses.append({"target_url": None, **json.loads(data), "id": len(self.statuses) + 1})
            return self.statuses[-1]
        if method != "GET":
            raise AssertionError(f"unexpected write {method} {path}")
        if path == f"/pulls/{PR}":
            return self.pull
        if path == "/pulls":
            return [self.pull]
        if path == f"/issues/{PR}/comments":
            return self.comments
        if path == f"/commits/{HEAD}/statuses":
            return list(reversed(self.statuses))
        if path == f"/commits/{HEAD}/status":
            return {"sha": HEAD, "statuses": self.statuses[-1:]}
        if path == "/actions/runs/77/attempts/1":
            return {"id": 77, "run_attempt": 1, "event": self.event_name, "repository": {"id": REPO_ID},
                    "workflow_id": 407941205, "path": ".github/workflows/merge-authorization.yml",
                    "head_sha": BASE if self.event_name == "issue_comment" else HEAD,
                    "pull_requests": [pull()]}
        raise AssertionError(f"unexpected read {path}")


class WorkflowCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.output = self.folder / "output"

    def event(self, name="pull_request_target", **changes):
        value = {"repository": {"id": REPO_ID, "full_name": REPO}}
        if name == "pull_request_target":
            value.update(action="synchronize", pull_request=pull())
        elif name == "issue_comment":
            value.update(action="created", issue={"number": PR, "state": "open", "pull_request": {}})
        else:
            value.update(action="checks_requested", merge_group={
                "base_sha": BASE, "head_sha": HEAD, "base_ref": "refs/heads/main",
                "head_ref": f"refs/heads/gh-readonly-queue/main/pr-{PR}-{BASE}"})
        value.update(changes)
        return value

    def environment(self, name="pull_request_target", event=None, raw=None, **changes):
        path = self.folder / "event.json"
        path.write_text(raw if raw is not None else json.dumps(event or self.event(name)), encoding="utf-8")
        value = {"GITHUB_EVENT_PATH": str(path), "GITHUB_EVENT_NAME": name, "EVENT_NAME": name,
                 "GITHUB_REPOSITORY": REPO, "GITHUB_REPOSITORY_ID": str(REPO_ID),
                 "GITHUB_WORKFLOW_REF": REF, "GITHUB_WORKFLOW_SHA": BASE,
                 "GITHUB_SHA": HEAD if name == "merge_group" else BASE,
                 "GITHUB_RUN_ID": "77", "GITHUB_RUN_ATTEMPT": "1",
                 "GITHUB_OUTPUT": str(self.output), "GH_TOKEN": "t", "GITHUB_TOKEN": "t"}
        value.update(changes)
        return {key: item for key, item in value.items() if item is not None}

    def run_program(self, code, environment, api=None):
        """Return None on success, otherwise the failure text."""
        self.output.write_text("", encoding="utf-8")
        api = api or FakeGitHub(environment.get("GITHUB_EVENT_NAME"))
        with mock.patch.dict(os.environ, environment, clear=True), \
                mock.patch("urllib.request.urlopen", api), \
                contextlib.redirect_stdout(io.StringIO()):
            try:
                exec(code, {"__name__": "__main__"})  # noqa: S102 - trusted repository file
            except SystemExit as stop:
                return str(stop.code)
            except Exception as error:  # noqa: BLE001 - an uncaught error also fails the step
                return f"uncaught {type(error).__name__}"
        return None

    def outputs(self):
        return dict(line.split("=", 1) for line in self.output.read_text(encoding="utf-8").splitlines())

    def assertDenied(self, code, environment, reason, api=None):
        self.assertEqual(self.run_program(code, environment, api), reason)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "")

    def evaluate(self, api, name="pull_request_target", event=None, **changes):
        """Resolver, then evaluator, then the invalidation step on failure."""
        environment = self.environment(name, event, **changes)
        failed = self.run_program(RESOLVE_PR, environment, api) is not None
        if not failed:
            out = self.outputs()
            environment.update({
                "PR_NUMBER": out["pr"], "MERGE_AUTH_TARGET_PR": out["pr"],
                "MERGE_AUTH_TARGET_HEAD_SHA": out["head"], "MERGE_AUTH_TARGET_BASE_SHA": out["base"],
                "MERGE_AUTH_EVALUATOR_SHA": out["sha"], "MERGE_AUTH_REPOSITORY_ID": str(REPO_ID),
                "MERGE_AUTH_RUN_ID": "77", "MERGE_AUTH_RUN_ATTEMPT": "1", "MERGE_AUTH_EVENT_NAME": name,
                "MERGE_AUTH_WORKFLOW_SHA": BASE, "MERGE_AUTH_WORKFLOW_REF": REF})
            with mock.patch.dict(os.environ, environment, clear=True), \
                    mock.patch("urllib.request.urlopen", api), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                failed = ma.main() != 0
        if failed:
            self.invalidation = self.invalidate(api, name)
        return "DENY" if failed else "ALLOW"

    def invalidate(self, api, name="pull_request_target", **changes):
        target = ({"EVENT_HEAD_SHA": "", "EVENT_ISSUE_NUMBER": str(PR)} if name == "issue_comment"
                  else {"EVENT_HEAD_SHA": HEAD, "EVENT_ISSUE_NUMBER": ""})
        return self.run_program(INVALIDATE, self.environment(name, **{**target, **changes}), api)


class EventFileTests(WorkflowCase):
    def test_wf01_pull_request_target_resolves(self):
        self.assertIsNone(self.run_program(RESOLVE_PR, self.environment()))
        self.assertEqual(self.outputs(), {"sha": BASE, "pr": str(PR), "head": HEAD, "base": BASE})

    def test_wf01_no_step_reads_the_event_path_expression(self):
        # Empty in the first step of a job on every hosted runner; see module text.
        code = "\n".join(line.split(" #")[0] for line in WORKFLOW.splitlines()
                         if not line.lstrip().startswith("#"))
        self.assertNotRegex(code, r"github\s*(\.\s*event_path|\[\s*['\"]event_path)")

    def test_wf02_wf03_missing_or_empty_path_denies(self):
        for code, name in ((RESOLVE_PR, "pull_request_target"), (RESOLVE_GROUP, "merge_group")):
            for value in (None, ""):
                with self.subTest(name=name, value=value):
                    self.assertDenied(code, self.environment(name, GITHUB_EVENT_PATH=value),
                                      "trusted event path missing")

    def test_wf03_a_foreign_event_path_variable_is_not_a_fallback(self):
        for code, name in ((RESOLVE_PR, "pull_request_target"), (RESOLVE_GROUP, "merge_group")):
            with self.subTest(name=name):
                environment = self.environment(name)
                environment["EVENT_PATH"] = environment.pop("GITHUB_EVENT_PATH")
                self.assertDenied(code, environment, "trusted event path missing")

    def test_wf04_nonexistent_file_or_directory_denies(self):
        for code, name in ((RESOLVE_PR, "pull_request_target"), (RESOLVE_GROUP, "merge_group")):
            for value in (str(self.folder / "absent.json"), str(self.folder)):
                with self.subTest(name=name, value=value):
                    self.assertDenied(code, self.environment(name, GITHUB_EVENT_PATH=value),
                                      "trusted event file unavailable")

    def test_wf05_invalid_json_or_non_object_denies(self):
        for code, name in ((RESOLVE_PR, "pull_request_target"), (RESOLVE_GROUP, "merge_group")):
            for raw, reason in (("", "trusted event file unreadable or not valid JSON"),
                                ("{", "trusted event file unreadable or not valid JSON"),
                                ("[]", "trusted event payload is not an object"),
                                ("null", "trusted event payload is not an object")):
                with self.subTest(name=name, raw=raw):
                    self.assertDenied(code, self.environment(name, raw=raw), reason)

    def test_wf05_invalid_encoding_denies(self):
        environment = self.environment()
        Path(environment["GITHUB_EVENT_PATH"]).write_bytes(b"\xff\xfe{}")
        self.assertDenied(RESOLVE_PR, environment, "trusted event file unreadable or not valid JSON")


class IdentityTests(WorkflowCase):
    def test_wf06_unexpected_event_type_denies(self):
        for name in ("push", "pull_request", "merge_group", ""):
            with self.subTest(name=name):
                self.assertDenied(RESOLVE_PR, self.environment(EVENT_NAME=name),
                                  "unsupported event for PR evaluator")

    def test_wf07_repository_identity_denies(self):
        for code, name, reason in (
                (RESOLVE_PR, "pull_request_target", "repository identity mismatch"),
                (RESOLVE_GROUP, "merge_group", "merge-group repository/event mismatch")):
            for changes in ({"GITHUB_REPOSITORY": "x/VORNEQ"}, {"GITHUB_REPOSITORY_ID": "1"}):
                self.assertDenied(code, self.environment(name, **changes), reason)
            # A renamed repository that is consistent in itself is still foreign.
            self.assertDenied(code, self.environment(
                name, self.event(name, repository={"id": REPO_ID, "full_name": "x/VORNEQ"}),
                GITHUB_REPOSITORY="x/VORNEQ",
                GITHUB_WORKFLOW_REF=REF.replace(REPO, "x/VORNEQ")), reason)
            for repository in (None, {}, {"id": 1, "full_name": REPO}, {"id": REPO_ID, "full_name": "x/y"}):
                with self.subTest(name=name, repository=repository):
                    self.assertDenied(code, self.environment(
                        name, self.event(name, repository=repository)), reason)

    def test_wf08_wf09_pr_identity_and_head_deny(self):
        repo = {"id": REPO_ID}
        for changes in ({"number": 0}, {"number": True}, {"number": "950"}, {"number": None},
                        {"head": {"sha": "A" * 40, "repo": repo}}, {"head": {"sha": "a" * 39, "repo": repo}},
                        {"head": {"sha": None, "repo": repo}}, {"head": {"sha": HEAD, "repo": {"id": 1}}},
                        {"head": {"sha": HEAD, "repo": None}}, {"head": None},
                        {"base": {"sha": BASE, "ref": "main", "repo": {"id": 1}}}):
            with self.subTest(changes=changes):
                self.assertDenied(RESOLVE_PR, self.environment(
                    event=self.event(pull_request=pull(**changes))), "invalid target PR identity")

    def test_wf10_base_denies(self):
        for sha, ref in ((None, "main"), ("c" * 39, "main"), ("C" * 40, "main"), (BASE, "release"), (BASE, None)):
            with self.subTest(sha=sha, ref=ref):
                self.assertDenied(RESOLVE_PR, self.environment(event=self.event(
                    pull_request=pull(base={"sha": sha, "ref": ref, "repo": {"id": REPO_ID}}))),
                    "trusted base ref/SHA is invalid")

    def test_wf11_wf12_workflow_provenance_denies(self):
        for code, name, reason in (
                (RESOLVE_PR, "pull_request_target", "workflow provenance does not match trusted base"),
                (RESOLVE_GROUP, "merge_group", "merge-group workflow provenance not trusted")):
            for changes in ({"GITHUB_WORKFLOW_SHA": OTHER}, {"GITHUB_WORKFLOW_SHA": None},
                            {"GITHUB_WORKFLOW_REF": REF.replace("main", "x")}, {"GITHUB_WORKFLOW_REF": None}):
                with self.subTest(name=name, changes=changes):
                    self.assertDenied(code, self.environment(name, **changes), reason)

    def test_wf19_issue_comment_resolves_live_pr(self):
        self.assertIsNone(self.run_program(RESOLVE_PR, self.environment("issue_comment")))
        self.assertEqual(self.outputs(), {"sha": BASE, "pr": str(PR), "head": HEAD, "base": BASE})

    def test_wf19_issue_comment_wrong_target_denies(self):
        name = "issue_comment"
        self.assertDenied(RESOLVE_PR, self.environment(name, self.event(name, issue={"number": PR})),
                          "issue_comment is not attached to a pull request")
        self.assertDenied(RESOLVE_PR, self.environment(
            name, self.event(name, issue={"number": -1, "pull_request": {}})), "invalid pull request number")
        self.assertDenied(RESOLVE_PR, self.environment(name), "pull request is not open",
                          FakeGitHub(name, live=pull(state="closed")))
        self.assertDenied(RESOLVE_PR, self.environment(name), "resolved PR number mismatch",
                          FakeGitHub(name, live=pull(number=PR + 1)))

    def test_wf20_merge_group_is_isolated(self):
        self.assertIsNone(self.run_program(RESOLVE_GROUP, self.environment("merge_group")))
        self.assertEqual(self.outputs(), {"sha": BASE, "pr": str(PR), "head": HEAD, "base": BASE})
        self.assertDenied(RESOLVE_PR, self.environment("merge_group"), "unsupported event for PR evaluator")
        self.assertIn("if: github.event_name == 'merge_group'", GROUP_JOB)

    def test_wf20_merge_group_wrong_target_denies(self):
        good = self.event("merge_group")["merge_group"]
        for changes, reason in (({"head_ref": "refs/heads/x"}, "invalid merge-group target"),
                                ({"head_sha": "x"}, "invalid merge-group target"),
                                ({"base_ref": "refs/heads/x"}, "merge group does not target main"),
                                ({"base_sha": "x"}, "invalid merge-group base SHA")):
            with self.subTest(changes=changes):
                self.assertDenied(RESOLVE_GROUP, self.environment("merge_group", self.event(
                    "merge_group", merge_group={**good, **changes})), reason)


class EndToEndTests(WorkflowCase):
    def test_valid_authorization_allows_for_both_events(self):
        for name in ("pull_request_target", "issue_comment"):
            with self.subTest(name=name):
                api = FakeGitHub(name, [authorization()])
                self.assertEqual(self.evaluate(api, name), "ALLOW")
                self.assertEqual([s["state"] for s in api.statuses], ["pending", "success"])

    def test_wf13_to_wf17_deny_and_replace_an_older_success(self):
        cases = {
            "WF-13 draft": ([authorization()], pull(draft=True)),
            "WF-14 missing": ([], None),
            "WF-15 revoked": ([authorization(), revocation()], None),
            "WF-16 old base": ([authorization(base=OTHER)], None),
            "WF-16 old head": ([authorization(sha=OTHER)], None),
            "WF-17 edited": ([authorization(updated_at=T1)], None),
        }
        for label, (comments, live) in cases.items():
            for name in ("pull_request_target", "issue_comment"):
                with self.subTest(label=label, name=name):
                    api = FakeGitHub(name, comments, live)
                    api.seed("success")
                    self.assertEqual(self.evaluate(api, name), "DENY")
                    self.assertEqual(api.state, "failure")
                    # The evaluator's own reason must stay visible.
                    self.assertNotIn("incomplete", api.statuses[-1]["description"])

    def test_wf18_replayed_event_is_judged_on_live_state(self):
        api = FakeGitHub(comments=[authorization()])
        self.assertEqual(self.evaluate(api), "ALLOW")
        api.comments.append(revocation())
        self.assertEqual(self.evaluate(api), "DENY")
        self.assertEqual(api.state, "failure")

    def test_wf18_replayed_event_after_new_push_never_succeeds(self):
        api = FakeGitHub(comments=[authorization()],
                         live=pull(head={"sha": OTHER, "repo": {"id": REPO_ID}}))
        self.assertEqual(self.evaluate(api), "DENY")
        self.assertNotIn("success", [s["state"] for s in api.statuses])

    def test_wf21_each_api_failure_denies_and_clears_success(self):
        for broken in (r"/pulls/\d+", "/pulls", r"/issues/\d+/comments", r"/commits/\w+/statuses",
                       r"/actions/runs/.*"):
            with self.subTest(broken=broken):
                api = FakeGitHub(comments=[authorization()])
                api.seed("success")
                api.fail = [("GET", broken)]
                self.assertEqual(self.evaluate(api), "DENY")
                self.assertEqual(api.state, "failure")


class StaleSuccessTests(WorkflowCase):
    """MAE-WF-02: a failed run must not leave an older success in force."""

    def test_early_resolver_failure_clears_success(self):
        for changes in ({"GITHUB_EVENT_PATH": None}, {"GITHUB_WORKFLOW_SHA": OTHER}):
            for name in ("pull_request_target", "issue_comment"):
                with self.subTest(name=name, changes=changes):
                    api = FakeGitHub(name, [authorization(), revocation()])
                    api.seed("success")
                    self.assertEqual(self.evaluate(api, name, **changes), "DENY")
                    self.assertIsNone(self.invalidation)
                    self.assertEqual((api.state, api.statuses[-1]["description"]),
                                     ("failure", "evaluation incomplete (fail-closed)"))

    def test_status_read_failure_still_attempts_the_write(self):
        api = FakeGitHub()
        api.seed("success")
        api.fail = [("GET", r"/commits/\w+/status")]
        self.assertEqual(self.invalidate(api), "M03_FAILURE_STATUS_UNCONFIRMED: URLError")
        self.assertEqual(api.state, "failure")

    def test_wf22_refused_write_is_reported_and_leaves_residual_success(self):
        # Residual risk, stated as a test: the old status survives a refused write.
        api = FakeGitHub(comments=[authorization(), revocation()])
        api.seed("success")
        api.fail = [("POST", r"/statuses/\w+")]
        self.assertEqual(self.evaluate(api), "DENY")
        self.assertEqual(self.invalidation, "M03_FAILURE_STATUS_UNCONFIRMED: URLError")
        self.assertEqual(api.state, "success")

    def test_write_that_does_not_take_effect_is_reported(self):
        api = FakeGitHub()
        api.seed("success")
        answer = api.answer
        api.answer = lambda method, *rest: {} if method == "POST" else answer(method, *rest)
        self.assertEqual(self.invalidate(api), "M03_FAILURE_STATUS_UNCONFIRMED: ValueError")

    def test_fallback_delayed_readback_and_negative_cases(self):
        for mode in ("converges", "stale", "newer", "wrong_sha", "duplicate", "wrong_payload"):
            with self.subTest(mode=mode):
                api = FakeGitHub()
                api.seed("success")
                answer = api.answer
                reads = []
                def altered(method, path, data):
                    result = answer(method, path, data)
                    if method == "GET" and path.endswith("/status") and len(api.statuses) > 1:
                        reads.append(1)
                        if mode == "stale" or (mode == "converges" and len(reads) == 1):
                            return {"sha": HEAD, "statuses": api.statuses[:1]}
                        if mode == "newer":
                            return {"sha": HEAD, "statuses": [dict(api.statuses[-1], id=99)]}
                        if mode == "wrong_sha":
                            return dict(result, sha=OTHER)
                        if mode == "duplicate":
                            return dict(result, statuses=result["statuses"] * 2)
                        if mode == "wrong_payload":
                            return dict(result, statuses=[dict(api.statuses[-1], description="wrong")])
                    return result
                api.answer = altered
                with mock.patch("time.sleep") as delay:
                    self.assertEqual(self.invalidate(api), None if mode == "converges" else
                                     "M03_FAILURE_STATUS_UNCONFIRMED: ValueError")
                self.assertEqual(len(api.statuses), 2)
                self.assertEqual(len(reads), 2 if mode == "converges" else 4 if mode == "stale" else 1)
                self.assertEqual(delay.call_count, len(reads) - 1)

    def test_unusable_target_writes_nothing(self):
        for changes, reason in (
                ({"EVENT_HEAD_SHA": "x"}, "M03_FAILURE_STATUS_UNCONFIRMED: ValueError"),
                ({"EVENT_HEAD_SHA": ""}, "M03_FAILURE_STATUS_UNCONFIRMED: ValueError"),
                ({"EVENT_HEAD_SHA": "", "EVENT_ISSUE_NUMBER": "1/../2"},
                 "M03_FAILURE_STATUS_UNCONFIRMED: ValueError"),
                ({"GITHUB_REPOSITORY": "x/y"}, "repository identity mismatch"),
                ({"GITHUB_REPOSITORY_ID": "1"}, "repository identity mismatch")):
            with self.subTest(changes=changes):
                api = FakeGitHub()
                self.assertEqual(self.invalidate(api, **changes), reason)
                self.assertEqual(api.statuses, [])

    def test_step_is_last_runs_on_failure_and_can_only_write_failure(self):
        text = step(PR_JOB, "Invalidate stale success after incomplete evaluation")
        self.assertIn("if: ${{ failure() || cancelled() }}", text)
        self.assertEqual(re.findall(r'"state": "(\w+)"', text), ["failure"])
        names = re.findall(r"(?m)^      - name: (.*)$", PR_JOB)
        self.assertEqual(names[-1], "Invalidate stale success after incomplete evaluation")
        # The target comes from the event context, so an early failure cannot remove it.
        self.assertNotIn("steps.", text)
        self.assertNotIn("GITHUB_EVENT_PATH", text)


if __name__ == "__main__":
    unittest.main()
