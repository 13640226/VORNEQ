from unittest.mock import patch

from django.db import connection, connections
from django.test import TestCase

from config.schema_health import check_schema, _models_for


class ApplicationSchemaReadinessTests(TestCase):
    def test_current_schema_is_ready(self):
        self.assertEqual(check_schema(), "ok")
        response = self.client.get("/health/ready/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["checks"]["schema"], "ok")

    def test_missing_table_rejected_by_real_catalog(self):
        contract = _models_for(("ai_core",), "default")
        contract["a5_nonexistent_schema_probe_table"] = {"id"}
        with patch("config.schema_health._models_for", return_value=contract):
            self.assertEqual(check_schema(), "missing_table")

    def test_missing_column_rejected_by_real_catalog(self):
        contract = _models_for(("ai_core",), "default")
        contract["ai_core_aiconversation"].add("a5_nonexistent_schema_probe_column")
        with patch("config.schema_health._models_for", return_value=contract):
            self.assertEqual(check_schema(), "missing_column")
            response = self.client.get("/health/")
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["checks"]["schema"], "missing_column")
            self.assertNotContains(response, "a5_nonexistent", status_code=503)

    def test_pending_migration_rejected(self):
        with patch("config.schema_health._required_migrations",
                   return_value=frozenset({("ai_core", "a5_missing_migration")})):
            self.assertEqual(check_schema(), "pending_migration")

    def test_wrong_alias_and_route_rejected(self):
        self.assertEqual(check_schema("unknown"), "wrong_alias")
        with patch("config.schema_health.router.db_for_read", return_value="ai_ledger"):
            self.assertEqual(check_schema(), "contract_error")

    def test_database_failure_redacted(self):
        with patch.object(connections["default"], "cursor", side_effect=RuntimeError("secret-in-error")):
            self.assertEqual(check_schema(), "unavailable")

    def test_liveness_does_not_query_database(self):
        with patch.object(connection, "cursor", side_effect=AssertionError("database used")):
            response = self.client.get("/health/live/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_health_probe_does_not_modify_migration_history(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM django_migrations")
            before = cursor.fetchone()[0]
        self.assertEqual(check_schema(), "ok")
        with connection.cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM django_migrations")
            self.assertEqual(cursor.fetchone()[0], before)


class LedgerSchemaReadinessTests(TestCase):
    databases = {"default", "ai_ledger"}

    def test_ledger_contract_is_separate(self):
        self.assertEqual(check_schema("ai_ledger"), "ok")
        self.assertEqual(check_schema("default"), "ok")

    def test_wrong_physical_database_rejected(self):
        # The app-side sentinel must detect a connection redirected at the ledger.
        with patch("config.schema_health.connections", {"default": connections["ai_ledger"]}):
            self.assertEqual(check_schema("default"), "wrong_alias")
