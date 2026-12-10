"""Classify preparation and test evidence without treating missing logs as test failures."""
import csv, json, re, sys
from pathlib import Path
KNOWN = {"test_invalid_unicode_rejected", "test_non_text_inputs_rejected"}
PAIRS = {(db, tree) for db in ("sqlite", "pg18") for tree in ("fix05b", "fix05c")}
def evaluate(out):
    failures, diagnostics, phases = [], [], []
    def fail(reason, **detail):
        failures.append({"reason": reason, **detail})
    try:
        with (out / "test-status.csv").open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if len(rows) != 4 or {(r["backend"], r["tree"]) for r in rows} != PAIRS:
            raise ValueError("unexpected test phase inventory")
        for r in rows:
            int(r["exit"])
    except (OSError, ValueError, KeyError) as exc:
        return {"qualification": "HOLD", "benchmark": "NOT_RUN",
                "failures": [{"reason": "INVALID_PHASE_INVENTORY", "detail": str(exc)}], "phases": []}
    for r in rows:
        db, tree, rc = r["backend"], r["tree"], int(r["exit"])
        tag = f"{db}-{tree}"
        phase = {"backend": db, "tree": tree, "exit": rc, "tests": {}}
        phases.append(phase)
        path = out / f"{tag}-runner.log"
        try:
            runner = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            fail("MISSING_OR_UNREADABLE_RUNNER_LOG", phase=tag)
            continue
        if not re.search(r"^PREPARATION_COMPLETE$", runner, re.M):
            end = re.findall(r"^E_RUN_EXIT stage=(\w+) code=(\d+)$", runner, re.M)
            phase["preparation"] = "HOLD"
            phase["last_stage"] = end[-1][0] if end else "UNKNOWN"
            fail("PREPARATION_FAILED_OR_UNVERIFIED", phase=tag, last_stage=phase["last_stage"], exit=rc)
            continue
        phase["preparation"] = "PASS"
        if not re.search(rf"^E_RUN_COMPLETE rc={rc}$", runner, re.M) or not re.search(rf"^E_RUN_EXIT stage=complete code={rc}$", runner, re.M):
            fail("PHASE_NOT_COMPLETED", phase=tag)
            continue
        parent_errors = []
        for label in ("integration", "studio", "core"):
            path = out / f"{tag}-{label}.log"
            try:
                log = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                fail("MISSING_OR_UNREADABLE_TEST_LOG", phase=tag, test=label)
                continue
            counts = re.findall(r"^Ran (\d+) tests? in ", log, re.M)
            exits = re.findall(rf"^TEST_EXIT {label} (\d+)$", runner, re.M)
            starts = re.findall(rf"^TEST_START {label}$", runner, re.M)
            if len(counts) != 1 or len(exits) != 1 or len(starts) != 1:
                fail("INCOMPLETE_TEST_RESULT", phase=tag, test=label)
                continue
            n, ex = int(counts[0]), int(exits[0])
            wanted = 16 if label == "integration" else (94 if tree == "fix05b" else 100) if label == "core" else None
            phase["tests"][label] = {"ran": n, "exit": ex}
            if n <= 0 or (wanted is not None and n != wanted):
                fail("UNEXPECTED_TEST_COUNT", phase=tag, test=label, ran=n, expected=wanted)
                continue
            ok = re.search(r"^OK(?: \(skipped=(\d+)\))?$", log, re.M)
            err = re.findall(r"^ERROR: (test_\w+)", log, re.M)
            failed = re.search(r"^FAIL: ", log, re.M)
            if ex == 0 and ok and not err and not failed and (label == "studio" or not ok.group(1)):
                phase["tests"][label]["skipped"] = int(ok.group(1) or 0)
                phase["tests"][label]["status"] = "PASS"
                continue
            expected = re.search(r"^FAILED \(errors=(\d+)\)$", log, re.M)
            if tree == "fix05b" and label == "integration" and ex != 0 and err and set(err) <= KNOWN and not failed and expected and int(expected.group(1)) == len(err) and all(re.search(r"^"+name+r" .* \.\.\. ok$", log, re.M) for name in ("test_valid_read_exact_bytes_and_digest", "test_unicode_roundtrip", "test_read_is_side_effect_free")):
                parent_errors.extend(err)
                phase["tests"][label]["status"] = "PARENT_NEGATIVE_CONTRACT_HOLD"
                continue
            fail("TEST_FAILURE_OR_UNVERIFIED_RESULT", phase=tag, test=label, exit=ex)
        if parent_errors:
            if rc == 0:
                fail("INCONSISTENT_PHASE_EXIT", phase=tag)
            else:
                diagnostics.append({"phase": tag, "parent_errors": sorted(set(parent_errors))})
        elif rc != 0:
            fail("NONZERO_PHASE_EXIT", phase=tag, exit=rc)
    if failures:
        qualification, benchmark = "HOLD", "NOT_RUN"
    elif diagnostics:
        qualification, benchmark = "HOLD", "DIAGNOSTIC_ONLY"
    else:
        qualification, benchmark = "PASS_TEST_GATE_ONLY", "ELIGIBLE"
    return {"qualification": qualification, "benchmark": benchmark,
            "failures": failures, "known_parent_errors": diagnostics, "phases": phases}
if __name__ == "__main__":
    result = evaluate(Path(sys.argv[1]))
    print(json.dumps(result, indent=2))
    sys.exit(1 if result["benchmark"] == "NOT_RUN" else 0)
