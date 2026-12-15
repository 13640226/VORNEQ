"""LAB-only structured unittest identities; no test selection or result overrides."""
import json
import unittest

from django.test.runner import DiscoverRunner


def emit(kind, **fields):
    print("\nSEEK_FIX06_R1_EVIDENCE " + json.dumps(
        {"kind": kind, **fields}, ensure_ascii=True, sort_keys=True), flush=True)


def leaves(suite):
    if isinstance(suite, unittest.TestSuite):
        for child in suite:
            yield from leaves(child)
    else:
        yield suite


class EvidenceRunner(DiscoverRunner):
    def get_resultclass(self):
        base = super().get_resultclass() or unittest.TextTestResult

        class EvidenceResult(base):
            def startTest(self, test):
                super().startTest(test)
                emit("start", id=test.id())

            def addSuccess(self, test):
                super().addSuccess(test)
                emit("success", id=test.id())

            def addSkip(self, test, reason):
                super().addSkip(test, reason)
                emit("skip", id=test.id(), reason=reason,
                     scope="test" if isinstance(test, unittest.TestCase) else "fixture")

            def addFailure(self, test, err):
                super().addFailure(test, err)
                emit("failure", id=test.id())

            def addError(self, test, err):
                super().addError(test, err)
                emit("error", id=test.id(),
                     scope="test" if isinstance(test, unittest.TestCase) else "fixture")

            def addExpectedFailure(self, test, err):
                super().addExpectedFailure(test, err)
                emit("expected_failure", id=test.id())

            def addUnexpectedSuccess(self, test):
                super().addUnexpectedSuccess(test)
                emit("unexpected_success", id=test.id())

            def addSubTest(self, test, subtest, err):
                super().addSubTest(test, subtest, err)
                emit("subtest", id=test.id(), outcome="success" if err is None else "failure_or_error")

        return EvidenceResult

    def run_suite(self, suite, **kwargs):
        if self.parallel > 1:
            raise RuntimeError("structured LAB evidence requires serial unittest callbacks")
        selected = [test.id() for test in leaves(suite)]
        for ordinal, identity in enumerate(selected):
            emit("selected", id=identity, ordinal=ordinal)
        result = super().run_suite(suite, **kwargs)
        emit("summary", selected=len(selected), unique_selected=len(set(selected)),
             tests_run=result.testsRun, skips=len(result.skipped),
             failures=len(result.failures), errors=len(result.errors),
             expected_failures=len(result.expectedFailures),
             unexpected_successes=len(result.unexpectedSuccesses),
             successful=result.wasSuccessful())
        return result
