"""
Tests for VORNEQ_ENV environment classification (ADR-018 D1).

All scenarios exercise the real config.settings import path in a fresh
interpreter. No validation rules are mirrored in the test suite.
"""

import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase


class VorneqEnvBootTests(SimpleTestCase):
    REPO_ROOT = Path(__file__).resolve().parents[3]
    BOOT_COMMAND = [
        sys.executable,
        "-c",
        "import logging; logging.basicConfig(level=logging.WARNING); "
        "import config.settings as s; "
        "print('ledger_mode=' + s.VORNEQ_AI_LEDGER_MODE); "
        "print('ledger_enabled=' + str(s.VORNEQ_AI_LEDGER_ENABLED))",
    ]

    def _boot(self, *, env_value=None, debug_value=None, secret_value=None,
              ledger_mode=None, ledger_enabled=None):
        env = os.environ.copy()
        env.pop("VORNEQ_ENV", None)
        env.pop("DJANGO_DEBUG", None)
        env.pop("DJANGO_SECRET_KEY", None)
        env.pop("VORNEQ_AI_LEDGER_MODE", None)
        env.pop("VORNEQ_AI_LEDGER_ENABLED", None)
        if ledger_mode is not None:
            env["VORNEQ_AI_LEDGER_MODE"] = ledger_mode
        if ledger_enabled is not None:
            env["VORNEQ_AI_LEDGER_ENABLED"] = ledger_enabled

        if env_value is not None:
            env["VORNEQ_ENV"] = env_value
        if debug_value is not None:
            env["DJANGO_DEBUG"] = debug_value
        if secret_value is not None:
            env["DJANGO_SECRET_KEY"] = secret_value

        return subprocess.run(
            self.BOOT_COMMAND,
            cwd=self.REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def _assert_improperly_configured(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)

    def test_development_with_debug_true_succeeds(self):
        result = self._boot(env_value="development", debug_value="True")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_staging_with_debug_false_succeeds(self):
        result = self._boot(env_value="staging", debug_value="False")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_staging_with_debug_true_succeeds_with_warning(self):
        result = self._boot(env_value="staging", debug_value="True")
        self.assertEqual(result.returncode, 0, result.stderr)
        stderr_lower = result.stderr.lower()
        self.assertIn("warning", stderr_lower)
        self.assertIn("staging", stderr_lower)

    def test_production_with_debug_false_succeeds(self):
        result = self._boot(env_value="production", debug_value="False", secret_value="p0-test-production-secret")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_production_with_debug_true_fails(self):
        result = self._boot(env_value="production", debug_value="True", secret_value="p0-test-production-secret")
        self._assert_improperly_configured(result)
        self.assertIn("production", result.stderr)
        self.assertIn("DEBUG", result.stderr)

    def test_unset_env_fails(self):
        result = self._boot(env_value=None, debug_value="True")
        self._assert_improperly_configured(result)
        self.assertIn("unset", result.stderr)

    def test_empty_env_fails(self):
        result = self._boot(env_value="", debug_value="True")
        self._assert_improperly_configured(result)
        self.assertIn("unset", result.stderr)

    def test_invalid_env_fails(self):
        result = self._boot(env_value="invalid", debug_value="True")
        self._assert_improperly_configured(result)
        self.assertIn("invalid", result.stderr)

    def test_capitalized_env_fails(self):
        result = self._boot(env_value="Production", debug_value="False")
        self._assert_improperly_configured(result)
        self.assertIn("invalid", result.stderr)

    def test_production_without_secret_key_fails(self):
        result = self._boot(env_value="production", debug_value="False")
        self._assert_improperly_configured(result)
        self.assertIn("DJANGO_SECRET_KEY", result.stderr)

    def test_production_with_development_secret_key_fails(self):
        result = self._boot(
            env_value="production",
            debug_value="False",
            secret_value="django-insecure-development-only-change-me",
        )
        self._assert_improperly_configured(result)
        self.assertIn("DJANGO_SECRET_KEY", result.stderr)

    def test_production_with_explicit_secret_key_succeeds(self):
        result = self._boot(
            env_value="production",
            debug_value="False",
            secret_value="p0-test-production-secret",
        )
        self.assertEqual(result.returncode, 0, result.stderr)


    def test_local_ledger_mode_cannot_activate_in_live_environments(self):
        for environment in ("staging", "production"):
            for enabled in (None, "0", "1"):
                with self.subTest(environment=environment, enabled=enabled):
                    result = self._boot(
                        env_value=environment, debug_value="False",
                        secret_value="p0-test-production-secret",
                        ledger_mode="local", ledger_enabled=enabled,
                    )
                    self._assert_improperly_configured(result)
                    self.assertIn("HOLD_LOCAL_LEDGER_AUTHORITY_NOT_QUALIFIED",
                                  result.stderr)

    def test_local_ledger_development_remains_unpaid_lab_only(self):
        result = self._boot(env_value="development", debug_value="True",
                            ledger_mode="local", ledger_enabled="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ledger_mode=local", result.stdout)
        self.assertIn("ledger_enabled=False", result.stdout)

    def test_shared_ledger_remains_default_in_all_environments(self):
        for environment in ("development", "staging", "production"):
            with self.subTest(environment=environment):
                result = self._boot(env_value=environment, debug_value="False",
                                    secret_value="p0-test-production-secret")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("ledger_mode=shared", result.stdout)
                self.assertIn("ledger_enabled=False", result.stdout)

    def test_invalid_ledger_mode_is_rejected(self):
        result = self._boot(env_value="development", debug_value="True",
                            ledger_mode="LOCAL")
        self._assert_improperly_configured(result)
        self.assertIn("VORNEQ_AI_LEDGER_MODE must be", result.stderr)
