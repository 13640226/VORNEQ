from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable

from django.core.paginator import Paginator
from django.db import connection
from django.db.models import CharField, Count, F, Q, QuerySet, Window
from django.db.models.functions import Cast, Coalesce
from django.urls import reverse
from django.utils.translation import get_language

from apps.content.languages import prefer_language
from apps.content.legal import without_legal
from apps.content.models import Article
from apps.core.benchmark_visibility import (
    public_articles, public_library_items, public_media_assets,
)
from apps.media.models import MediaAsset
from library.models import AudioItem, LibraryItem
from marketplace.models import Product
from marketplace.selectors import public_products


@dataclass(frozen=True)
class SearchResult:
    key: str
    type: str
    title: str
    description: str
    url: str | None
    image_url: str | None
    source: str
    published_at: object
    price: object = None
    category: str | None = None
    media_type: str | None = None

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "type": self.type,
            "title": self.title,
            "description": self.description,
            "url": self.url,
            "image_url": self.image_url,
            "source": self.source,
            "published_at": self.published_at,
            "price": self.price,
            "category": self.category,
            "media_type": self.media_type,
        }


class SearchAdapter(ABC):
    type_name: str

    @abstractmethod
    def get_queryset(self, query: str, filters: dict) -> QuerySet:
        raise NotImplementedError

    @abstractmethod
    def serialize(self, instance, *, language: str) -> SearchResult:
        raise NotImplementedError

    @abstractmethod
    def global_time_expression(self):
        """Return the database expression matching SearchResult.published_at."""
        raise NotImplementedError

    def top_candidates(self, queryset: QuerySet, limit: int) -> QuerySet:
        """Return this adapter's top candidates using the global ordering semantics."""
        if limit <= 0:
            return queryset.none()
        return (
            queryset.annotate(
                _search_published_at=self.global_time_expression(),
                _search_pk_text=Cast("pk", output_field=CharField()),
            )
            .order_by("-_search_published_at", "-_search_pk_text")[:limit]
        )

    def window_count_candidates(self, queryset: QuerySet, limit: int) -> list:
        """Fetch bounded candidates and the exact adapter total in one query."""
        if limit <= 0:
            return []
        return list(
            queryset.annotate(
                _search_total=Window(expression=Count("pk")),
                _search_published_at=self.global_time_expression(),
                _search_pk_text=Cast("pk", output_field=CharField()),
            )
            .order_by("-_search_published_at", "-_search_pk_text")[:limit]
        )


class ArticleAdapter(SearchAdapter):
    type_name = "article"

    def get_queryset(self, query: str, filters: dict) -> QuerySet:
        qs = public_articles(
            Article.objects.filter(is_published=True)
        ).select_related("category")
        if query:
            qs = qs.filter(
                Q(title__icontains=query)
                | Q(summary__icontains=query)
                | Q(content__icontains=query)
            )
        category = filters.get("category")
        if category:
            qs = qs.filter(category__slug=category)
        # ARTICLES-01: one entry per article, in the reader's language where it exists.
        return prefer_language(without_legal(qs), get_language() or "en")

    def global_time_expression(self):
        return Coalesce("published_at", "created_at")

    def serialize(self, article: Article, *, language: str) -> SearchResult:
        image_url = article.image.url if article.image else None
        return SearchResult(
            key=f"article:{article.pk}",
            type=self.type_name,
            title=article.title,
            description=article.summary,
            url=reverse("article_detail", args=[article.slug]),
            image_url=image_url,
            source="",
            published_at=article.published_at or article.created_at,
            category=article.category.name,
        )


class ProductAdapter(SearchAdapter):
    type_name = "product"

    def get_queryset(self, query: str, filters: dict) -> QuerySet:
        # Shared public visibility: excludes known historical fixtures (also
        # protects AI retrieval, which uses this adapter).
        qs = public_products()
        if query:
            qs = qs.filter(
                Q(title__icontains=query)
                | Q(short_description__icontains=query)
                | Q(description__icontains=query)
                | Q(tags__icontains=query)
            )
        category = filters.get("category")
        if category:
            qs = qs.filter(category=category)
        if filters.get("price_min") not in (None, ""):
            qs = qs.filter(price__gte=filters["price_min"])
        if filters.get("price_max") not in (None, ""):
            qs = qs.filter(price__lte=filters["price_max"])
        return qs

    def global_time_expression(self):
        return Coalesce("published_at", "created_at")

    def serialize(self, product: Product, *, language: str) -> SearchResult:
        return SearchResult(
            key=f"product:{product.pk}",
            type=self.type_name,
            title=product.title,
            description=product.short_description or product.description,
            url=product.get_absolute_url(),
            image_url=product.image.url if product.image else None,
            source=product.seller.get_username(),
            published_at=product.published_at or product.created_at,
            price=product.price,
            category=product.category,
        )


class LibraryItemAdapter(SearchAdapter):
    type_name = "libraryitem"

    def get_queryset(self, query: str, filters: dict) -> QuerySet:
        qs = public_library_items(LibraryItem.objects.filter(is_published=True))
        if query:
            qs = qs.filter(
                Q(title__icontains=query)
                | Q(title_en__icontains=query)
                | Q(title_de__icontains=query)
                | Q(short_description__icontains=query)
                | Q(short_description_en__icontains=query)
                | Q(short_description_de__icontains=query)
                | Q(content__icontains=query)
                | Q(content_en__icontains=query)
                | Q(content_de__icontains=query)
                | Q(author__icontains=query)
                | Q(category__icontains=query)
            )
        item_type = filters.get("item_type")
        if item_type:
            qs = qs.filter(item_type=item_type)
        category = filters.get("category")
        if category:
            qs = qs.filter(category__icontains=category)
        return qs

    def global_time_expression(self):
        return Coalesce("published_at", "created_at")

    def serialize(self, item: LibraryItem, *, language: str) -> SearchResult:
        return SearchResult(
            key=f"library:{item.pk}",
            type=item.item_type,
            title=item.get_title(language),
            description=item.get_short_description(language),
            url=reverse("library:detail", kwargs={"slug": item.slug}),
            image_url=None,
            source=item.author,
            published_at=item.published_at or item.created_at,
            category=item.category or item.item_type,
        )


class MediaAssetAdapter(SearchAdapter):
    type_name = "mediaasset"

    def get_queryset(self, query: str, filters: dict) -> QuerySet:
        qs = public_media_assets(MediaAsset.objects.filter(is_active=True))
        if query:
            qs = qs.filter(
                Q(title__icontains=query)
                | Q(alt_text__icontains=query)
                | Q(mime_type__icontains=query)
            )
        media_type = filters.get("media_type")
        if media_type:
            qs = qs.filter(media_type=media_type)
        return qs

    def global_time_expression(self):
        return F("created_at")

    def serialize(self, asset: MediaAsset, *, language: str) -> SearchResult:
        return SearchResult(
            key=f"media:{asset.pk}",
            type=self.type_name,
            title=asset.title or asset.alt_text or str(asset.pk),
            description=asset.alt_text,
            url=None,
            # P0 MEDIA HOLD (OWNER-DEC-MEDIA-P0A-Z1-01, A2): never serialize a
            # storage URL. With private object storage, file.url is a presigned
            # GET URL that grants access to private bytes.
            image_url=None,
            source="",
            published_at=asset.created_at,
            media_type=asset.media_type,
        )


class AudioItemAdapter(SearchAdapter):
    """Compatibility adapter preserving the existing Home audio discovery path."""

    type_name = "audio"

    def get_queryset(self, query: str, filters: dict) -> QuerySet:
        qs = AudioItem.objects.filter(is_published=True, audio_file__isnull=False).exclude(
            audio_file=""
        )
        if query:
            qs = qs.filter(Q(title__icontains=query) | Q(description__icontains=query))
        return qs

    def global_time_expression(self):
        return F("created_at")

    def serialize(self, item: AudioItem, *, language: str) -> SearchResult:
        return SearchResult(
            key=f"audio:{item.pk}",
            type=self.type_name,
            title=item.title,
            description=item.description,
            url=reverse("library:audio_detail", kwargs={"pk": item.pk}),
            image_url=None,
            source="",
            published_at=item.created_at,
        )


class UnifiedSearch:
    """Retrieval-only search across public VORNEQ content surfaces."""

    DEFAULT_PAGE_SIZE = 12
    MAX_PAGE_SIZE = 50

    def __init__(self, adapters: Iterable[SearchAdapter] | None = None):
        # P0 MEDIA HOLD (OWNER-DEC-MEDIA-POLICY-01 / OWNER-DEC-MEDIA-P0A-Z1-01, A1):
        # MediaAssetAdapter is intentionally NOT registered by default, so no
        # MediaAsset title, id, alt text, URL or count reaches public search.
        # Do not replace this with MediaAsset.objects.none(): the narrow-CTE
        # path compiles each adapter queryset to SQL and raises EmptyResultSet,
        # which breaks all search (HTTP 500).
        self.adapters = list(
            adapters
            or (
                ArticleAdapter(),
                ProductAdapter(),
                LibraryItemAdapter(),
                AudioItemAdapter(),
            )
        )

    @staticmethod
    def normalize_query(query: str) -> str:
        return " ".join((query or "").strip().lower().split())[:200]

    @staticmethod
    def _requested_types(filters: dict) -> set[str] | None:
        requested_types = filters.get("types")
        if isinstance(requested_types, str):
            return {requested_types}
        if requested_types:
            return set(requested_types)
        return None

    @classmethod
    def _normalize_page_size(cls, page_size) -> int:
        try:
            page_size = int(page_size)
        except (TypeError, ValueError):
            page_size = cls.DEFAULT_PAGE_SIZE
        return min(max(1, page_size), cls.MAX_PAGE_SIZE)

    def collect(
        self,
        query: str = "",
        filters: dict | None = None,
        *,
        language: str | None = None,
    ) -> list[dict]:
        """Collect the complete result set for compatibility/reference callers."""
        normalized_query = self.normalize_query(query)
        filters = filters or {}
        language = language or get_language() or "en"
        requested_types = self._requested_types(filters)

        results: list[SearchResult] = []
        for adapter in self.adapters:
            if requested_types is not None and adapter.type_name not in requested_types:
                continue
            queryset = adapter.get_queryset(normalized_query, filters)
            results.extend(
                adapter.serialize(instance, language=language) for instance in queryset
            )

        results.sort(key=lambda item: (item.published_at, item.key), reverse=True)
        return [item.as_dict() for item in results]

    def _search_bounded(
        self,
        query: str,
        filters: dict,
        page,
        page_size: int,
        *,
        language: str,
    ) -> dict:
        """Pre-window production path retained as a compatibility fallback."""
        normalized_query = self.normalize_query(query)
        requested_types = self._requested_types(filters)

        querysets: list[tuple[SearchAdapter, QuerySet, int]] = []
        total = 0
        for adapter in self.adapters:
            if requested_types is not None and adapter.type_name not in requested_types:
                continue
            queryset = adapter.get_queryset(normalized_query, filters)
            count = queryset.count()
            total += count
            querysets.append((adapter, queryset, count))

        paginator = Paginator(range(total), page_size)
        page_obj = paginator.get_page(page)
        page_number = page_obj.number
        candidate_limit = page_number * page_size

        candidates: list[SearchResult] = []
        for adapter, queryset, count in querysets:
            if count == 0:
                continue
            candidates.extend(
                adapter.serialize(instance, language=language)
                for instance in adapter.top_candidates(queryset, candidate_limit)
            )

        return self._build_page_payload(
            candidates=candidates,
            total=total,
            page=page,
            page_size=page_size,
        )

    def _search_with_window_count(
        self,
        query: str,
        filters: dict,
        page: int,
        page_size: int,
        *,
        language: str,
    ) -> dict:
        """Compatibility path: exact count and bounded candidates in one query/adapter."""
        normalized_query = self.normalize_query(query)
        requested_types = self._requested_types(filters)
        candidate_limit = page * page_size

        candidates: list[SearchResult] = []
        total = 0
        for adapter in self.adapters:
            if requested_types is not None and adapter.type_name not in requested_types:
                continue
            queryset = adapter.get_queryset(normalized_query, filters)
            rows = adapter.window_count_candidates(queryset, candidate_limit)
            if not rows:
                continue
            total += int(rows[0]._search_total)
            candidates.extend(
                adapter.serialize(instance, language=language) for instance in rows
            )

        return self._build_page_payload(
            candidates=candidates,
            total=total,
            page=page,
            page_size=page_size,
        )

    @staticmethod
    def _build_page_payload(*, candidates, total: int, page, page_size: int) -> dict:
        paginator = Paginator(range(total), page_size)
        page_obj = paginator.get_page(page)
        page_number = page_obj.number

        candidates.sort(key=lambda item: (item.published_at, item.key), reverse=True)
        start = (page_number - 1) * page_size
        end = start + page_size
        page_results = [item.as_dict() for item in candidates[start:end]]

        return {
            "results": page_results,
            "total": total,
            "page": page_number,
            "total_pages": paginator.num_pages,
            "has_next": page_obj.has_next(),
            "has_previous": page_obj.has_previous(),
        }

    def search(
        self,
        query: str = "",
        filters: dict | None = None,
        page: int = 1,
        page_size: int = DEFAULT_PAGE_SIZE,
        *,
        language: str | None = None,
    ) -> dict:
        page_size = self._normalize_page_size(page_size)
        filters = filters or {}
        language = language or get_language() or "en"

        try:
            requested_page = int(page)
        except (TypeError, ValueError):
            requested_page = 0

        # Preserve Django's historical get_page() semantics for invalid/non-positive
        # input and keep the bounded path when window functions are unavailable.
        if requested_page <= 0 or not connection.features.supports_over_clause:
            return self._search_bounded(
                query,
                filters,
                page,
                page_size,
                language=language,
            )

        # Capability routing is explicit. Unexpected database errors are not
        # swallowed or converted into a fallback, so production faults stay visible.
        from apps.search.narrow_window import search_narrow_cte, supports_narrow_cte

        if supports_narrow_cte():
            return search_narrow_cte(
                self,
                query,
                filters,
                requested_page,
                page_size,
                language=language,
            )

        return self._search_with_window_count(
            query,
            filters,
            requested_page,
            page_size,
            language=language,
        )
