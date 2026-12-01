from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from contacts.models import Contact

from . import views
from .forms import TaskForm
from .models import Task

TODAY = date(2026, 12, 1)


def make_user(username):
    return get_user_model().objects.create_user(username, password="Tasks-Test-Pass-731!")


def logged_in(user):
    client = Client()
    client.force_login(user)
    return client


def make_task(owner, title="Send thank-you note", due=None, **extra):
    return Task.objects.create(owner=owner, title=title, due_date=due, **extra)


@patch("django.utils.timezone.localdate", return_value=TODAY)
class OverdueFlagTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")

    def test_due_before_today_is_overdue(self, _):
        self.assertTrue(make_task(self.user, due=TODAY - timedelta(days=1)).is_overdue())

    def test_due_today_is_not_overdue(self, _):
        self.assertFalse(make_task(self.user, due=TODAY).is_overdue())

    def test_future_and_undated_are_not_overdue(self, _):
        self.assertFalse(make_task(self.user, due=TODAY + timedelta(days=3)).is_overdue())
        self.assertFalse(make_task(self.user, due=None).is_overdue())

    def test_done_task_is_never_overdue(self, _):
        task = make_task(self.user, due=TODAY - timedelta(days=5))
        task.mark_done()
        self.assertFalse(task.is_overdue())


@patch("django.utils.timezone.localdate", return_value=TODAY)
class SortOrderTests(TestCase):
    def test_overdue_first_then_soonest_then_undated(self, _):
        user = make_user("alice")
        undated = make_task(user, "undated")
        later = make_task(user, "later", TODAY + timedelta(days=9))
        soon = make_task(user, "soon", TODAY + timedelta(days=1))
        today = make_task(user, "today", TODAY)
        overdue_old = make_task(user, "overdue old", TODAY - timedelta(days=10))
        overdue_new = make_task(user, "overdue new", TODAY - timedelta(days=1))
        response = logged_in(user).get(reverse("tasks:list"))
        self.assertEqual(
            list(response.context["tasks"]),
            [overdue_old, overdue_new, today, soon, later, undated],
        )

    def test_undated_tasks_keep_creation_order(self, _):
        user = make_user("alice")
        first = make_task(user, "first")
        second = make_task(user, "second")
        response = logged_in(user).get(reverse("tasks:list"))
        self.assertEqual(list(response.context["tasks"]), [first, second])


@patch("django.utils.timezone.localdate", return_value=TODAY)
class ListPageTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")
        self.client = logged_in(self.user)

    def test_login_required(self, _):
        response = Client().get(reverse("tasks:list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])

    def test_overdue_task_is_visibly_marked(self, _):
        make_task(self.user, "Late one", TODAY - timedelta(days=2))
        make_task(self.user, "On time", TODAY + timedelta(days=2))
        html = self.client.get(reverse("tasks:list")).content.decode()
        self.assertEqual(html.count("task-overdue"), 1)
        self.assertIn("Overdue", html)

    def test_open_list_hides_done_tasks(self, _):
        make_task(self.user, "Open one")
        done = make_task(self.user, "Finished one")
        done.mark_done()
        html = self.client.get(reverse("tasks:list")).content.decode()
        self.assertIn("Open one", html)
        self.assertNotIn("Finished one", html)

    def test_completed_filter_shows_only_done_tasks(self, _):
        make_task(self.user, "Open one")
        done = make_task(self.user, "Finished one")
        done.mark_done()
        response = self.client.get(reverse("tasks:list") + "?status=completed")
        html = response.content.decode()
        self.assertIn("Finished one", html)
        self.assertNotIn("Open one", html)
        self.assertEqual(response.context["status"], "completed")

    def test_completed_filter_never_flags_overdue(self, _):
        done = make_task(self.user, "Finished late", TODAY - timedelta(days=3))
        done.mark_done()
        html = self.client.get(reverse("tasks:list") + "?status=completed").content.decode()
        self.assertNotIn("task-overdue", html)

    def test_unknown_status_falls_back_to_open(self, _):
        make_task(self.user, "Open one")
        response = self.client.get(reverse("tasks:list") + "?status=bogus")
        self.assertEqual(response.context["status"], "open")
        self.assertContains(response, "Open one")

    def test_empty_states_invite_the_next_action(self, _):
        self.assertContains(self.client.get(reverse("tasks:list")), "Add your first task")
        self.assertContains(self.client.get(reverse("tasks:list") + "?status=completed"), "No completed tasks yet")

    def test_other_users_tasks_are_not_listed(self, _):
        make_task(make_user("bob"), "Bob secret task")
        self.assertNotContains(self.client.get(reverse("tasks:list")), "Bob secret task")


@patch("django.utils.timezone.localdate", return_value=TODAY)
class CreateTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")
        self.client = logged_in(self.user)
        self.url = reverse("tasks:create")

    def test_login_required(self, _):
        self.assertEqual(Client().get(self.url).status_code, 302)
        self.assertEqual(Client().post(self.url, {"title": "x"}).status_code, 302)
        self.assertEqual(Task.objects.count(), 0)

    def test_title_only(self, _):
        response = self.client.post(self.url, {"title": "  Email Amy  "})
        self.assertRedirects(response, reverse("tasks:list"))
        task = Task.objects.get()
        self.assertEqual((task.owner, task.title, task.due_date, task.contact), (self.user, "Email Amy", None, None))

    def test_with_due_date_and_contact(self, _):
        amy = Contact.objects.create(owner=self.user, name="Amy Chen")
        self.client.post(self.url, {"title": "Email Amy", "due_date": "2026-12-08", "contact": amy.pk})
        task = Task.objects.get()
        self.assertEqual(task.due_date, date(2026, 12, 8))
        self.assertEqual(task.contact, amy)

    def test_toast_after_adding(self, _):
        response = self.client.post(self.url, {"title": "Email Amy"}, follow=True)
        self.assertContains(response, "Task added")

    def test_title_is_required(self, _):
        response = self.client.post(self.url, {"title": "   "})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a task")
        self.assertEqual(Task.objects.count(), 0)

    def test_title_length_is_limited(self, _):
        response = self.client.post(self.url, {"title": "x" * 201})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Task.objects.count(), 0)

    def test_bad_date_is_rejected(self, _):
        response = self.client.post(self.url, {"title": "Email Amy", "due_date": "soon"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter a date")
        self.assertEqual(Task.objects.count(), 0)

    def test_cannot_link_another_users_contact(self, _):
        bobs = Contact.objects.create(owner=make_user("bob"), name="Bob contact")
        response = self.client.post(self.url, {"title": "Email", "contact": bobs.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Task.objects.count(), 0)

    def test_contact_choices_only_list_my_contacts(self, _):
        Contact.objects.create(owner=self.user, name="Amy Chen")
        Contact.objects.create(owner=make_user("bob"), name="Bob contact")
        html = self.client.get(self.url).content.decode()
        self.assertIn("Amy Chen", html)
        self.assertNotIn("Bob contact", html)


class EditTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")
        self.client = logged_in(self.user)
        self.task = make_task(self.user, "Old title", date(2026, 12, 5))
        self.url = reverse("tasks:edit", args=[self.task.pk])

    def test_form_is_prefilled(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Old title")
        self.assertContains(response, "2026-12-05")

    def test_edit_title_and_due_date(self):
        response = self.client.post(self.url, {"title": "New title", "due_date": "2026-12-20"})
        self.assertRedirects(response, reverse("tasks:list"))
        self.task.refresh_from_db()
        self.assertEqual((self.task.title, self.task.due_date), ("New title", date(2026, 12, 20)))

    def test_clearing_the_date_is_allowed(self):
        self.client.post(self.url, {"title": "Old title", "due_date": ""})
        self.task.refresh_from_db()
        self.assertIsNone(self.task.due_date)

    def test_edit_does_not_change_owner_or_done_state(self):
        self.task.mark_done()
        self.client.post(self.url, {"title": "New title"})
        self.task.refresh_from_db()
        self.assertEqual(self.task.owner, self.user)
        self.assertTrue(self.task.is_done)

    def test_invalid_edit_keeps_old_values(self):
        response = self.client.post(self.url, {"title": ""})
        self.assertEqual(response.status_code, 200)
        self.task.refresh_from_db()
        self.assertEqual(self.task.title, "Old title")


class MarkDoneTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")
        self.client = logged_in(self.user)
        self.task = make_task(self.user, "Send note")
        self.url = reverse("tasks:done", args=[self.task.pk])

    def test_marking_done_moves_task_to_completed(self):
        response = self.client.post(self.url, {"done": "1"})
        self.assertRedirects(response, reverse("tasks:list"))
        self.task.refresh_from_db()
        self.assertTrue(self.task.is_done)
        self.assertIsNotNone(self.task.completed_at)
        self.assertNotIn(self.task, self.client.get(reverse("tasks:list")).context["tasks"])
        completed = self.client.get(reverse("tasks:list") + "?status=completed").context["tasks"]
        self.assertIn(self.task, completed)

    def test_toast_after_marking_done(self):
        self.assertContains(self.client.post(self.url, {"done": "1"}, follow=True), "Task done")

    def test_reopening_returns_task_to_open_list(self):
        self.task.mark_done()
        response = self.client.post(self.url, {"done": "0"})
        self.assertRedirects(response, reverse("tasks:list") + "?status=completed")
        self.task.refresh_from_db()
        self.assertFalse(self.task.is_done)
        self.assertIsNone(self.task.completed_at)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.task.refresh_from_db()
        self.assertFalse(self.task.is_done)

    def test_login_required(self):
        self.assertEqual(Client().post(self.url, {"done": "1"}).status_code, 302)
        self.task.refresh_from_db()
        self.assertFalse(self.task.is_done)

    def test_completed_list_shows_newest_first(self):
        older = make_task(self.user, "older")
        older.mark_done()
        self.task.mark_done()
        completed = self.client.get(reverse("tasks:list") + "?status=completed").context["tasks"]
        self.assertEqual(list(completed), [self.task, older])


class ConcurrentEditTests(TestCase):
    """Editing saves only the fields on the form, so it can't undo a mark-done or reopen
    that happened after the edit loaded the task (review on #44)."""

    def setUp(self):
        self.user = make_user("alice")
        self.task = make_task(self.user, "Old title", date(2026, 12, 5))

    def edit_stale_copy(self, stale):
        form = TaskForm({"title": "New title", "due_date": "2026-12-20"}, instance=stale, owner=self.user)
        self.assertTrue(form.is_valid(), form.errors)
        form.save_for_owner()

    def test_mark_done_after_edit_loads_is_kept(self):
        stale = Task.objects.get(pk=self.task.pk)
        Task.objects.get(pk=self.task.pk).mark_done()
        self.edit_stale_copy(stale)
        self.task.refresh_from_db()
        self.assertTrue(self.task.is_done)
        self.assertEqual((self.task.title, self.task.due_date), ("New title", date(2026, 12, 20)))

    def test_reopen_after_edit_loads_is_kept(self):
        self.task.mark_done()
        stale = Task.objects.get(pk=self.task.pk)
        Task.objects.get(pk=self.task.pk).reopen()
        self.edit_stale_copy(stale)
        self.task.refresh_from_db()
        self.assertFalse(self.task.is_done)
        self.assertEqual(self.task.title, "New title")

    def test_edit_view_keeps_a_concurrent_mark_done(self):
        real_lookup = views.get_task_or_404

        def lookup_then_mark_done_elsewhere(request, pk):
            task = real_lookup(request, pk)
            Task.objects.filter(pk=pk).update(completed_at=timezone.now())
            return task

        with patch("tasks.views.get_task_or_404", side_effect=lookup_then_mark_done_elsewhere):
            response = logged_in(self.user).post(
                reverse("tasks:edit", args=[self.task.pk]), {"title": "New title", "due_date": "2026-12-20"},
            )
        # The task is done now, so the edit returns to the Completed list.
        self.assertRedirects(response, reverse("tasks:list") + "?status=completed")
        self.task.refresh_from_db()
        self.assertTrue(self.task.is_done)
        self.assertEqual(self.task.title, "New title")

    def test_creating_still_saves_a_new_open_task(self):
        form = TaskForm({"title": "Fresh"}, owner=self.user)
        self.assertTrue(form.is_valid(), form.errors)
        task = form.save_for_owner()
        self.assertEqual((task.owner, task.is_done), (self.user, False))
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())


class PrivacyTests(TestCase):
    """Another user's task is a 404 on every URL, never a 403 and never a change."""

    def setUp(self):
        self.alice = make_user("alice")
        self.bob_task = make_task(make_user("bob"), "Bob task", date(2026, 12, 5))
        self.client = logged_in(self.alice)

    def test_edit_page_is_404(self):
        self.assertEqual(self.client.get(reverse("tasks:edit", args=[self.bob_task.pk])).status_code, 404)

    def test_edit_post_is_404_and_changes_nothing(self):
        response = self.client.post(reverse("tasks:edit", args=[self.bob_task.pk]), {"title": "Hacked"})
        self.assertEqual(response.status_code, 404)
        self.bob_task.refresh_from_db()
        self.assertEqual(self.bob_task.title, "Bob task")

    def test_mark_done_is_404_and_changes_nothing(self):
        response = self.client.post(reverse("tasks:done", args=[self.bob_task.pk]), {"done": "1"})
        self.assertEqual(response.status_code, 404)
        self.bob_task.refresh_from_db()
        self.assertFalse(self.bob_task.is_done)

    def test_missing_task_is_also_404(self):
        self.assertEqual(self.client.get(reverse("tasks:edit", args=[99999])).status_code, 404)


class ContactDeletionTests(TestCase):
    def test_deleting_a_contact_keeps_the_task(self):
        user = make_user("alice")
        amy = Contact.objects.create(owner=user, name="Amy Chen")
        task = make_task(user, "Email Amy", contact=amy)
        amy.delete()
        task.refresh_from_db()
        self.assertIsNone(task.contact)


class NavTests(TestCase):
    def test_tasks_link_in_sidebar_and_tab_bar(self):
        user = make_user("alice")
        html = logged_in(user).get(reverse("tasks:list")).content.decode()
        self.assertGreaterEqual(html.count('href="' + reverse("tasks:list") + '"'), 2)
