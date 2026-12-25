import mimetypes

from allauth.core import ratelimit
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from apps.core.account_deletion import GRACE_DAYS, DeletionBlocked, blocked_reason, request_deletion

from .forms import ProfileEditForm
from .models import UserProfile


@login_required
def profile_edit(request):
    form = ProfileEditForm(
        request.POST or None,
        request.FILES or None,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Your profile was updated."))
        return redirect("profile")

    return render(
        request,
        "profile/edit.html",
        {"form": form, "profile_user": request.user, "user_profile": form.profile},
    )


@login_required
def profile_avatar(request):
    profile = UserProfile.objects.filter(user=request.user).first()
    if not profile or not profile.avatar:
        raise Http404("Avatar not found.")

    try:
        handle = profile.avatar.storage.open(profile.avatar.name, "rb")
    except OSError as exc:
        raise Http404("Avatar not found.") from exc

    content_type = mimetypes.guess_type(profile.avatar.name)[0] or "application/octet-stream"
    response = FileResponse(handle, content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@sensitive_post_parameters("confirmation")
@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def account_delete(request):
    """ACCOUNT-01: the account holder closes the own account after a fresh confirmation."""
    if not settings.VORNEQ_ACCOUNT_DELETION_ENABLED:
        raise Http404
    user, error, status = request.user, "", 200
    by_password = user.has_usable_password()
    blocked = blocked_reason(user)
    if request.method == "POST" and not blocked:
        given = request.POST.get("confirmation", "")
        if not ratelimit.consume(request, action="reauthenticate", user=user):
            error, status = _("Too many attempts. Please wait a few minutes."), 429
        elif not (user.check_password(given) if by_password else given.strip() == user.get_username()):
            error = _("This password is not correct.") if by_password else _("This is not your username.")
        else:
            try:
                due_at = request_deletion(user)
            except DeletionBlocked as exc:
                blocked = exc.reason
            else:
                logout(request)
                return render(request, "profile/deleted.html", {"due_at": due_at})
    return render(request, "profile/delete.html", {
        "blocked": blocked, "by_password": by_password, "error": error, "grace_days": GRACE_DAYS,
    }, status=status)
