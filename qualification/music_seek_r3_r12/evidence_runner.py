"""LAB-only structured unittest identities; no test selection or result overrides."""
import json
import os
import unittest

from django.test.runner import DiscoverRunner


def emit(kind, **fields):
    record = {"kind": kind, **fields}
    print("\nSEEK_FIX06_R1_EVIDENCE " + json.dumps(
        record, ensure_ascii=True, sort_keys=True), flush=True)
    path = os.environ.get("VORNEQ_CI_MANIFEST_FILE")
    if path:
        # Keep the artifact limited to test identities and dispositions.
        # Full skip diagnostics remain in the job log.
        record.pop("reason", None)
        record["suite"] = os.environ["VORNEQ_CI_MANIFEST_SUITE"]
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=True, sort_keys=True) + "\n")


def leaves(suite):
    if isinstance(suite, unittest.TestSuite):
        for child in suite:
            yield from leaves(child)
    else:
        yield suite


class EvidenceRunner(DiscoverRunner):
    def build_suite(self, *args, **kwargs):
        suite = super().build_suite(*args, **kwargs)
        if os.environ.get("VORNEQ_CI_MANIFEST_FILE"):
            # Django's built suite is the post-discovery, selected inventory,
            # before database or class fixtures run. It is not raw loader output.
            for ordinal, test in enumerate(leaves(suite)):
                emit("built", id=test.id(), ordinal=ordinal)
        return suite

    def get_resultclass(self):
        base = super().get_resultclass() or unittest.TextTestResult
        identities = self._evidence_identities

        def identity(test):
            # Some existing tests shadow instance id() with fixture data.
            # Use the identity captured before any test setup or execution.
            if isinstance(test, unittest.TestCase):
                return identities[id(test)]
            # unittest fixture error/skip holders are not selected test cases.
            return test.id()

        class EvidenceResult(base):
            def startTest(self, test):
                super().startTest(test)
                emit("start", id=identity(test))

            def addSuccess(self, test):
                super().addSuccess(test)
                emit("success", id=identity(test))

            def addSkip(self, test, reason):
                super().addSkip(test, reason)
                emit("skip", id=identity(test), reason=reason,
                     scope="test" if isinstance(test, unittest.TestCase) else "fixture")

            def addFailure(self, test, err):
                super().addFailure(test, err)
                emit("failure", id=identity(test))

            def addError(self, test, err):
                super().addError(test, err)
                emit("error", id=identity(test),
                     scope="test" if isinstance(test, unittest.TestCase) else "fixture")

            def addExpectedFailure(self, test, err):
                super().addExpectedFailure(test, err)
                emit("expected_failure", id=identity(test))

            def addUnexpectedSuccess(self, test):
                super().addUnexpectedSuccess(test)
                emit("unexpected_success", id=identity(test))

            def addSubTest(self, test, subtest, err):
                super().addSubTest(test, subtest, err)
                emit("subtest", id=identity(test), outcome="success" if err is None else "failure_or_error")

        return EvidenceResult

    def run_suite(self, suite, **kwargs):
        if self.parallel > 1:
            raise RuntimeError("structured LAB evidence requires serial unittest callbacks")
        # Keep strong references until all callbacks finish; object IDs cannot
        # be reused while the evidence inventory is active.
        cases = tuple(leaves(suite))
        selected = [test.id() for test in cases]
        self._evidence_identities = dict(zip(map(id, cases), selected))
        for ordinal, identity in enumerate(selected):
            emit("selected", id=identity, ordinal=ordinal)
        # R5: asynchronous in-process stack dumps coincided with SIGSEGV
        # in several unrelated SQLite and PostgreSQL CI tests. Preserve the
        # exact callbacks; the independent supervisor retains its deadline,
        # heartbeat and read-only PostgreSQL wait/lock sampling. No automatic
        # stack dump until that diagnostic path is independently qualified.
        result = super().run_suite(suite, **kwargs)
        emit("summary", selected=len(selected), unique_selected=len(set(selected)),
             tests_run=result.testsRun, skips=len(result.skipped),
             failures=len(result.failures), errors=len(result.errors),
             expected_failures=len(result.expectedFailures),
             unexpected_successes=len(result.unexpectedSuccesses),
             successful=result.wasSuccessful())
        return result
