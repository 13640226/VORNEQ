"""Index V12-B3: optional, owner-scoped music continuation.

Consumes the existing request snapshot, not a second registry. A navigation
offer is not permission; the domain service and destination enforce their
own gates and ownership. No writes, score reads, execution or caching.
"""
from dataclasses import dataclass
from datetime import datetime

from django.urls import NoReverseMatch, reverse

from .contract import Admission, Readiness, Reason
from .snapshot import get_snapshot


@dataclass(frozen=True, slots=True)
class ProjectLink:
    href: str
    title: str
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class MusicContinuation:
    url: str | None = None
    projects: tuple[ProjectLink, ...] = ()


def music_continuation(request):
    user = request.user
    if getattr(user, "is_authenticated", False) is not True or user.pk is None:
        return MusicContinuation()

    from apps.music_studio.vorneq_app import workspace_enabled

    if not workspace_enabled():
        return MusicContinuation()

    entry = get_snapshot(request).for_app("music-studio")
    if (entry is None or entry.app_slug != "music-studio"
            or entry.authenticated is not True or entry.public
            or entry.readiness is not Readiness.RESTRICTED_PREVIEW
            or entry.admission is not Admission.ENTRY_OFFERED
            or entry.reason is not Reason.NONE):
        return MusicContinuation()

    try:
        url = reverse("music_studio:list")
    except NoReverseMatch:
        return MusicContinuation()
    if entry.destination != url:
        return MusicContinuation()

    from apps.music_studio import services

    try:
        summaries = services.home_recent_projects(user)
    except (services.StudioDisabled, services.NotFound):
        return MusicContinuation()

    # Missing project routes suppress the entire optional continuation, never
    # construct a fallback URL. The project endpoint still reauthorizes.
    try:
        projects = tuple(
            ProjectLink(reverse("music_studio:project", kwargs={"project_id": row.pk}),
                        row.title, row.updated_at)
            for row in summaries
        )
    except NoReverseMatch:
        return MusicContinuation()
    return MusicContinuation(url, projects)
