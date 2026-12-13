"""RECOVERY-28F-B containment: runtime guards, not independent DB authority."""
import uuid
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from apps.ai_ledger import router, service
from apps.ai_ledger.models import BudgetAccount


class Recovery28FContainmentTests(SimpleTestCase):
    def test_router_rejects_live_local_mode_and_stale_local_alias(self):
        for env in ("staging", "production"):
            for mode in ("local", "shared"):
                with self.subTest(env=env, mode=mode), override_settings(
                    VORNEQ_ENV=env, VORNEQ_AI_LEDGER_MODE=mode
                ), patch.object(router, "LEDGER_ALIAS", "default"):
                    obj = router.AILedgerRouter()
                    for operation in (lambda: obj.db_for_read(BudgetAccount),
                                      lambda: obj.db_for_write(BudgetAccount),
                                      lambda: obj.allow_migrate("default", "ai_ledger")):
                        with self.assertRaisesMessage(ImproperlyConfigured,
                                "HOLD_LOCAL_LEDGER_AUTHORITY_NOT_QUALIFIED"):
                            operation()

    def test_service_rejects_new_live_local_reservation_before_db(self):
        for env in ("staging", "production"):
            for mode in ("local", "shared"):
                with self.subTest(env=env, mode=mode), override_settings(
                    VORNEQ_ENV=env, VORNEQ_AI_LEDGER_MODE=mode
                ), patch.object(service, "LEDGER_ALIAS", "default"), patch.object(
                    service, "_approved_client"
                ) as client:
                    with self.assertRaisesMessage(service.LedgerUnavailable,
                                                 "ledger routing not qualified"):
                        service.reserve_with_config(
                            service.LedgerConfig(uuid.uuid4(), "synthetic"),
                            environment=env, service_id="fixture", git_sha="a"*40,
                            actor_id=7, model="fixture", input_bytes=1, max_output_tokens=1)
                    client.assert_not_called()

    def test_existing_shared_and_development_local_routes_preserved(self):
        for env, mode, alias in (
            ("staging", "shared", "ai_ledger"),
            ("production", "shared", "ai_ledger"),
            ("development", "local", "default"),
        ):
            with self.subTest(env=env, mode=mode), override_settings(
                VORNEQ_ENV=env, VORNEQ_AI_LEDGER_MODE=mode
            ), patch.object(router, "LEDGER_ALIAS", alias):
                self.assertEqual(router.AILedgerRouter().db_for_write(BudgetAccount), alias)
                self.assertEqual(router.AILedgerRouter().db_for_read(BudgetAccount), alias)
                self.assertTrue(router.AILedgerRouter().allow_migrate(alias, "ai_ledger"))
