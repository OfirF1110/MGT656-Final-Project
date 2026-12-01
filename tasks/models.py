from django.conf import settings
from django.db import models
from django.utils import timezone


class Task(models.Model):
    """A follow-up the user promised after a networking conversation (#38)."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=200)
    due_date = models.DateField(null=True, blank=True)
    contact = models.ForeignKey(
        "contacts.Contact", null=True, blank=True, on_delete=models.SET_NULL, related_name="tasks",
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "completed_at"], name="task_owner_completed_idx")]

    def __str__(self):
        return self.title

    @property
    def is_done(self):
        return self.completed_at is not None

    def is_overdue(self, today=None):
        """Open and due before today. Due today is not overdue; done tasks never are."""
        if self.is_done or self.due_date is None:
            return False
        return self.due_date < (today or timezone.localdate())

    def mark_done(self):
        self.completed_at = timezone.now()
        self.save(update_fields=["completed_at", "updated_at"])

    def reopen(self):
        self.completed_at = None
        self.save(update_fields=["completed_at", "updated_at"])
