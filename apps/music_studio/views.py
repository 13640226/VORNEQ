"""MUSIC-STUDIO-02A: studio shell and project workspace.

Every view is (1) behind ``VORNEQ_MUSIC_STUDIO_ENABLED`` (404 when off, so a
disabled studio is indistinguishable from a missing route), (2) login-only,
(3) owner-bound through the service layer (another user's project is a 404,
never a 403 that would confirm its existence). Mutations are POST + CSRF.
"""
import logging
from functools import wraps

from django.contrib import messages
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST, require_safe

from apps.ai_core.music_composer.errors import ComposerError

from . import services, audio_library
from .note_preview import note_preview
from .vorneq_app import workspace_enabled
from .forms import ComposeForm, ProjectForm
from .models import MusicArtifact

logger = logging.getLogger("vorneq.music_studio")

EXPORT_KINDS = (MusicArtifact.MIDI, MusicArtifact.MUSICXML, MusicArtifact.V2JSON)
EXPORT_LABELS = {MusicArtifact.MIDI: "MIDI", MusicArtifact.MUSICXML: "MusicXML", MusicArtifact.V2JSON: "V2 JSON"}


def studio_view(view):
    """Flag first (before authentication), so a disabled studio never redirects to login."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not workspace_enabled() or not services.enabled():
            raise Http404()
        try:
            return view(request, *args, **kwargs)
        except services.NotFound:
            raise Http404() from None
        except services.StudioDisabled:
            raise Http404() from None
        except services.Busy:
            response = render(request, "music_studio/busy.html", {"aborted": False}, status=429)
            response["Retry-After"] = "5"
            return response
        except services.ResourceLimitExceeded:
            return render(request, "music_studio/busy.html", {"too_large": True}, status=413)
        except services.JobAborted:
            logger.warning("music_studio job aborted user=%s view=%s args=%s",
                           getattr(request.user, "pk", None), view.__name__, kwargs)
            return render(request, "music_studio/busy.html", {"aborted": True}, status=503)
        except services.IntegrityFailure as exc:
            # Server-side incident (corruption/tampering): log identifiers only, show a generic page.
            logger.error("music_studio integrity failure user=%s view=%s args=%s reason=%s",
                         getattr(request.user, "pk", None), view.__name__, kwargs, exc)
            return render(request, "music_studio/integrity_error.html", status=500)
    return wrapper


def _workspace(request, project, *, project_form=None, compose_form=None, status=200):
    versions = services.project_versions(request.user, project.pk)
    return render(request, "music_studio/project.html", {
        "project": project,
        "versions": versions,
        "project_form": project_form or ProjectForm(initial={"title": project.title}),
        "compose_form": compose_form or ComposeForm(),
        "max_versions": services.max_versions(),
        "audio_library_enabled": audio_library.enabled(),
        "audio_assets": audio_library.list_audio(request.user, project.pk) if audio_library.enabled() else (),
        "audio_upload_max": min(audio_library.MAX_BYTES, services.max_artifact_bytes()),
    }, status=status)


@studio_view
@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def project_list(request):
    form = ProjectForm(request.POST or None)
    status = 200
    if request.method == "POST":
        if form.is_valid():
            try:
                project = services.create_project(request.user, form.cleaned_data["title"])
            except services.LimitReached:
                form.add_error(None, _("You have reached the maximum number of music projects."))
                status = 409
            else:
                return redirect("music_studio:project", project_id=project.pk)
        else:
            status = 400
    return render(request, "music_studio/list.html", {
        "projects": services.list_projects(request.user),
        "form": form,
        "max_projects": services.max_projects(),
        "used_bytes": services.stored_bytes(request.user),
        "max_bytes": services.max_user_bytes(),
    }, status=status)


@studio_view
@login_required
@never_cache
@require_GET
def project_detail(request, project_id):
    return _workspace(request, services.get_project(request.user, project_id))


@studio_view
@login_required
@require_POST
def project_rename(request, project_id):
    project = services.get_project(request.user, project_id)
    form = ProjectForm(request.POST)
    if not form.is_valid():
        return _workspace(request, project, project_form=form, status=400)
    services.rename_project(request.user, project.pk, form.cleaned_data["title"])
    messages.success(request, _("Project saved."))
    return redirect("music_studio:project", project_id=project.pk)


@studio_view
@login_required
@require_POST
def project_compose(request, project_id):
    project = services.get_project(request.user, project_id)
    form = ComposeForm(request.POST)
    if not form.is_valid():
        return _workspace(request, project, compose_form=form, status=400)
    try:
        version = services.compose_version(request.user, project.pk, form.spec())
    except services.LimitReached:
        form.add_error(None, _("This project has reached the maximum number of versions."))
        return _workspace(request, project, compose_form=form, status=409)
    except ComposerError:
        form.add_error(None, _("These settings cannot be composed. Please use fewer bars."))
        return _workspace(request, project, compose_form=form, status=400)
    except services.StorageQuotaExceeded:
        form.add_error(None, _("Your music storage is full. Delete projects to free space."))
        return _workspace(request, project, compose_form=form, status=409)
    except services.Busy:
        form.add_error(None, _("Another music job is still running. Please try again in a moment."))
        return _workspace(request, project, compose_form=form, status=429)
    messages.success(request, _("Version %(number)s saved.") % {"number": version.number})
    return redirect("music_studio:version", version_id=version.pk)


@studio_view
@login_required
@require_POST
def project_delete(request, project_id):
    project = services.get_project(request.user, project_id)
    if request.POST.get("confirm_title", "").strip() != project.title:
        messages.error(request, _("To delete, type the exact project title."))
        return redirect("music_studio:project", project_id=project.pk)
    services.delete_project(request.user, project.pk)
    messages.success(request, _("Project deleted."))
    return redirect("music_studio:list")


@studio_view
@login_required
@never_cache
@require_GET
def version_detail(request, version_id):
    row = services.get_version_row(request.user, version_id)
    core = services.read_score_version(request.user, version_id)
    show_notes = request.GET.getlist("notes") == ["1"]
    stored = {a.kind: a for a in services.version_artifacts(row)}
    exports = [{"kind": k, "label": EXPORT_LABELS[k], "artifact": stored.get(k)} for k in EXPORT_KINDS]
    return render(request, "music_studio/version.html", {
        "project": row.project,
        "version": row,
        "summary": services.score_summary(core),
        "show_notes": show_notes,
        "playback_enabled": getattr(settings, "VORNEQ_MUSIC_PLAYBACK_ENABLED", False) is True,
        "note_preview": note_preview(core) if show_notes else (),
        "exports": exports,
    })


@studio_view
@login_required
@require_POST
def version_export(request, version_id, kind):
    """State-changing: creates the stored artifact once (CSRF-protected POST), then
    redirects to the read-only download."""
    if kind not in EXPORT_KINDS:
        raise Http404()
    try:
        services.export_version(request.user, version_id, kind)
    except services.ExportUnrepresentable:
        messages.error(request, _("This version contains data that %(format)s cannot represent "
                                  "without loss. Download V2 JSON to keep everything.")
                       % {"format": EXPORT_LABELS[kind]})
        return redirect("music_studio:version", version_id=version_id)
    except services.StorageQuotaExceeded:
        messages.error(request, _("Your music storage is full. Delete projects to free space."))
        return redirect("music_studio:version", version_id=version_id)
    return redirect("music_studio:download", version_id=version_id, kind=kind)


@studio_view
@login_required
@require_safe
def version_download(request, version_id, kind):
    """Read-only: serves an already prepared, integrity-checked artifact. Never creates one,
    so prefetchers, crawlers and cross-site GETs cannot trigger work or storage."""
    if kind not in EXPORT_KINDS:
        raise Http404()
    result = services.stored_export(request.user, version_id, kind)
    response = HttpResponse(result.content, content_type=result.content_type)
    response["Content-Disposition"] = f'attachment; filename="{result.filename}"'
    response["Content-Length"] = str(result.size)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    response["X-VORNEQ-Export-Contract"] = result.contract
    response["X-VORNEQ-Export-SHA256"] = result.sha256
    return response


def playback_view(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if getattr(settings, "VORNEQ_MUSIC_PLAYBACK_ENABLED", False) is not True:
            raise Http404()
        return view(request, *args, **kwargs)
    return wrapper


@studio_view
@playback_view
@login_required
@never_cache
@require_GET
def version_playback(request, version_id):
    """Private, read-only MIDI stream for explicit user-initiated browser playback."""
    try:
        data = services.playback_midi(request.user, version_id)
    except services.ExportUnrepresentable:
        return HttpResponse(status=422, headers={"Cache-Control": "private, no-store"})
    return HttpResponse(data, content_type="audio/midi", headers={
        "Content-Length": str(len(data)),
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })
