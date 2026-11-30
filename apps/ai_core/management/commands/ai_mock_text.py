"""Local-only synthetic model selection; never connects to providers."""
import json

from django.core.management.base import BaseCommand, CommandError

from apps.ai_core.mock_text_selection import run_mock_text
from apps.ai_core.provider_registry import RegistryError
from apps.ai_core.providers.exceptions import GatewayError
from apps.ai_core.sanitization import UnsafePrompt


class Command(BaseCommand):
    help = "Exercise explicit offline mock text selection with a synthetic question."
    requires_system_checks = []

    def add_arguments(self, parser):
        parser.add_argument("--offline-lab", action="store_true")
        parser.add_argument("--provider", required=True)
        parser.add_argument("--model", required=True)

    def handle(self, *args, **options):
        if not options["offline_lab"]:
            raise CommandError("explicit --offline-lab required")
        try:
            result = run_mock_text(provider_id=options["provider"], model_id=options["model"],
                                   actor=1, question="Synthetic question")
        except (RegistryError, GatewayError, UnsafePrompt) as exc:
            raise CommandError(getattr(exc, "code", "unsafe_prompt")) from None
        self.stdout.write(json.dumps(result, sort_keys=True))
