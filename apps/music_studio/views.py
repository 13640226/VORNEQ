"""MUSIC-STUDIO-02A: studio shell and project workspace.

Every view is (1) behind ``VORNEQ_MUSIC_STUDIO_ENABLED`` (404 when off, so a
disabled studio is indistinguishable from a missing route), (2) login-only,
(3) owner-bound through the service layer (another user's project is a 404,
never a 403 that would confirm its existence). Mutations are POST + CSRF.
"""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.ai_core.music_composer.errors import ComposerError

from . import services
from .forms import ComposeForm, ProjectForm
from .models import MusicArtifact

EXPORT_KINDS = (MusicArtifact.MIDI, MusicArtifact.MUSICXML, MusicArtifact.V2JSON)
EXPORT_LABELS = {MusicArtifact.MIDI: "MIDI", MusicArtifact.MUSICXML: "MusicXML", MusicArtifact.V2JSON: "V2 JSON"}


def studio_view(view):
    """Flag first (before authentication), so a disabled studio never redirects to login."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not services.enabled():
            raise Http404()
        try:
            return view(request, *args, **kwargs)
        except services.NotFound:
            raise Http404() from None
        except services.StudioDisabled:
            raise Http404() from None
    return wrapper


def _workspace(request, project, *, project_form=None, compose_form=None, status=200):
    versions = services.project_versions(request.user, project.pk)
    return render(request, "music_studio/project.html", {
        "project": project,
        "versions": versions,
        "project_form": project_form or ProjectForm(initial={"title": project.title}),
        "compose_form": compose_form or ComposeForm(),
        "max_versions": services.max_versions(),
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
    stored = {a.kind: a for a in services.version_artifacts(row)}
    exports = [{"kind": k, "label": EXPORT_LABELS[k], "artifact": stored.get(k)} for k in EXPORT_KINDS]
    return render(request, "music_studio/version.html", {
        "project": row.project,
        "version": row,
        "summary": services.score_summary(core),
        "exports": exports,
    })


@studio_view
@login_required
@require_GET
def version_download(request, version_id, kind):
    if kind not in EXPORT_KINDS:
        raise Http404()
    try:
        result = services.export_version(request.user, version_id, kind)
    except ValueError as exc:
        if "EXPORT_UNREPRESENTABLE_V2" in str(exc):
            messages.error(request, _("This version contains data that %(format)s cannot represent "
                                      "without loss. Download V2 JSON to keep everything.")
                           % {"format": EXPORT_LABELS[kind]})
            return redirect("music_studio:version", version_id=version_id)
        raise
    response = HttpResponse(result.content, content_type=result.content_type)
    response["Content-Disposition"] = f'attachment; filename="{result.filename}"'
    response["Content-Length"] = str(result.size)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    response["X-VORNEQ-Export-Contract"] = result.contract
    response["X-VORNEQ-Export-SHA256"] = result.sha256
    return response
