"""Route the AI budget ledger (ADR-022).

* ``shared`` (default): ledger models live ONLY in the separate ``ai_ledger``
  database alias; no application model is migrated there.
* ``local``: ledger models live in this environment's application database
  (``default``) so a reservation and its job binding can share ONE
  transaction. The ``ai_ledger`` alias, if still configured, is then only the
  read-only copy source and is never migrated.
"""
from django.conf import settings

SHARED_ALIAS = "ai_ledger"
LEDGER_APP = "ai_ledger"


def ledger_mode():
    return getattr(settings, "VORNEQ_AI_LEDGER_MODE", "shared")


LEDGER_ALIAS = "default" if ledger_mode() == "local" else SHARED_ALIAS


class AILedgerRouter:
    def db_for_read(self, model, **hints):
        return LEDGER_ALIAS if model._meta.app_label == LEDGER_APP else None

    def db_for_write(self, model, **hints):
        return LEDGER_ALIAS if model._meta.app_label == LEDGER_APP else None

    def allow_relation(self, obj1, obj2, **hints):
        labels = {obj1._meta.app_label, obj2._meta.app_label}
        if LEDGER_APP in labels:
            return labels == {LEDGER_APP}
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db == SHARED_ALIAS:
            # Shared mode: only the ledger. Local mode: the old shared DB is frozen.
            return app_label == LEDGER_APP and LEDGER_ALIAS == SHARED_ALIAS
        if app_label == LEDGER_APP:
            return db == LEDGER_ALIAS
        return None
