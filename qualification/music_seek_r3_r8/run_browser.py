"""R8 explicit-only launcher. Provision and isolate the environment externally.

No browser or DB is downloaded/created by this launcher. Preflight is mandatory
on this entrypoint before Django initialization or the test runner.
"""
import os
from qualification.music_seek_r3_r7.browser_preflight import run


def main():
    run()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    from django.conf import settings
    expected = {"default": "seek_browser_lab", "ai_ledger": "seek_browser_lab_ai_ledger"}
    if set(settings.DATABASES) != set(expected):
        raise RuntimeError("unexpected Django database aliases")
    for alias, name in expected.items():
        db = settings.DATABASES[alias]
        if (db.get("ENGINE") != "django.db.backends.postgresql"
                or db.get("HOST") != "postgres" or str(db.get("PORT")) != "5432"
                or db.get("NAME") != name or db.get("USER") != "seek_lab"
                or db.get("TEST", {}).get("NAME") not in (None, "test_" + name)):
            raise RuntimeError("Django database settings do not match synthetic lab")
    from django.core.management import execute_from_command_line
    execute_from_command_line(["manage.py", "test",
                               "qualification.music_seek_r3_r5.browser_lab",
                               "--verbosity", "2"])


if __name__ == "__main__":
    main()
