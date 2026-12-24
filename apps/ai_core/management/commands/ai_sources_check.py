"""Free check: would a chat question get sources? Public search only, never a model call.

``python manage.py ai_sources_check --sample`` runs 20 fixed questions (FA/DE/EN) and prints
the share with clearly relevant sources. ``--question "..." --language de`` checks one.
No provider, no ledger, no database, works with the feature flag on or off.
"""
from django.core.management.base import BaseCommand, CommandError

SAMPLE = (
    ("fa", "چرا آسمان آبی است؟"), ("fa", "فتوسنتز چیست؟"), ("fa", "ابن‌سینا که بود؟"),
    ("fa", "پایتخت استرالیا کجاست؟"), ("fa", "زلزله چگونه رخ می‌دهد؟"), ("fa", "حافظ در چه قرنی زندگی می‌کرد؟"),
    ("fa", "سیاه‌چاله چیست؟"),
    ("de", "Was ist Photosynthese?"), ("de", "Wie funktioniert eine Solarzelle?"),
    ("de", "Wer war Johannes Gutenberg?"), ("de", "Warum ist der Himmel blau?"),
    ("de", "Was ist die Relativitätstheorie?"), ("de", "Wie entsteht ein Regenbogen?"),
    ("de", "Was macht das Bundesverfassungsgericht?"),
    ("en", "What is quantum computing?"), ("en", "Who was Ada Lovelace?"), ("en", "How do vaccines work?"),
    ("en", "What causes tides?"), ("en", "What is the Silk Road?"), ("en", "How many moons does Jupiter have?"),
)


class Command(BaseCommand):
    help = "Check for free whether chat questions would get public sources (no model call)."

    def add_arguments(self, parser):
        parser.add_argument("--sample", action="store_true")
        parser.add_argument("--question", default="")
        parser.add_argument("--language", choices=("fa", "de", "en"), default="de")

    def handle(self, *args, **options):
        from apps.ai_core import sources_first
        from apps.ai_core.engine.explanations import OMISSION
        from apps.ai_core.views_global import request_retriever
        questions = SAMPLE if options["sample"] else ((options["language"], options["question"].strip()),)
        if not all(text for _, text in questions):
            raise CommandError("Use --sample or --question \"...\"")
        with_sources = explained = 0
        for language, text in questions:
            outcome, found = sources_first.lookup(text, language, retriever_factory=lambda: request_retriever(False))
            with_sources += found is not None
            titles = "; ".join(source["title"] for source in found.sources) if found else ""
            self.stdout.write(f"{outcome:<12} {language}  {text}" + (f"  ->  {titles}" if titles else ""))
            excerpt = found.sources[0]["excerpt"] if found else ""
            if OMISSION in excerpt:
                explained += 1
                self.stdout.write(f"{'':<12}     passage: {excerpt[:160]}")
        self.stdout.write(f"WITH_SOURCES={with_sources}/{len(questions)} WITH_PASSAGE={explained} FLAG_ON={sources_first.enabled()} MODEL_CALLS=0")
