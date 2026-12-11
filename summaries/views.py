import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from contacts.views import is_htmx
from tasks.forms import TaskForm

from .forms import NotesForm
from .services import SummaryError, summarize_notes

@sensitive_post_parameters("notes")
@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def summarize(request):
    form = NotesForm(request.POST if request.method == "POST" else None)
    result = None
    error = ""
    if request.method == "POST" and form.is_valid():
        try:
            result = summarize_notes(form.cleaned_data["notes"])
        except SummaryError as exc:
            error = str(exc)
    return render(request, "summaries/form.html", {
        "form": form,
        "summary": result.text if result else "",
        "follow_ups": result.follow_ups if result else (),
        "error": error,
        "nav_active": "summaries",
    })

@sensitive_post_parameters("title")
@login_required
@never_cache
@require_POST
def accept_follow_up(request):
    """Turn one suggestion the user clicked into one task.

    Nothing about the summary is stored, so the suggestion arrives in the POST and is
    re-validated with the normal task form, owned by the current user.
    """
    form = TaskForm(request.POST, owner=request.user)
    if not form.is_valid():
        if is_htmx(request):
            # htmx leaves the suggestion in place and app.js shows an error toast.
            return HttpResponse("Check the task and try again.", status=422)
        return render(request, "tasks/form.html", {"form": form, "nav_active": "tasks"})
    task = form.save_for_owner()
    if is_htmx(request):
        response = render(request, "summaries/_follow_up_added.html", {"task": task})
        response["HX-Trigger"] = json.dumps({"toast": "Task added"})
        return response
    messages.success(request, "Task added")
    return redirect("tasks:list")
