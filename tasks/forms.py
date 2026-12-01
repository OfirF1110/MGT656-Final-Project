from django import forms

from contacts.models import Contact

from .models import Task


class TaskForm(forms.ModelForm):
    title = forms.CharField(max_length=200, error_messages={"required": "Enter a task"})
    due_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        error_messages={"invalid": "Enter a date, like 2026-12-08"},
    )
    contact = forms.ModelChoiceField(queryset=Contact.objects.none(), required=False, empty_label="No contact")

    class Meta:
        model = Task
        fields = ["title", "due_date", "contact"]

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        # Only the user's own contacts can be linked.
        self.fields["contact"].queryset = Contact.objects.filter(owner=owner).order_by("name")
        self.fields["title"].widget.attrs["autocomplete"] = "off"

    def save_for_owner(self):
        task = super().save(commit=False)
        if task.pk is None:
            task.owner = self.owner
            task.save()
        else:
            # Write only what the form edits. A full save would also write this request's
            # copy of completed_at and undo a mark-done or reopen made in the meantime.
            task.save(update_fields=[*self._meta.fields, "updated_at"])
        return task
