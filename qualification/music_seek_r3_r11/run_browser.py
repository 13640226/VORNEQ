"""R11 entrypoint: mandatory preflight before test database creation."""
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
    labels = ["qualification.music_seek_r3_r11.browser_lab"]
    if os.environ.get("SEEK_FIX05_R1") == "1":
        labels += [
            "apps.music_studio.tests.test_seek_fix05_http_lifecycle",
            "apps.music_studio.tests.test_seek_range_retry_r12_fix02",
            "apps.music_studio.tests.test_seek_host_authority_r3_r7",
            "apps.music_studio.tests.test_seek_host_slots_r3_r5",
            "apps.music_studio.tests.test_seek_integrated_host_r3_r8",
        ]
    execute_from_command_line(["manage.py", "test", *labels, "--verbosity", "2"])


if __name__ == "__main__":
    main()
