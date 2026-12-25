"""Read-only schema readiness for the application database.

This is a runtime compatibility probe, not a financial authorization or full
DDL/ACL attestation. Never query customer rows or return object names/errors.
"""
import time
from functools import lru_cache

from django.apps import apps
from django.db import connections, router, transaction
from django.db.migrations.loader import MigrationLoader

APP_LABELS = ("ai_core", "memory", "music_studio")
LEDGER_LABELS = ("ai_ledger",)
ALL_APPS_CACHE_SECONDS = 600
_all_apps = {}


def _models_for(labels, alias):
    expected = {}
    for label in labels:
        config = apps.get_app_config(label)
        for model in config.get_models(include_auto_created=True):
            opts = model._meta
            if not opts.managed or opts.proxy or opts.swapped:
                continue
            if (router.db_for_read(model) != alias
                    or router.db_for_write(model) != alias
                    or not router.allow_migrate_model(alias, model)):
                raise ValueError("unexpected database route")
            expected.setdefault(opts.db_table, set()).update(
                field.column for field in opts.local_concrete_fields
            )
    return expected


@lru_cache(maxsize=8)
def _required_migrations(labels):
    # Load immutable migration definitions from this release, never execute them.
    loader = MigrationLoader(None, ignore_no_migrations=True)
    if any(label in loader.detect_conflicts() for label in labels):
        raise ValueError("conflicting migration graph")
    required = frozenset(key for key in loader.disk_migrations if key[0] in labels)
    if any(not any(app == label for app, _ in required) for label in labels):
        raise ValueError("missing migration definitions")
    return required


def _all_labels():
    """DB-01: every installed app with migrations in the application database."""
    loader = MigrationLoader(None, ignore_no_migrations=True)
    return tuple(sorted(loader.migrated_apps - set(LEDGER_LABELS)))


def _catalog(cursor, db, tables):
    if db.vendor == "postgresql":
        cursor.execute(
            """
            SELECT c.relname, a.attname
              FROM pg_catalog.pg_class c
              JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
             WHERE c.relkind IN ('r', 'p')
               AND pg_catalog.pg_table_is_visible(c.oid)
               AND a.attnum > 0 AND NOT a.attisdropped
               AND c.relname = ANY(%s)
            """,
            [list(tables)],
        )
        result = {}
        for table, column in cursor.fetchall():
            result.setdefault(table, set()).add(column)
        return result
    if db.vendor == "sqlite":
        present = set(db.introspection.table_names(cursor))
        return {
            table: {field.name for field in db.introspection.get_table_description(cursor, table)}
            for table in tables if table in present
        }
    raise ValueError("unsupported schema probe backend")


def check_schema(alias="default", *, all_apps=False):
    """Return a finite, non-sensitive status code; never run migrations.

    ``all_apps`` covers every app of the application database, not only the
    ones the chat needs. The ledger has its own database and its own alias.
    """
    if alias not in ("default", "ai_ledger"):
        return "wrong_alias"
    labels = APP_LABELS if alias == "default" else LEDGER_LABELS
    try:
        # The old Production release may not install music_studio; contracts
        # are derived from the exact running release's installed apps.
        labels = _all_labels() if all_apps and alias == "default" else tuple(
            label for label in labels if apps.is_installed("apps." + label))
        if not labels or (alias == "default" and "ai_core" not in labels):
            return "contract_missing"
        expected = _models_for(labels, alias)
        required = _required_migrations(labels)
    except Exception:
        return "contract_error"
    try:
        db = connections[alias]
        expected["django_migrations"] = {"app", "name"}
        # Cross-alias sentinel: the ledger and app databases must be separate.
        forbidden = "ai_ledger_budgetaccount" if alias == "default" else "ai_core_aiconversation"
        with transaction.atomic(using=alias):
            with db.cursor() as cursor:
                if db.vendor == "postgresql":
                    cursor.execute("SET LOCAL statement_timeout = '2000ms'")
                    cursor.execute("SET LOCAL lock_timeout = '1000ms'")
                catalog = _catalog(cursor, db, set(expected) | {forbidden})
                if forbidden in catalog:
                    return "wrong_alias"
                if not set(expected).issubset(catalog):
                    return "missing_table"
                if any(not columns.issubset(catalog[table]) for table, columns in expected.items()):
                    return "missing_column"
                cursor.execute("SELECT app, name FROM django_migrations")
                applied = set(cursor.fetchall())
                if not required.issubset(applied):
                    return "pending_migration"
        return "ok"
    except Exception:
        return "unavailable"


def check_all_apps():
    """DB-01: the wider check for /health/, read at most every ten minutes per process.

    A new release starts new processes, so the cache cannot hide its result.
    """
    if _all_apps.get("until", 0) <= time.monotonic():
        status = check_schema(all_apps=True)
        # A short outage must not be reported for ten minutes.
        seconds = 30 if status == "unavailable" else ALL_APPS_CACHE_SECONDS
        _all_apps.update(status=status, until=time.monotonic() + seconds)
    return _all_apps["status"]
