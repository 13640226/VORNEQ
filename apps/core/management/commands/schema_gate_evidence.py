"""Write evidence for ``scripts/schema_gate.py``. Reads the databases, changes nothing.

Not called by any workflow. The result contains no row, user, password or address of a
database: the cluster appears only as a hash, all other names are public in this repository.
"""
import hashlib
import importlib.util
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connections, router, transaction
from django.db.migrations.loader import MigrationLoader

from config.health import render_database_id
from config.schema_health import _catalog, _models_for


def load_gate():
    name = "vorneq_schema_gate"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, Path(settings.BASE_DIR, "scripts", "schema_gate.py"))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def _secrets():
    """Values that must never appear in the evidence, whatever field they would end up in.

    A weak password can equal a public name (in CI both are the product name); below
    twelve characters only a whole value counts. Hosts are left out: the Render instance
    id is part of the host name and is reported on purpose.
    """
    found = {connections[alias].settings_dict.get("PASSWORD") for alias in connections} | {settings.SECRET_KEY}
    found |= {value for name, value in os.environ.items() if re.search("PASSWORD|SECRET|TOKEN|_KEY|_URL", name)}
    return {value for value in found if value}


def _texts(value):
    if isinstance(value, dict):
        value = [*value.keys(), *value.values()]
    if isinstance(value, list):
        for item in value:
            yield from _texts(item)
    elif isinstance(value, str):
        yield value


def refuse_secrets(payload):
    secrets = _secrets()
    for text in _texts(payload):
        if any(text == secret or (len(secret) >= 12 and secret in text) for secret in secrets):
            raise CommandError("the evidence would contain a secret, nothing was written")


def _identity(db, cursor):
    cursor.execute(
        "SELECT current_database(), (SELECT system_identifier FROM pg_catalog.pg_control_system()), "
        "(SELECT timeline_id FROM pg_catalog.pg_control_checkpoint())")
    name, system, timeline = cursor.fetchone()
    return {
        "vendor": db.vendor,
        "name": name,
        "render_id": render_database_id(db.settings_dict.get("HOST")),
        "cluster": hashlib.sha256(f"vorneq-cluster:{system}".encode()).hexdigest(),
        "timeline": timeline,
    }


def _applied(cursor):
    cursor.execute("SELECT app, name FROM django_migrations")
    return sorted({f"{app}.{name}" for app, name in cursor.fetchall()})


def _required(gate, alias):
    loader = MigrationLoader(None, ignore_no_migrations=True)
    if loader.detect_conflicts():
        raise CommandError("conflicting migration graph")
    base, result = Path(settings.BASE_DIR).resolve(), []
    for (app, name), migration in sorted(loader.disk_migrations.items()):
        if not router.allow_migrate(alias, app):
            continue
        file = Path(sys.modules[migration.__module__].__file__).resolve()
        path = file.relative_to(base).as_posix() if file.is_relative_to(base) else None
        if not gate.is_manifest_path(path):
            path = None  # from an installed package, bound by the dependency file
        result.append({"app": app, "name": name, "path": path, "blob": gate.git_blob_id(file.read_bytes())})
    return result


def _missing(db, cursor, labels, alias):
    """Tables, columns and every named, valid constraint or index the models declare."""
    expected = _models_for(labels, alias)
    present = _catalog(cursor, db, expected)
    cursor.execute(
        "SELECT t.relname, c.conname FROM pg_catalog.pg_constraint c JOIN pg_catalog.pg_class t ON t.oid = c.conrelid "
        "WHERE c.convalidated AND pg_catalog.pg_table_is_visible(t.oid) "
        "UNION SELECT t.relname, i.relname FROM pg_catalog.pg_index x "
        "JOIN pg_catalog.pg_class i ON i.oid = x.indexrelid JOIN pg_catalog.pg_class t ON t.oid = x.indrelid "
        "WHERE x.indisvalid AND pg_catalog.pg_table_is_visible(t.oid)")
    named = set(cursor.fetchall())
    declared = {
        (model._meta.db_table, item.name)
        for label in labels for model in apps.get_app_config(label).get_models(include_auto_created=True)
        if model._meta.db_table in expected and model._meta.managed and not model._meta.proxy
        for item in (*model._meta.constraints, *model._meta.indexes)
    }
    return {
        "tables": sorted(set(expected) - set(present)),
        "columns": sorted(f"{table}.{column}" for table in present for column in expected[table] - present[table]),
        "constraints": sorted(f"{table}.{name}" for table, name in declared - named if table in present),
    }


class Command(BaseCommand):
    help = "Write a migration receipt or a schema verification for the deploy gate (read-only)."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("kind", choices=["migration-receipt", "schema-verification"])
        parser.add_argument("--environment", required=True, choices=["staging", "production"])
        parser.add_argument("--commit", required=True)
        parser.add_argument("--workflow", required=True)
        parser.add_argument("--run-id", required=True, type=int)
        parser.add_argument("--run-attempt", required=True, type=int)
        parser.add_argument("--started-at", help="receipt: UTC time at which the migration began")
        parser.add_argument("--authorization-id", help="receipt: ID of the owner's migration authorization")
        parser.add_argument("--output", required=True, type=Path)

    def handle(self, *args, **options):
        try:
            self.write(options)
        except DatabaseError as error:
            # The driver's message names host, port and user; workflow logs are public.
            raise CommandError(f"database error: {type(error).__name__}") from None

    def write(self, options):
        gate, kind = load_gate(), options["kind"]
        receipt = kind == gate.RECEIPT
        if receipt != bool(options["started_at"] and options["authorization_id"]):
            raise CommandError("--started-at and --authorization-id belong to a receipt, and only to a receipt")
        finished = datetime.now(timezone.utc)
        databases = {}
        for alias in gate.DATABASES:
            db = connections[alias]
            if db.vendor != "postgresql":
                raise CommandError("PostgreSQL is required")
            required = _required(gate, alias)
            with transaction.atomic(using=alias), db.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                cursor.execute("SET LOCAL statement_timeout = '10s'")
                databases[alias] = {"identity": _identity(db, cursor), "applied": _applied(cursor)}
                pending = {f"{item['app']}.{item['name']}" for item in required} - set(databases[alias]["applied"])
                if receipt and pending:
                    raise CommandError(f"{alias}: {len(pending)} migration(s) not applied, no receipt")
                if not receipt:
                    labels = sorted({item["app"] for item in required})
                    databases[alias] |= {"required": required, "missing": _missing(db, cursor, labels, alias)}
        payload = {
            "version": gate.VERSION, "kind": kind, "repository": gate.REPOSITORY,
            "environment": options["environment"], "commit": options["commit"],
            "manifest": gate.manifest_from_folder(Path(settings.BASE_DIR).resolve()).digest,
            "run": {"workflow": options["workflow"], "id": options["run_id"], "attempt": options["run_attempt"]},
            "created_at": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}", "databases": databases,
        }
        if receipt:
            payload |= {"authorization_id": options["authorization_id"], "started_at": options["started_at"],
                        "finished_at": f"{finished:%Y-%m-%dT%H:%M:%SZ}", "result": "success"}
        refuse_secrets(payload)
        text = json.dumps(payload, indent=1, sort_keys=True)
        gate.check_format(gate.parse_json(text.encode()), kind)
        options["output"].write_text(text, encoding="utf-8")
        self.stdout.write(f"{kind} {options['environment']} @ {options['commit'][:12]}")
