"""CHAT-KPI-01: numbers from stored turns; no content in the output, no ledger needed."""
import uuid
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.ai_core import chat_kpi
from apps.ai_core.models import AIConversation, AIMessage, AIMessageFeedback

SOURCE = [{"source_id": "S1", "title": "SECRET-TITLE", "url": "https://de.wikipedia.org/wiki/X"}]


class PercentileTests(SimpleTestCase):
    def test_nearest_rank(self):
        self.assertIsNone(chat_kpi.percentile([], 0.95))
        self.assertEqual(chat_kpi.percentile([7], 0.95), 7)
        self.assertEqual(chat_kpi.percentile(range(1, 101), 0.95), 95)
        self.assertEqual(chat_kpi.percentile([3, 1, 2], 0.5), 2)


class ChatKpiTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="kpi-secret-user")
        self.conversation = AIConversation.objects.create(owner=user, language="de")
        self.sequence = 0

    def turn(self, status="completed", code="", seconds=2, citations=(), age=0, reservation=None):
        self.sequence += 1
        message = AIMessage.objects.create(
            conversation=self.conversation, sequence=self.sequence, role="assistant", status=status, error_code=code,
            content="SECRET-CONTENT", citations=list(citations), ledger_reservation_id=reservation)
        created = timezone.now() - timedelta(days=age, minutes=5)
        AIMessage.objects.filter(pk=message.pk).update(
            created_at=created, finalized_at=None if status == "pending" else created + timedelta(seconds=seconds))
        return message

    def test_rates_waits_sources_and_exclusions(self):
        liked = self.turn(seconds=2, citations=SOURCE)
        AIMessageFeedback.objects.create(message=liked, rating="like")
        self.turn(seconds=4, code="model_knowledge")
        self.turn(seconds=30, code="model_knowledge")
        self.turn("failed", "provider_unavailable", seconds=90)
        self.turn("failed", "rate_limited")
        self.turn("failed", "cancelled")
        self.turn("pending")
        self.turn(age=40, seconds=500)
        k = chat_kpi.build(30)
        self.assertEqual((k["attempted"], k["completed"], k["refused_or_stopped"], k["with_sources"]), (4, 3, 2, 1))
        self.assertEqual((k["success_rate"], k["wait_median_s"], k["wait_p95_s"]), (0.75, 4, 30))
        self.assertEqual((k["errors"], k["likes"], k["enough_data"]), ({"provider_unavailable": 1}, 1, False))

    def test_failed_paid_requests_count_towards_the_cost_of_an_answer(self):
        first, second = uuid.uuid4(), uuid.uuid4()
        self.turn(reservation=first)
        self.turn("failed", "provider_unavailable", reservation=second)
        with patch("apps.ai_core.chat_kpi._ledger_costs", return_value=(3000, 2, 25000)) as ledger:
            k = chat_kpi.build(30)
        self.assertEqual(set(ledger.call_args.args[0]), {first, second})
        self.assertEqual((k["cost_per_answer_usd"], k["cost_uncertain_usd"]), (0.003, 0.025))

    def test_ledger_rows_are_split_into_settled_and_uncertain(self):
        from apps.ai_ledger.service import LEDGER_ALIAS
        rows = [("finalized", 1200, 50000), ("finalized", None, 50000), ("uncertain", None, 25675), ("reserved", None, 100)]
        with patch.dict("django.conf.settings.DATABASES", {LEDGER_ALIAS: {}}), \
                patch("apps.ai_ledger.models.BudgetReservation.objects") as objects:
            objects.using.return_value.filter.return_value.values_list.return_value = rows
            self.assertEqual(chat_kpi._ledger_costs([uuid.uuid4()]), (1200, 2, 25775))
            objects.using.assert_called_once_with(LEDGER_ALIAS)

    def test_empty_and_without_ledger_is_unknown_not_zero(self):
        out = StringIO()
        with patch("apps.ai_core.chat_kpi._ledger_costs", return_value=None):
            call_command("ai_chat_kpi", stdout=out)
        text = out.getvalue()
        for part in ("SUCCESS_RATE=UNKNOWN", "WAIT_P95=UNKNOWN", "COST_PER_ANSWER=UNKNOWN", "ERRORS=none"):
            self.assertIn(part, text)

    def test_output_has_no_content_or_identity(self):
        self.turn(citations=SOURCE)
        out = StringIO()
        call_command("ai_chat_kpi", days=7, stdout=out)
        for secret in ("SECRET", "kpi-secret-user", str(self.conversation.id), "wikipedia"):
            self.assertNotIn(secret, out.getvalue())
        self.assertIn("DAYS=7 ATTEMPTED=1 COMPLETED=1", out.getvalue())
        with self.assertRaises(CommandError):
            call_command("ai_chat_kpi", days=0)
