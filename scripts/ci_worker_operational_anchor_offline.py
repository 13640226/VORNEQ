"""Strict CI entry point for the disposable Git anchor regression suite."""
import gc
import os
import socket
import sys
import unittest
import warnings

from scripts import worker_operational_anchor_lab as anchor
from scripts import worker_github_anchor_adapter_lab as adapter
from scripts.worker_release_governance import Hold


def main():
    anchor.guard()
    adapter.guard()
    if (sys.version_info[:3] != (3, 14, 3) or os.getuid() != 1001
            or sys.flags.optimize or os.path.exists("/var/run/docker.sock")):
        raise Hold("OPERATIONAL_ANCHOR_CI_IDENTITY_INVALID")
    for host in ("pypi.org", "github.com", "1.1.1.1"):
        try:
            socket.create_connection((host, 443), timeout=3).close()
        except OSError:
            continue
        raise Hold("OPERATIONAL_ANCHOR_CI_EGRESS_DETECTED")
    print("OPERATIONAL_ANCHOR_CI_EGRESS_BLOCKED", flush=True)
    names = (
        "config.tests.test_worker_github_anchor_adapter_lab",
        "config.tests.test_ops06b_migration_anchor_lab",
        "config.tests.test_ops06b_github_transport_candidate",
        "config.tests.test_ops06b_identity_evidence_lab",
        "config.tests.test_worker_operational_anchor_lab",
        "config.tests.test_worker_external_anchor_lab",
        "config.tests.test_worker_hosted_policy",
        "config.tests.test_worker_release_governance",
    )
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always", ResourceWarning)
        suite = unittest.defaultTestLoader.loadTestsFromNames(names)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        del suite
        gc.collect()
        leaks = [w for w in seen if issubclass(w.category, ResourceWarning)]
    if leaks:
        for warning in leaks:
            print("RESOURCE_WARNING:", warning.message, file=sys.stderr)
        raise Hold("OPERATIONAL_ANCHOR_RESOURCE_LEAK")
    if not result.wasSuccessful() or result.skipped or result.testsRun < 118:
        raise Hold("OPERATIONAL_ANCHOR_REGRESSION_FAILED")
    print("SQLITE_RESOURCE_WARNINGS_ZERO")
    print("OPERATIONAL_ANCHOR_CI_PASS LIVE_RELEASE_HOLD")
    print("GITHUB_ANCHOR_ADAPTER_CI_PASS LIVE_RELEASE_HOLD")


if __name__ == "__main__":
    main()
