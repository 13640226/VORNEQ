"""Route the AI budget ledger (ADR-022).

* ``shared`` (default): ledger models live ONLY in the separate ``ai_ledger``
  database alias; no application model is migrated there.
* ``local``: ledger models live in this environment's application database
  (``default``) so a reservation and its job binding can share ONE
  transaction. The ``ai_ledger`` alias, if still configured, is then only the
  read-only copy source and is never migrated.
"""
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

SHARED_ALIAS = "ai_ledger"
LEDGER_APP = "ai_ledger"


def ledger_mode():
    mode = getattr(settings, "VORNEQ_AI_LEDGER_MODE", "shared")
    if mode not in ("shared", "local"):
        raise ImproperlyConfigured("INVALID_LEDGER_MODE")
    if mode == "local" and getattr(settings, "VORNEQ_ENV", "") != "development":
        raise ImproperlyConfigured("HOLD_LOCAL_LEDGER_AUTHORITY_NOT_QUALIFIED")
    return mode


LEDGER_ALIAS = "default" if ledger_mode() == "local" else SHARED_ALIAS


def checked_alias(alias=None):
    """Defense in depth; environment labels alone do not prove DB identity."""
    ledger_mode()
    alias = LEDGER_ALIAS if alias is None else alias
    if alias not in (SHARED_ALIAS, "default"):
        raise ImproperlyConfigured("INVALID_LEDGER_ALIAS")
    if alias == "default" and getattr(settings, "VORNEQ_ENV", "") != "development":
        raise ImproperlyConfigured("HOLD_LOCAL_LEDGER_AUTHORITY_NOT_QUALIFIED")
    return alias


class AILedgerRouter:
    def db_for_read(self, model, **hints):
        return checked_alias() if model._meta.app_label == LEDGER_APP else None

    def db_for_write(self, model, **hints):
        return checked_alias() if model._meta.app_label == LEDGER_APP else None

    def allow_relation(self, obj1, obj2, **hints):
        labels = {obj1._meta.app_label, obj2._meta.app_label}
        if LEDGER_APP in labels:
            return labels == {LEDGER_APP}
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db == SHARED_ALIAS:
            # Shared mode: only the ledger. Local mode: the old shared DB is frozen.
            return app_label == LEDGER_APP and checked_alias() == SHARED_ALIAS
        if app_label == LEDGER_APP:
            return db == checked_alias()
        return None
