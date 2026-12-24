from django import forms
from django.conf import settings
from django.contrib import admin
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.content.languages import language_of, translation_key_of, versions_of
from apps.content.legal import LEGAL_KEYS, forget_links, placeholders
from apps.content.models import Article, Category, Tag


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "parent")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


class ArticleForm(forms.ModelForm):
    """ARTICLES-01: language and translation group as fields, stored in ``editorial_metadata``."""

    language = forms.ChoiceField(
        label=_("Language of the article"), required=False,
        choices=[("", "—"), *settings.LANGUAGES])
    translation_key = forms.SlugField(
        label=_("Translation group"), required=False, max_length=100,
        help_text=_("Use the same short name for all language versions of one article, for example: what-is-vorneq"))

    class Meta:
        model = Article
        exclude = ("editorial_metadata",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["language"].initial = language_of(self.instance)
            self.fields["translation_key"].initial = translation_key_of(self.instance)
        if "content" in self.fields:
            self.fields["content"].help_text = _(
                "Formatting: ## heading, - list, | table |, **bold**, [text](https://address)")

    def clean(self):
        data = super().clean()
        language, key = data.get("language"), data.get("translation_key")
        if key and not language:
            self.add_error("language", _("Choose the language of this version."))
        elif key:
            probe = Article(editorial_metadata={"translation_key": key})
            others = versions_of(probe, Article.objects.exclude(pk=self.instance.pk))
            if language in others:
                self.add_error("language", _("This translation group already has a version in this language."))
        if key in LEGAL_KEYS and data.get("is_published") and placeholders(
                data.get("title"), data.get("summary"), data.get("content")):
            self.add_error("is_published", _("Fill in every [open point] before publishing this legal text."))
        return data

    def save(self, commit=True):
        metadata = dict(self.instance.editorial_metadata or {})
        for name in ("language", "translation_key"):
            if self.cleaned_data.get(name):
                metadata[name] = self.cleaned_data[name]
            else:
                metadata.pop(name, None)
        self.instance.editorial_metadata = metadata
        return super().save(commit)


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    form = ArticleForm
    list_display = (
        "title",
        "article_language",
        "category",
        "is_published",
        "published_at",
        "updated_at",
    )
    list_filter = ("is_published", "category", "tags")
    search_fields = ("title", "summary", "content")
    prepopulated_fields = {"slug": ("title",)}
    readonly_fields = ("created_at", "updated_at")
    filter_horizontal = ("tags",)

    @admin.display(description=_("Language of the article"))
    def article_language(self, article):
        return dict(settings.LANGUAGES).get(language_of(article), "—")

    def view_on_site(self, article):
        return reverse("article_detail", args=[article.slug])

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        forget_links()

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        forget_links()
