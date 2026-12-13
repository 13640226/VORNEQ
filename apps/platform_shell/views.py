from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render

from apps.documents.services import DocumentService
from apps.documents.identity_resolver import IdentityNotFoundError

from .presentation.contract import Admission
from .presentation.snapshot import get_snapshot
from .registry import registry


def _offered_url(request, manifest):
    """V11.1F-B1: the launch link comes from the request's presentation snapshot.

    A manifest whose route is missing, or which requires authentication the
    request does not have, gets no link (fail closed). This never grants access.
    """
    entry = get_snapshot(request).for_app(manifest.slug)
    if entry is None or entry.admission is not Admission.ENTRY_OFFERED:
        return None
    return entry.destination


def _launcher_app(request, manifest):
    launch_url = _offered_url(request, manifest)

    return {
        "slug": manifest.slug,
        "label": manifest.label,
        "capability_count": len(manifest.capabilities),
        "launch_url": launch_url,
    }


@login_required
def personal_home(request):
    """Compose a lightweight authenticated home from domain-owned summaries."""
    try:
        recent = DocumentService.personal_home_recent_documents(user=request.user)
        viewed = DocumentService.personal_home_recently_viewed(user=request.user)
    except IdentityNotFoundError:
        # An unbound account may see onboarding, never document data.
        return render(request, "platform_shell/personal_home.html", {"identity_required": True})
    return render(request, "platform_shell/personal_home.html", {
        "recent_documents": recent,
        "recently_viewed_documents": viewed,
    })


@login_required
def app_launcher(request):
    """Render the installed-app launcher from the canonical platform registry."""
    return render(
        request,
        "platform_shell/launcher.html",
        {"apps": [_launcher_app(request, manifest) for manifest in registry.all()]},
    )


@login_required
def workspace_index(request):
    """Render installed apps as workspace entry points without granting authority."""
    return render(
        request,
        "platform_shell/workspace_index.html",
        {"apps": registry.all()},
    )


@login_required
def workspace_app(request, slug):
    """Render one app's workspace context without embedding or executing the app."""
    manifest = registry.get(slug)
    if manifest is None:
        raise Http404("App not found")

    app_url = _offered_url(request, manifest)

    return render(
        request,
        "platform_shell/workspace_app.html",
        {
            "app": manifest,
            "app_url": app_url,
            "has_launchable_url": app_url is not None,
        },
    )
