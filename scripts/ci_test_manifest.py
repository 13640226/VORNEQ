"""Reconcile ordinary unittest evidence without changing test selection or outcomes."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

TERMINAL = {"success", "skip", "failure", "error", "expected_failure", "unexpected_success"}
EVENT_KINDS = TERMINAL | {"built", "selected", "start", "subtest", "summary"}
FIXTURE = re.compile(r"^(?:setUpClass|setUpModule) \((.+)\)$")


def reconcile(events):
    built = [e["id"] for e in events if e["kind"] == "built"]
    selected = [e["id"] for e in events if e["kind"] == "selected"]
    started = Counter(e["id"] for e in events if e["kind"] == "start")
    outcomes = {}
    fixtures = []
    summaries = [e for e in events if e["kind"] == "summary"]
    for e in events:
        if e["kind"] in TERMINAL:
            if e.get("scope") == "fixture":
                fixtures.append({"kind": e["kind"], "id": e["id"]})
            else:
                outcomes.setdefault(e["id"], []).append(e["kind"])
        elif e["kind"] == "subtest" and e.get("outcome") != "success":
            outcomes.setdefault(e["id"], []).append("subtest_failure_or_error")
    problems = []
    for kind in ("built", "selected"):
        ordinals = [e.get("ordinal") for e in events if e["kind"] == kind]
        if ordinals != list(range(len(ordinals))):
            problems.append(f"invalid {kind} ordinal sequence")
    if not built or Counter(built) != Counter(selected):
        problems.append("built/selected identity inventory mismatch")
    if len(set(selected)) != len(selected):
        problems.append("duplicate selected identities")
    if set(started) - set(selected) or any(n != 1 for n in started.values()):
        problems.append("extra or repeated starts")
    if set(outcomes) - set(started):
        problems.append("outcomes without matching starts")
    dispositions = []
    for identity in selected:
        observed = outcomes.get(identity, [])
        if started[identity]:
            if observed:
                dispositions.append({"id": identity, "status": "executed", "outcomes": observed})
            else:
                dispositions.append({"id": identity, "status": "unresolved"})
        else:
            matched = []
            for fixture in fixtures:
                match = FIXTURE.fullmatch(fixture["id"])
                if match and fixture["kind"] == "skip" and identity.startswith(match.group(1) + "."):
                    matched.append(fixture["id"])
            if len(matched) == 1:
                dispositions.append({"id": identity, "status": "fixture_skip", "fixture": matched[0]})
            else:
                dispositions.append({"id": identity, "status": "unresolved"})
    counts = dict(Counter(d["status"] for d in dispositions))
    if counts.get("unresolved"):
        problems.append("unresolved selected identities")
    if len(summaries) != 1:
        problems.append("missing or repeated runner summary")
    elif (summaries[0].get("selected") != len(selected) or
          summaries[0].get("tests_run") != sum(started.values())):
        problems.append("runner summary count mismatch")
    return {"built": len(built), "selected": len(selected), "started": sum(started.values()),
            "unique_selected": len(set(selected)), "dispositions": dispositions,
            "disposition_counts": counts, "fixture_events": fixtures,
            "runner_summary": summaries[0] if len(summaries) == 1 else None,
            "problems": problems, "complete": not problems}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def main(input_path, directory):
    # The test container writes solely to an input mount. The final artifact
    # directory is host-owned; never follow links or read unbounded input.
    directory.mkdir(parents=True, exist_ok=False)
    records = directory / "events.jsonl"
    groups = {"main": [], "auxiliary": []}
    parse_errors = []
    try:
        fd = os.open(input_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("event input must be a regular file")
            raw = stream.read(32 * 1024 * 1024 + 1)
        if len(raw) > 32 * 1024 * 1024:
            raise ValueError("event input exceeds limit")
        decoded = raw.decode("utf-8")
        records.write_bytes(raw)
        for number, line in enumerate(decoded.splitlines(), 1):
            try:
                record = json.loads(line)
                if record.get("suite") not in groups or record.get("kind") not in EVENT_KINDS:
                    raise ValueError("invalid event")
                if record["kind"] != "summary" and not isinstance(record.get("id"), str):
                    raise ValueError("missing test identity")
                groups[record["suite"]].append(record)
            except (ValueError, KeyError, TypeError, AttributeError):
                parse_errors.append(f"invalid event line {number}")
    except (OSError, ValueError):
        parse_errors.append("event input missing, malformed, or outside limits")
    suites = {name: reconcile(events) for name, events in groups.items()}
    manifest = {
        "schema": 1,
        "scope": "Django built suite after discovery/selection; separate actual unittest outcomes; skip reasons retained in job logs",
        "identity": {
            "candidate_sha": os.environ.get("CANDIDATE_SHA"),
            "checkout_sha": git("rev-parse", "HEAD"),
            "checkout_tree_sha": git("rev-parse", "HEAD^{tree}"),
            "run_id": os.environ.get("GITHUB_RUN_ID"),
            "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
            "job_key": os.environ.get("GITHUB_JOB"),
            "python_matrix": os.environ.get("MATRIX_PYTHON"),
        },
        "parse_errors": parse_errors,
        "suites": suites,
        "complete": not parse_errors and all(s["complete"] for s in suites.values()),
    }
    manifest_path = directory / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    files = [manifest_path] + ([records] if records.is_file() else [])
    sums = "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in files)
    (directory / "SHA256SUMS").write_text(sums, encoding="ascii")
    print(json.dumps({"complete": manifest["complete"], "suites": {
        name: {key: suite[key] for key in ("built", "selected", "started", "disposition_counts", "problems")}
        for name, suite in suites.items()}}, sort_keys=True))
    return 0 if manifest["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
