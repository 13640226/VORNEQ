"""Hosted profile admission tests; settings are synthetic and process-local."""
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings
from apps.music_studio import jobs

class HostedAdmissionTests(SimpleTestCase):
    def test_hosted_defaults_are_one(self):
        for env in ("staging", "production"):
            with self.subTest(env=env), override_settings(VORNEQ_ENV=env):
                self.assertEqual((jobs.per_user_slots(), jobs.global_slots()), (1, 1))

    def test_unqualified_hosted_parallelism_refused(self):
        for env in ("staging", "production"):
            for name, fn in (
                ("VORNEQ_MUSIC_STUDIO_MAX_CONCURRENT_JOBS", jobs.per_user_slots),
                ("VORNEQ_MUSIC_STUDIO_MAX_GLOBAL_JOBS", jobs.global_slots),
            ):
                with self.subTest(env=env, name=name), override_settings(VORNEQ_ENV=env, **{name: 2}):
                    with self.assertRaises(ImproperlyConfigured):
                        fn()

    @override_settings(VORNEQ_ENV="development")
    def test_dev_defaults_unchanged(self):
        self.assertEqual((jobs.per_user_slots(), jobs.global_slots()), (2, 4))