from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import TaskForm
from .models import Task


def get_task_or_404(request, pk):
    """Every task lookup goes through here: other users' tasks are a 404."""
    return get_object_or_404(Task, pk=pk, owner=request.user)


@login_required
def task_list(request):
    status = "completed" if request.GET.get("status") == "completed" else "open"
    mine = Task.objects.filter(owner=request.user).select_related("contact")
    if status == "completed":
        tasks = mine.filter(completed_at__isnull=False).order_by("-completed_at", "-id")
    else:
        # Soonest due date first, so overdue tasks lead; undated tasks last.
        tasks = mine.filter(completed_at__isnull=True).order_by(F("due_date").asc(nulls_last=True), "id")
    return render(request, "tasks/list.html", {
        "tasks": tasks,
        "status": status,
        "open_count": mine.filter(completed_at__isnull=True).count(),
        "completed_count": mine.filter(completed_at__isnull=False).count(),
        "nav_active": "tasks",
    })


@login_required
def task_create(request):
    form = TaskForm(request.POST or None, owner=request.user)
    if request.method == "POST" and form.is_valid():
        form.save_for_owner()
        messages.success(request, "Task added")
        return redirect("tasks:list")
    return render(request, "tasks/form.html", {"form": form, "nav_active": "tasks"})


@login_required
def task_edit(request, pk):
    task = get_task_or_404(request, pk)
    form = TaskForm(request.POST or None, instance=task, owner=request.user)
    if request.method == "POST" and form.is_valid():
        form.save_for_owner()
        task.refresh_from_db(fields=["completed_at"])  # Return to the list the task is in now.
        messages.success(request, "Changes saved")
        return redirect(reverse("tasks:list") + ("?status=completed" if task.is_done else ""))
    return render(request, "tasks/form.html", {"form": form, "task": task, "nav_active": "tasks"})


@login_required
@require_POST
def task_done(request, pk):
    task = get_task_or_404(request, pk)
    if request.POST.get("done") == "0":
        task.reopen()
        messages.success(request, "Task reopened")
        return redirect(reverse("tasks:list") + "?status=completed")
    task.mark_done()
    messages.success(request, "Task done")
    return redirect("tasks:list")
