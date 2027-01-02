"""Offline tests for the notice about open migrations after a deploy."""
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import TestCase, mock

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("vorneq_deploy_schema_notice", ROOT / "scripts" / "deploy_schema_notice.py")
notice = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = notice
SPEC.loader.exec_module(notice)

SHA = "a1" * 20
URL = "https://example.invalid"


def page(state="ok", release=SHA, **more):
    return io.BytesIO(json.dumps({"status": "ok", "release": release, "schema_all_apps": state, **more}).encode())


class NoticeTests(TestCase):
    def run_main(self, *answers, url=URL, sha=SHA, environment="production"):
        """Return (output, summary, number of requests)."""
        with tempfile.TemporaryDirectory() as folder:
            summary = Path(folder) / "summary.md"
            output = io.StringIO()
            with mock.patch.dict(os.environ, {"BASE_URL": url, "GITHUB_STEP_SUMMARY": str(summary)}), \
                    mock.patch.object(notice.urllib.request, "urlopen", side_effect=answers) as opened, \
                    mock.patch.object(notice.time, "sleep"), redirect_stdout(output):
                self.assertEqual(notice.main(["--environment", environment, "--sha", sha]), 0)
            return output.getvalue(), summary.read_text(encoding="utf-8"), opened.call_count

    def test_complete_schema_is_a_quiet_notice(self):
        output, summary, count = self.run_main(page())
        self.assertTrue(output.startswith("::notice title=production: Datenbank passt zum Code::"))
        self.assertIn("✅", summary)
        self.assertEqual(count, 1)

    def test_every_sign_of_a_missing_migration_warns_and_names_the_runbook(self):
        for state in ("missing_table", "missing_column", "pending_migration"):
            with self.subTest(state=state):
                output, summary, count = self.run_main(page(state), environment="staging")
                self.assertTrue(output.startswith(f"::warning title=staging: MIGRATION FEHLT ({state})::"))
                for text in (output, summary):
                    self.assertIn(notice.RUNBOOK, text)
                    self.assertIn("keine Freigabe", text)
                self.assertEqual(count, 1)
        self.assertTrue((ROOT / notice.RUNBOOK).is_file())

    def test_states_are_those_of_the_health_page(self):
        source = (ROOT / "config" / "schema_health.py").read_text(encoding="utf-8")
        returned = set(re.findall(r'return "([a-z_]+)"', source))
        self.assertEqual(returned, notice.KNOWN)

    def test_another_release_never_counts_and_is_asked_again(self):
        output, _, count = self.run_main(page(release="b2" * 20), page("missing_table"))
        self.assertIn("MIGRATION FEHLT", output)
        self.assertEqual(count, 2)
        for release in ("unknown", "", None, SHA[:6], 7):
            output, _, count = self.run_main(*(page(release=release) for _ in range(4)))
            self.assertIn("unklar", output)
            self.assertEqual(count, 4)

    def test_short_outage_is_asked_again_and_a_long_one_is_unclear(self):
        output, _, _ = self.run_main(page("unavailable"), urllib.error.URLError("down"), page())
        self.assertIn("::notice", output)
        output, _, count = self.run_main(*(page("unavailable") for _ in range(4)))
        self.assertIn("::warning title=production: Stand der Datenbank unklar (unavailable)", output)
        self.assertEqual(count, 4)

    def test_answer_with_503_is_read(self):
        error = urllib.error.HTTPError(URL, 503, "x", {}, page("missing_column"))
        self.assertIn("MIGRATION FEHLT", self.run_main(error)[0])

    def test_broken_or_foreign_answers_never_fail_and_are_not_repeated(self):
        for answer in (b"", b"[]", b"<html>", b"\xff", json.dumps(
                {"release": SHA, "schema_all_apps": "x\n::error::injected"}).encode(), json.dumps(
                {"release": SHA, "schema_all_apps": ["ok"]}).encode()):
            with self.subTest(answer=answer):
                output, summary, _ = self.run_main(*(io.BytesIO(answer) for _ in range(4)))
                self.assertIn("unklar", output)
                self.assertEqual(output.count("\n"), 1)
                self.assertNotIn("injected", output + summary)

    def test_unusable_configuration_sends_nothing(self):
        for change in ({"url": ""}, {"url": "http://example.invalid"}, {"sha": "abc"}, {"sha": SHA + "\n"}):
            with self.subTest(change=change):
                output, _, count = self.run_main(**change)
                self.assertIn("unklar", output)
                self.assertEqual(count, 0)


class WorkflowTests(TestCase):
    def test_notice_is_last_and_cannot_change_the_result(self):
        workflow = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
        before, step = workflow.split("      - name: Notice about open migrations\n")
        self.assertIn("name: Mark deployment result", before)
        self.assertIn("scripts/deploy_schema_notice.py\n          sparse-checkout-cone-mode", before)
        self.assertNotIn("- name:", step)
        self.assertIn("continue-on-error: true", step)
        self.assertIn("if: success()", step)
        for word in ("secrets.", "github.token", "GH_TOKEN"):
            self.assertNotIn(word, step)
