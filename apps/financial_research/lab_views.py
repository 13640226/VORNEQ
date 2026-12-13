"""Native Django integration exercisable only by the dedicated LAB URLconf."""
import logging
import subprocess

from django.http import Http404, HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect

from .lab_access import authorized_actor
from .lab_service import run_synthetic_fixture
from qualification.financial_research_core.contracts import VALID_SCENARIOS

logger = logging.getLogger(__name__)


@never_cache
@csrf_protect
def dashboard(request):
    actor = authorized_actor(request)
    if request.method not in ("GET", "POST"):
        return HttpResponseNotAllowed(("GET", "POST"))
    if request.GET:
        return HttpResponseBadRequest("Invalid laboratory request.")
    context = {"scenarios": VALID_SCENARIOS}
    if request.method == "POST":
        if (request.FILES or set(request.POST) - {"scenario", "csrfmiddlewaretoken"}
                or len(request.POST.getlist("scenario")) != 1
                or len(request.POST.getlist("csrfmiddlewaretoken")) > 1):
            return HttpResponseBadRequest("Invalid laboratory request.")
        scenario = request.POST["scenario"]
        if scenario not in VALID_SCENARIOS:
            return HttpResponseBadRequest("Invalid laboratory request.")
        try:
            result = run_synthetic_fixture(scenario)
        except (ValueError, OSError, subprocess.SubprocessError):
            logger.warning("financial research LAB fixture unavailable")
            return render(request, "financial_research/lab_dashboard.html",
                          {**context, "unavailable": True}, status=503)
        # Rebind after computation; do not reveal results after revocation.
        fresh = authorized_actor(request)
        if fresh.identity_id != actor.identity_id:
            raise Http404()
        context["run"] = result
    return render(request, "financial_research/lab_dashboard.html", context)
