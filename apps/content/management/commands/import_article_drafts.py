"""CONTENT-01: load the prepared article texts from ``apps/content/drafts`` as drafts.

Only creates what is missing. An existing version (same translation group and
language, or same address) is never changed, and nothing is published: an editor
reads each draft on the site and publishes it in the admin.
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.content.languages import versions_of
from apps.content.models import Article, Category

DRAFTS = Path(__file__).resolve().parents[2] / "drafts"
CATEGORY = {"slug": "vorneq", "name": "VORNEQ"}


def read_draft(path):
    """Return title, summary and text of one file: ``# title``, ``> summary``, then the text."""
    title, summary, text = (path.read_text(encoding="utf-8").split("\n\n", 2) + ["", ""])[:3]
    if not title.startswith("# ") or not summary.startswith("> ") or not text.strip():
        raise CommandError(f"{path.parent.name}/{path.name}: expected '# title', '> summary' and a text")
    return title[2:].strip(), summary[2:].strip(), text.strip()


class Command(BaseCommand):
    help = "Create the prepared articles as unpublished drafts; existing articles stay unchanged"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Only show what would be created")

    @transaction.atomic
    def handle(self, *args, **options):
        created = 0
        for path in sorted(DRAFTS.glob("*/*.md")):
            key, language = path.parent.name, path.stem
            title, summary, text = read_draft(path)
            slug = f"{key}-{language}"
            metadata = {"language": language, "translation_key": key}
            exists = (language in versions_of(Article(editorial_metadata={"translation_key": key}), Article.objects.all())
                      or Article.objects.filter(slug=slug).exists())
            if exists:
                self.stdout.write(f"unchanged {slug}")
                continue
            created += 1
            if options["dry_run"]:
                self.stdout.write(f"would create {slug}")
                continue
            category, _ = Category.objects.get_or_create(slug=CATEGORY["slug"], defaults={"name": CATEGORY["name"]})
            article = Article(title=title, slug=slug, summary=summary, content=text, category=category,
                              is_published=False, editorial_metadata=metadata)
            article.full_clean()
            article.save()
            self.stdout.write(f"draft {slug}")
        self.stdout.write(f"ARTICLE_DRAFTS {'dry_run' if options['dry_run'] else 'created'}={created}")
