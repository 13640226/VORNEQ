"""R4 LAB-only adapter: exercise the unchanged R1 harness in the PG18/Python 3.12 CI leg."""
import sys
import unittest
from django.db import connection
from . import independence_01ba_baseline as baseline


class NativeExportBaselineTests(baseline.NativeExportBaselineTests):
    @classmethod
    def setUpClass(cls):
        if sys.version_info[:2] != (3, 12) or connection.vendor != "postgresql":
            raise unittest.SkipTest("R4 scope: PostgreSQL 18.7 and Python 3.12 only")
        if connection.pg_version // 10000 != 18:
            raise unittest.SkipTest("R4 scope: PostgreSQL 18 only")
        if connection.settings_dict["NAME"] != "test_vorneq":
            raise RuntimeError("R4 requires disposable Django test_vorneq database")
        with connection.cursor() as cur:
            cur.execute("SELECT current_database(), current_user, current_setting('server_version_num'), current_setting('fsync'), current_setting('synchronous_commit')")
            identity = cur.fetchone()
        if identity != ("test_vorneq", "vorneq", "180007", "on", "on"):
            raise RuntimeError("R4 unexpected PostgreSQL identity or durability: " + repr(identity))
        print("01BA_RUNTIME " + repr(identity) + " python=" + sys.version, flush=True)
        super().setUpClass()

    def run(self, result=None):
        if result is None:
            result = self.defaultTestResult()
        keys = ("failures", "errors", "skipped", "expectedFailures", "unexpectedSuccesses")
        before = {key: len(getattr(result, key, [])) for key in keys}
        print("01BA_TEST_START " + self.id(), flush=True)
        ret = super().run(result)
        changed = [key for key in keys if len(getattr(result, key, [])) > before[key]]
        print("01BA_TEST_END " + self.id() + " " + (",".join(changed) if changed else "NO_RECORDED_FAILURE"), flush=True)
        return ret
