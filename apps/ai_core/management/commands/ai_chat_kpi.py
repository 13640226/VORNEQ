"""``python manage.py ai_chat_kpi [--days 30]``: chat quality in three numbers. Read-only, no model call."""
from django.core.management.base import BaseCommand, CommandError

from apps.ai_core import chat_kpi


def _show(value, pattern):
    return pattern.format(value) if value is not None else "UNKNOWN"


class Command(BaseCommand):
    help = "Show success rate, waiting time and cost per answer of the chat (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)

    def handle(self, *args, **options):
        if not 1 <= options["days"] <= 365:
            raise CommandError("--days must be between 1 and 365")
        k = chat_kpi.build(options["days"])
        share = k["with_sources"] / k["completed"] if k["completed"] else None
        lines = [
            f"DAYS={k['days']} ATTEMPTED={k['attempted']} COMPLETED={k['completed']} "
            f"REFUSED_OR_STOPPED={k['refused_or_stopped']}",
            "SUCCESS_RATE=" + _show(k["success_rate"], "{:.1%}"),
            "WAIT_P95=" + _show(k["wait_p95_s"], "{:.1f}s") + " MEDIAN=" + _show(k["wait_median_s"], "{:.1f}s"),
            "COST_PER_ANSWER=" + _show(k["cost_per_answer_usd"], "{:.5f} USD")
            + " UNCERTAIN_TOTAL=" + _show(k["cost_uncertain_usd"], "{:.5f} USD"),
            "WITH_SOURCES=" + _show(share, "{:.1%}") + f" LIKES={k['likes']} DISLIKES={k['dislikes']}",
            "ERRORS=" + (", ".join(f"{code}:{n}" for code, n in k["errors"].items()) or "none"),
        ]
        if not k["enough_data"]:
            lines.append(f"NOTE: fewer than {chat_kpi.MIN_SAMPLE} answers, the numbers are only a first impression.")
        self.stdout.write("\n".join(lines))
