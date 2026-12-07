"""Prevent ordinary SQL UPDATE of immutable version and artifact rows.

DELETE remains available for user/project erasure. This is not an administrative
tamper-proof ledger: a database owner can change DDL. Only the two supported
database engines are accepted.
"""
from django.db import migrations

TABLES = ("music_studio_musicscoreversion", "music_studio_musicartifact")


def install(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    if vendor == "postgresql":
        schema_editor.execute("""
            CREATE FUNCTION music_studio_reject_update() RETURNS trigger
            LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'immutable music studio row' USING ERRCODE = '23514';
            END;
            $$;
        """)
        for table in TABLES:
            schema_editor.execute(
                f"CREATE TRIGGER music_studio_immutable BEFORE UPDATE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION music_studio_reject_update()")
    elif vendor == "sqlite":
        for table in TABLES:
            schema_editor.execute(
                f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
                "BEGIN SELECT RAISE(ABORT, 'immutable music studio row'); END;")
    else:
        raise RuntimeError("unsupported music studio database")


def uninstall(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    if vendor == "postgresql":
        for table in TABLES:
            schema_editor.execute(f"DROP TRIGGER music_studio_immutable ON {table}")
        schema_editor.execute("DROP FUNCTION music_studio_reject_update()")
    elif vendor == "sqlite":
        for table in TABLES:
            schema_editor.execute(f"DROP TRIGGER {table}_immutable")
    else:
        raise RuntimeError("unsupported music studio database")


class Migration(migrations.Migration):
    dependencies = [("music_studio", "0001_initial")]
    operations = [migrations.RunPython(install, uninstall)]
