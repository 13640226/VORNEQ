"""Pages for research projects. ``ResearchService`` makes every decision about access.

With the flag off every address answers 404, even before the sign-in page. Changes are
POST only and name the revision the page was built from.
"""
import hashlib
import logging
import re
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from . import export
from .forms import CommentForm, EraseForm, ExportForm, ProjectForm
from .models import ProjectItem
from .services import Conflict, LimitReached, NotFound, ResearchService
from .vorneq_app import enabled

logger = logging.getLogger("vorneq.research")

READ, CHANGE, FORM = ("GET", "HEAD"), ("POST",), ("GET", "HEAD", "POST")


def page(*methods):
    def decorate(view):
        guarded = login_required(never_cache(require_http_methods(methods)(view)))

        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not enabled():
                raise Http404
            try:
                return guarded(request, *args, **kwargs)
            except NotFound:
                raise Http404 from None
            except PermissionDenied:  # the account has no active identity
                return never_cache(render)(request, "research/unavailable.html", status=403)
        return wrapper
    return decorate


def _revision(request):
    value = request.POST.get("revision", "")
    return int(value) if re.fullmatch(r"[0-9]{1,9}", value) else None


def _changed_meanwhile():
    return _("This project was changed in the meantime. Nothing was saved. Please check it and try again.")


def _query(request):
    """Free of control characters, which PostgreSQL would refuse."""
    return "".join(c for c in request.GET.get("q", "") if c.isprintable()).strip()[:100]


@page(*READ)
def project_list(request):
    return render(request, "research/list.html", {
        "projects": ResearchService.projects(user=request.user),
        "trash_count": ResearchService.projects(user=request.user, trash=True).count(),
    })


@page(*FORM)
def project_create(request):
    ResearchService.projects(user=request.user)  # an account without identity learns it before typing
    form, status = ProjectForm(request.POST or None), 200
    if request.method == "POST":
        status = 400
        if form.is_valid():
            try:
                project = ResearchService.create(user=request.user, **form.cleaned_data)
            except LimitReached:
                form.add_error(None, _("You have reached the limit of %(limit)s projects, including the trash.")
                               % {"limit": settings.VORNEQ_RESEARCH_MAX_PROJECTS})
                status = 409
            else:
                return redirect("research:project", project_id=project.pk)
    return render(request, "research/form.html", {"form": form}, status=status)


@page(*READ)
def project_detail(request, project_id):
    project, entries = ResearchService.overview(user=request.user, project_id=project_id)
    return render(request, "research/project.html", {
        "project": project, "entries": entries, "trash_days": settings.VORNEQ_RESEARCH_TRASH_DAYS,
    })


@page(*FORM)
def project_edit(request, project_id):
    project = ResearchService.get(user=request.user, project_id=project_id)
    form, status = ProjectForm(initial={"title": project.title, "question": project.question}), 200
    if request.method == "POST":
        form, status = ProjectForm(request.POST), 400
        if form.is_valid():
            try:
                ResearchService.edit(
                    user=request.user, project_id=project_id, revision=_revision(request), **form.cleaned_data)
            except Conflict:
                # Keeps what was typed and shows the saved state next to it.
                project = ResearchService.get(user=request.user, project_id=project_id)
                return render(request, "research/form.html",
                              {"form": form, "project": project, "conflict": _changed_meanwhile()}, status=409)
            messages.success(request, _("Project saved."))
            return redirect("research:project", project_id=project_id)
    return render(request, "research/form.html", {"form": form, "project": project}, status=status)


def _change(request, call, done):
    """Runs a change that has no form to show again; reports the outcome on the next page."""
    try:
        call(user=request.user, revision=_revision(request))
    except Conflict:
        messages.error(request, _changed_meanwhile())
        return False
    messages.success(request, done)
    return True


@page(*CHANGE)
def project_delete(request, project_id):
    if _change(request, lambda **known: ResearchService.delete(project_id=project_id, **known),
               _("Project moved to the trash.")):
        return redirect("research:list")
    return redirect("research:project", project_id=project_id)


@page(*READ)
def trash(request):
    keep = timedelta(days=settings.VORNEQ_RESEARCH_TRASH_DAYS)
    projects = list(ResearchService.projects(user=request.user, trash=True).order_by("-deleted_at", "pk"))
    for project in projects:
        project.final_deletion = project.deleted_at + keep
    return render(request, "research/trash.html", {
        "projects": projects, "trash_days": settings.VORNEQ_RESEARCH_TRASH_DAYS})


@page(*FORM)
def project_erase(request, project_id):
    """A page of its own asks first, because nothing brings the project back afterwards."""
    def current():
        return ResearchService.trashed(user=request.user, project_id=project_id)

    context, status, form = {"project": current()}, 200, EraseForm()
    if request.method == "POST":
        form, status = EraseForm(request.POST), 400
        if form.is_valid():
            try:
                ResearchService.erase(user=request.user, project_id=project_id, revision=_revision(request))
            except Conflict:
                # Asks again, with the box empty and the present state of the project.
                context, status, form = {"project": current(), "conflict": _changed_meanwhile()}, 409, EraseForm()
            else:
                messages.success(request, _("Project deleted for good. Your documents, notes and chats are unchanged."))
                return redirect("research:trash")
    return render(request, "research/erase.html", {**context, "form": form}, status=status)


@page(*CHANGE)
def project_restore(request, project_id):
    if _change(request, lambda **known: ResearchService.restore(project_id=project_id, **known),
               _("Project restored.")):
        return redirect("research:project", project_id=project_id)
    return redirect("research:trash")


@page(*FORM)
def item_add(request, project_id):
    """Chooses among the person's own things; adding returns to the same list."""
    kind = request.GET.get("kind")
    if kind not in ProjectItem.Kind.values:
        kind = ProjectItem.Kind.DOCUMENT.value
    query = _query(request)
    number = request.GET.get("page", "")
    number = max(int(number), 1) if re.fullmatch(r"[0-9]{1,6}", number) else 1
    here = reverse("research:add", kwargs={"project_id": project_id})

    def address(**changes):
        return f"{here}?{urlencode({'kind': kind, 'q': query, 'page': number, **changes})}"

    if request.method == "POST":
        try:
            _change(request, lambda **known: ResearchService.add_item(
                project_id=project_id, kind=kind, object_id=request.POST.get("object_id", ""), **known),
                _("Added to the project."))
        except LimitReached:
            messages.error(request, _("This project already has the maximum of %(limit)s entries.")
                           % {"limit": settings.VORNEQ_RESEARCH_MAX_ITEMS})
        return redirect(address())
    project, choices, more = ResearchService.choices(
        user=request.user, project_id=project_id, kind=kind, query=query, page=number)
    labels = ((ProjectItem.Kind.DOCUMENT.value, _("Documents")), (ProjectItem.Kind.NOTE.value, _("Notes")),
              (ProjectItem.Kind.CONVERSATION.value, _("Chats")))
    return render(request, "research/add.html", {
        "project": project, "choices": choices, "kind": kind, "query": query, "here": address(),
        "tabs": [(value == kind, label, address(kind=value, page=1)) for value, label in labels],
        "newer": address(page=number - 1) if number > 1 else None,
        "older": address(page=number + 1) if more else None,
    })


@page(*FORM)
def item_comment(request, project_id, item_id):
    project, entry = ResearchService.entry(user=request.user, project_id=project_id, item_id=item_id)
    context, status = {"project": project, "entry": entry}, 200
    form = CommentForm(initial={"comment": entry.item.comment})
    if request.method == "POST":
        form, status = CommentForm(request.POST), 400
        if form.is_valid():
            try:
                ResearchService.comment_item(user=request.user, project_id=project_id, item_id=item_id,
                                             revision=_revision(request), **form.cleaned_data)
            except Conflict:
                project, entry = ResearchService.entry(user=request.user, project_id=project_id, item_id=item_id)
                context, status = {"project": project, "entry": entry, "conflict": _changed_meanwhile()}, 409
            else:
                messages.success(request, _("Comment saved."))
                return redirect("research:project", project_id=project_id)
    return render(request, "research/comment.html", {**context, "form": form}, status=status)


EXPORTS = {"markdown": (export.as_markdown, "text/markdown", "md"), "json": (export.as_json, "application/json", "json")}


def _one_export(user, work):
    """Runs one export per person at a time. Without the cache there is no export."""
    key = f"vorneq:research-export:{user.pk}"
    try:
        free = cache.add(key, 1, timeout=60)
    except Exception as error:  # the cache backends raise different errors
        logger.error("research export guard unavailable: %s", type(error).__name__)
        return None
    if not free:
        return None
    try:
        return work()
    finally:
        cache.delete(key)


@page(*FORM)
def project_export(request, project_id):
    """POST because it costs work and records the reading; the file is never stored."""
    project = ResearchService.get(user=request.user, project_id=project_id)
    form, status = ExportForm(request.POST if request.method == "POST" else None), 200
    if request.method == "POST":
        status = 400
        if form.is_valid():
            write, content_type, ending = EXPORTS[form.cleaned_data["format"]]
            try:
                data = _one_export(request.user, lambda: write(export.collect(
                    user=request.user, project_id=project_id, texts=form.cleaned_data["texts"])))
            except export.TooLarge:
                form.add_error(None, _("This export would be too large. Leave out the texts or split the project."))
                status = 413
            else:
                if data is not None:
                    digest = hashlib.sha256(data).hexdigest()
                    response = HttpResponse(data, content_type=f"{content_type}; charset=utf-8")
                    response["Content-Disposition"] = (
                        f'attachment; filename="vorneq-research-{project.pk}-{digest[:12]}.{ending}"')
                    response["X-VORNEQ-Export-SHA256"] = digest
                    return response
                form.add_error(None, _("Another export is still running. Please try again in a moment."))
                status = 429
    return render(request, "research/export.html", {"project": project, "form": form}, status=status)


@page(*CHANGE)
def item_remove(request, project_id, item_id):
    _change(request, lambda **known: ResearchService.remove_item(project_id=project_id, item_id=item_id, **known),
            _("Removed from the project. The original is unchanged."))
    return redirect("research:project", project_id=project_id)
