import json
from datetime import date
from http.client import IncompleteRead
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth import get_user_model
from django.test import TestCase, SimpleTestCase, override_settings, Client
from django.test.utils import CaptureQueriesContext
from django.db import connection
from django.urls import reverse

from contacts.models import Contact
from tasks.models import Task

from .services import FollowUp, SummaryError, SummaryResult, summarize_notes

MISSING = object()

def response_bytes(sentences=None, follow_ups=MISSING):
    content = {"sentences": sentences or ["We discussed the role.", "The team values collaboration."]}
    if follow_ups is not MISSING:
        content["follow_ups"] = follow_ups
    return json.dumps({"choices": [{"finish_reason": "stop", "message": {
        "content": json.dumps(content)
    }}]}).encode()

VALID_FOLLOW_UPS = [
    {"title": "  Send thank-you note to Dana ", "due_date": "2026-12-12"},
    {"title": "Share portfolio link", "due_date": None},
]

@override_settings(OPENROUTER_API_KEY="test-key-only", OPENROUTER_MODEL="test-model-only")
class ServiceTests(SimpleTestCase):
    def call_with(self, raw):
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.return_value = raw
            result = summarize_notes("Invented notes")
            return result, call

    def test_success_and_server_request(self):
        summary, call = self.call_with(response_bytes())
        self.assertEqual(summary.text, "We discussed the role. The team values collaboration.")
        request = call.call_args.args[0]
        self.assertEqual(request.full_url, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key-only")
        body = json.loads(request.data)
        self.assertEqual(body["model"], "test-model-only")
        self.assertEqual(body["max_tokens"], 1000)
        self.assertEqual(body["messages"][-1]["content"], "Invented notes")
        self.assertEqual(call.call_args.kwargs["timeout"], 20)

    def test_three_sentences(self):
        summary, _ = self.call_with(response_bytes(["First fact.", "Second fact.", "Third fact."]))
        self.assertEqual(summary.text, "First fact. Second fact. Third fact.")

    def test_protocol_fragments_are_rejected_without_logging_content(self):
        fragments = [
            'The budget is undecided. assistant{ sentences : ["Extra text."]}',
            'The budget is undecided. {"sentences": ["Extra text."]}',
            "The budget is undecided. <|im_start|>assistant",
            "The budget is undecided. [INST]continue[/INST]",
            "The budget is undecided. #conversation_id private-id",
            "The budget is undecided. #message_id private-id",
            "The budget is undecided.\x81",
            "The budget is undecided. ```json",
        ]
        for fragment in fragments:
            with self.subTest(fragment=repr(fragment)), self.assertLogs("summaries.services", "WARNING") as logs:
                with self.assertRaises(SummaryError):
                    self.call_with(response_bytes(["We discussed the workshop.", fragment]))
            self.assertEqual(logs.output, [
                "WARNING:summaries.services:AI summary failed: category=sentence_protocol_fragment"])

    def test_normal_roles_quotes_and_multilingual_text_are_preserved(self):
        sentences = [
            'The assistant discussed user research with Dr. Lee and quoted "keep it simple".',
            "团队将在周五确认预算，预计为 $1,000.50。",
        ]
        summary, _ = self.call_with(response_bytes(sentences))
        self.assertEqual(summary.text, " ".join(sentences))

    def test_request_enforces_structured_summary_contract(self):
        _, call = self.call_with(response_bytes())
        body = json.loads(call.call_args.args[0].data)
        self.assertEqual(body["provider"], {"require_parameters": True})
        output = body["response_format"]
        self.assertEqual(output["type"], "json_schema")
        self.assertTrue(output["json_schema"]["strict"])
        schema = output["json_schema"]["schema"]
        self.assertEqual(schema["required"], ["sentences", "follow_ups"])
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["sentences"]["minItems"], 2)
        self.assertEqual(schema["properties"]["sentences"]["maxItems"], 3)
        self.assertEqual(schema["properties"]["sentences"]["items"],
                         {"type": "string", "minLength": 1, "maxLength": 1000})
        call.assert_called_once()

    def test_one_item_response_is_still_rejected_without_retry(self):
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.return_value = response_bytes(
                ["First sentence. Second sentence."])
            with self.assertRaises(SummaryError):
                summarize_notes("Invented notes")
            call.assert_called_once()

    def test_fenced_json_summary(self):
        for fence in ("```json", "```", "```JSON"):
            with self.subTest(fence=fence):
                data = json.loads(response_bytes())
                content = data["choices"][0]["message"]["content"]
                data["choices"][0]["message"]["content"] = f"  \n{fence}\n{content}\n```\n "
                summary, _ = self.call_with(json.dumps(data).encode())
                self.assertEqual(summary.text, "We discussed the role. The team values collaboration.")

    def test_fences_do_not_bypass_validation(self):
        valid = json.dumps({"sentences": ["First fact.", "Second fact."]})
        for content in (f"```json\n{valid}", f"Explanation\n```json\n{valid}\n```",
                        "```json\nnot json\n```", '```json\n{"sentences": ["Only one."]}\n```'):
            with self.subTest(content=content), self.assertRaises(SummaryError):
                data = json.loads(response_bytes())
                data["choices"][0]["message"]["content"] = content
                self.call_with(json.dumps(data).encode())

    def test_malformed_outputs(self):
        invalid = [b"not json", b"null", b"[]", b"{}", b'{"choices":[]}',
                   b'{"error":{"message":"secret upstream message"}}',
                   response_bytes(["Only one."]), response_bytes(["A.", "", "B."]),
                   response_bytes(["A.", 12]), b"x" * 65537]
        for raw in invalid:
            with self.subTest(raw=raw[:60]), self.assertRaises(SummaryError):
                self.call_with(raw)

    def test_truncated_and_non_text_outputs(self):
        for choice in [{"finish_reason": "length", "message": {"content": "{}"}},
                       {"finish_reason": "stop", "message": {"content": None}}]:
            with self.subTest(choice=choice), self.assertRaises(SummaryError):
                self.call_with(json.dumps({"choices": [choice]}).encode())

    def test_network_errors_are_sanitized(self):
        for error in [URLError("secret-key"), TimeoutError("private notes")]:
            with patch("summaries.services.urlopen", side_effect=error):
                with self.assertRaises(SummaryError) as caught:
                    summarize_notes("notes")
                self.assertNotIn("secret-key", str(caught.exception))
                self.assertNotIn("private notes", str(caught.exception))

    def test_http_errors_log_only_status_without_retry(self):
        for code in (401, 404, 429, 500, "private status"):
            error = HTTPError("https://example.invalid/private-key", code,
                              "private provider detail", {"X-Private": "secret"}, None)
            with self.subTest(code=code), patch("summaries.services.urlopen", side_effect=error) as call:
                with self.assertLogs("summaries.services", "WARNING") as logs:
                    with self.assertRaises(SummaryError) as caught:
                        summarize_notes("private notes")
                status = code if isinstance(code, int) else "unknown"
                self.assertEqual(logs.output, [
                    f"WARNING:summaries.services:AI summary failed: category=transport http_status={status}"])
                self.assertIsNone(logs.records[0].exc_info)
                self.assertNotIn("private", str(caught.exception))
                call.assert_called_once()

    def test_missing_configuration_never_calls_provider(self):
        for config in [{"OPENROUTER_API_KEY": ""}, {"OPENROUTER_MODEL": ""}]:
            with self.settings(**config), patch("summaries.services.urlopen") as call:
                with self.assertRaises(SummaryError):
                    summarize_notes("notes")
                call.assert_not_called()

    def test_diagnostics_log_only_safe_categories(self):
        cases = [
            (b"private response", "envelope_json"),
            (b'{}', "envelope_shape"),
            (b'{"error":{"message":"private provider detail"}}', "provider_error"),
            (b"x" * 65537, "response_too_large"),
            (response_bytes(["Only one private sentence."]), "sentence_count_1"),
        ]
        for content, category in [("private output", "summary_json"),
                                  ('{"private-key": "private value"}', "summary_shape"),
                                  (None, "content_shape")]:
            data = json.loads(response_bytes())
            data["choices"][0]["message"]["content"] = content
            cases.append((json.dumps(data).encode(), category))
        for reason, category in [("private provider reason", "finish_other")]:
            data = json.loads(response_bytes())
            data["choices"][0]["finish_reason"] = reason
            cases.append((json.dumps(data).encode(), category))
        for raw, category in cases:
            with self.subTest(category=category), self.assertLogs("summaries.services", "WARNING") as logs:
                with self.assertRaises(SummaryError):
                    self.call_with(raw)
            self.assertEqual(logs.output, [
                f"WARNING:summaries.services:AI summary failed: category={category}"])
            self.assertIsNone(logs.records[0].exc_info)

    def test_length_diagnostics_counts_and_json_syntax_without_accepting_output(self):
        for content, complete in [(' {"sentences": ["private text"]}', True),
                                  ('```JSON\n{"sentences": ["private text"]}\n```', True),
                                  ('```json\n{"sentences": ["private text\n```', False),
                                  ('{"sentences": ["private text', False),
                                  ("", False), (None, None)]:
            data = {"choices": [{"finish_reason": "length", "message": {"content": content}}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 1000,
                              "total_tokens": 1120, "completion_tokens_details": {"reasoning_tokens": 0}}}
            with self.subTest(content=content), patch("summaries.services.urlopen") as call:
                call.return_value.__enter__.return_value.read.return_value = json.dumps(data).encode()
                with self.assertLogs("summaries.services", "WARNING") as logs:
                    with self.assertRaises(SummaryError):
                        summarize_notes("private notes")
                chars = len(content) if isinstance(content, str) else None
                self.assertEqual(logs.output, [
                    "WARNING:summaries.services:AI summary diagnostics: finish=length "
                    f"prompt_tokens=120 completion_tokens=1000 total_tokens=1120 reasoning_tokens=0 "
                    f"content_chars={chars} json_complete={complete}",
                    "WARNING:summaries.services:AI summary failed: category=finish_length"])
                self.assertTrue(all(record.exc_info is None for record in logs.records))
                call.assert_called_once()

    def test_length_diagnostics_sanitize_missing_and_untrusted_metadata(self):
        for usage in [None, "private usage", {},
                      {"prompt_tokens": True, "completion_tokens": "private secret",
                       "total_tokens": -1, "completion_tokens_details": {"reasoning_tokens": 10000001}},
                      {"completion_tokens_details": "private detail"}]:
            data = {"choices": [{"finish_reason": "length", "message": "private message"}],
                    "usage": usage, "model": "private model", "provider": "private provider"}
            with self.subTest(usage=usage), self.assertLogs("summaries.services", "WARNING") as logs:
                with self.assertRaises(SummaryError):
                    self.call_with(json.dumps(data).encode())
            self.assertEqual(logs.output, [
                "WARNING:summaries.services:AI summary diagnostics: finish=length "
                "prompt_tokens=None completion_tokens=None total_tokens=None reasoning_tokens=None "
                "content_chars=None json_complete=None",
                "WARNING:summaries.services:AI summary failed: category=finish_length"])

    def test_transport_logs_never_include_exception_or_notes(self):
        with patch("summaries.services.urlopen", side_effect=URLError("private secret")):
            with self.assertLogs("summaries.services", "WARNING") as logs:
                with self.assertRaises(SummaryError):
                    summarize_notes("private notes")
        self.assertEqual(logs.output, [
            "WARNING:summaries.services:AI summary failed: category=transport"])
        self.assertIsNone(logs.records[0].exc_info)

    def test_sentence_diagnostics_distinguish_each_constraint(self):
        cases = [
            ("private text", "sentences_not_list"),
            (None, "sentences_not_list"),
            ([], "sentence_count_0"),
            (["A."] * 4, "sentence_count_4"),
            (["A.", {"private": "value"}], "sentence_not_text"),
            (["A.", " \n\t"], "sentence_empty"),
            (["A.", "x" * 1001], "sentence_too_long"),
        ]
        for sentences, category in cases:
            data = json.loads(response_bytes())
            data["choices"][0]["message"]["content"] = json.dumps({"sentences": sentences})
            with self.subTest(category=category), self.assertLogs("summaries.services", "WARNING") as logs:
                with self.assertRaises(SummaryError):
                    self.call_with(json.dumps(data).encode())
            self.assertEqual(logs.output, [
                f"WARNING:summaries.services:AI summary failed: category={category}"])
            self.assertIsNone(logs.records[0].exc_info)

@override_settings(SECURE_SSL_REDIRECT=False)
class SummaryPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("summary-tester", password="test-only-password")

    def setUp(self):
        self.url = reverse("summaries:create")
        self.client.force_login(self.user)

    def test_login_required_get_and_post(self):
        self.client.logout()
        with patch("summaries.services.urlopen") as call:
            for method in [self.client.get, self.client.post]:
                self.assertEqual(method(self.url).status_code, 302)
            call.assert_not_called()

    def test_page_and_navigation(self):
        response = self.client.get(self.url)
        self.assertContains(response, "Summarize with AI")
        self.assertContains(response, 'name="notes"')
        self.assertIn("no-store", response["Cache-Control"])

    def test_empty_and_whitespace_make_no_call(self):
        with patch("summaries.views.summarize_notes") as call:
            for notes in ["", " \n\t "]:
                response = self.client.post(self.url, {"notes": notes})
                self.assertContains(response, "Paste some notes first")
                self.assertContains(response, "is-invalid")
                self.assertContains(response, 'aria-invalid="true"')
                self.assertContains(response, 'id="id_notes-error"')
            call.assert_not_called()

    def test_long_notes_make_no_call(self):
        with patch("summaries.views.summarize_notes") as call:
            response = self.client.post(self.url, {"notes": "a" * 12001})
            self.assertTrue(response.context["form"].errors)
            call.assert_not_called()

    @override_settings(OPENROUTER_API_KEY="test-secret-key", OPENROUTER_MODEL="test-model-only")
    def test_success_no_database_writes_or_secrets(self):
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.return_value = response_bytes()
            with CaptureQueriesContext(connection) as queries:
                response = self.client.post(self.url, {"notes": "Invented meeting notes"})
        self.assertContains(response, "We discussed the role.")
        self.assertContains(response, "Invented meeting notes")
        html = response.content.decode()
        self.assertLess(html.index('id="summary-title"'), html.index('name="notes"'))
        self.assertContains(response, 'maxlength="12000"')
        self.assertNotContains(response, "test-secret-key")
        self.assertNotContains(response, "test-model-only")
        self.assertFalse(any(q["sql"].lstrip().upper().startswith(
            ("INSERT", "UPDATE", "DELETE")) for q in queries))

    @override_settings(OPENROUTER_API_KEY="test-secret-key", OPENROUTER_MODEL="test-model-only")
    def test_failure_and_malformed_keep_original_notes(self):
        notes = "  Original notes\n<script>alert(1)</script>  "
        for raw, error in [(None, URLError("upstream secret")), (b"{}", None)]:
            with patch("summaries.services.urlopen") as call:
                if error:
                    call.side_effect = error
                else:
                    call.return_value.__enter__.return_value.read.return_value = raw
                response = self.client.post(self.url, {"notes": notes})
            self.assertEqual(response.context["form"]["notes"].value(), notes)
            self.assertContains(response, "Your notes are still here")
            self.assertNotContains(response, "<script>alert(1)</script>")
            self.assertNotContains(response, "upstream secret")

    def test_output_is_escaped(self):
        with patch("summaries.views.summarize_notes", return_value=SummaryResult("<script>alert(1)</script>")):
            response = self.client.post(self.url, {"notes": "notes"})
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")

    @override_settings(OPENROUTER_API_KEY="test-secret-key", OPENROUTER_MODEL="test-model-only")
    def test_protocol_fragment_shows_error_and_preserves_notes(self):
        notes = "Fictional workshop notes."
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.return_value = response_bytes(
                ["We discussed the workshop.", 'assistant{ sentences: ["private fragment"]}'])
            response = self.client.post(self.url, {"notes": notes})
        self.assertContains(response, "Your notes are still here")
        self.assertEqual(response.context["form"]["notes"].value(), notes)
        self.assertNotContains(response, "private fragment")
        self.assertNotContains(response, 'id="summary-title"')
        call.assert_called_once()

    @override_settings(OPENROUTER_API_KEY="test-secret-key", OPENROUTER_MODEL="test-model-only")
    def test_interrupted_response_keeps_notes_without_500(self):
        notes = "  Original notes\n<script>alert(1)</script>  "
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.side_effect = IncompleteRead(
                b"private upstream response", 100)
            response = self.client.post(self.url, {"notes": notes})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"]["notes"].value(), notes)
        self.assertContains(response, "Your notes are still here")
        self.assertNotContains(response, "private upstream response")
        self.assertNotContains(response, "test-secret-key")
        self.assertNotContains(response, "<script>alert(1)</script>")

    def test_csrf_is_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        with patch("summaries.views.summarize_notes") as call:
            self.assertEqual(client.post(self.url, {"notes": "notes"}).status_code, 403)
            call.assert_not_called()


@override_settings(OPENROUTER_API_KEY="test-key-only", OPENROUTER_MODEL="test-model-only")
class FollowUpServiceTests(SimpleTestCase):
    def call_with(self, raw):
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.return_value = raw
            return summarize_notes("Invented notes")

    def test_valid_follow_ups_are_returned_with_the_summary(self):
        result = self.call_with(response_bytes(follow_ups=VALID_FOLLOW_UPS))
        self.assertEqual(result.text, "We discussed the role. The team values collaboration.")
        self.assertEqual(result.follow_ups, (
            FollowUp("Send thank-you note to Dana", date(2026, 12, 12)),
            FollowUp("Share portfolio link", None),
        ))

    def test_three_follow_ups_and_missing_due_date_are_allowed(self):
        items = [{"title": "A"}, {"title": "B", "due_date": None}, {"title": "C", "due_date": "2027-01-04"}]
        result = self.call_with(response_bytes(follow_ups=items))
        self.assertEqual([f.title for f in result.follow_ups], ["A", "B", "C"])

    def test_empty_or_missing_follow_ups_mean_none(self):
        for raw in (response_bytes(follow_ups=[]), response_bytes(), response_bytes(follow_ups=None)):
            with self.subTest(raw=raw[:80]):
                result = self.call_with(raw)
                self.assertEqual(result.follow_ups, ())
                self.assertTrue(result.text)

    def test_schema_extends_the_same_strict_request(self):
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.return_value = response_bytes(follow_ups=[])
            summarize_notes("Invented notes")
        call.assert_called_once()
        body = json.loads(call.call_args.args[0].data)
        schema = body["response_format"]["json_schema"]["schema"]["properties"]["follow_ups"]
        self.assertEqual(schema["maxItems"], 3)
        item = schema["items"]
        self.assertFalse(item["additionalProperties"])
        self.assertEqual(item["required"], ["title", "due_date"])
        self.assertEqual(item["properties"]["title"]["maxLength"], Task._meta.get_field("title").max_length)
        self.assertEqual(item["properties"]["due_date"]["type"], ["string", "null"])

    def test_malformed_follow_ups_drop_all_but_keep_the_summary(self):
        good = {"title": "Send private thank-you", "due_date": None}
        cases = [
            ("private text", "not_list"),
            ({"title": "private"}, "not_list"),
            ([good] * 4, "too_many"),
            ([good, "private item"], "item_shape"),
            ([good, {"title": "private", "due_date": None, "notes": "x"}], "item_shape"),
            ([good, {"due_date": "2026-12-12"}], "title_empty"),
            ([good, {"title": " \n ", "due_date": None}], "title_empty"),
            ([good, {"title": 12, "due_date": None}], "title_empty"),
            ([good, {"title": "x" * 201, "due_date": None}], "title_too_long"),
            ([good, {"title": "private <|im_start|>assistant", "due_date": None}], "title_protocol_fragment"),
            ([good, {"title": "Call", "due_date": "2026-02-30"}], "due_date_invalid"),
            ([good, {"title": "Call", "due_date": "next Friday"}], "due_date_invalid"),
            ([good, {"title": "Call", "due_date": "2026-1-5"}], "due_date_invalid"),
            ([good, {"title": "Call", "due_date": 20261201}], "due_date_invalid"),
        ]
        for follow_ups, category in cases:
            with self.subTest(category=category), self.assertLogs("summaries.services", "WARNING") as logs:
                result = self.call_with(response_bytes(follow_ups=follow_ups))
            self.assertEqual(result.text, "We discussed the role. The team values collaboration.")
            self.assertEqual(result.follow_ups, ())
            self.assertEqual(logs.output, [
                f"WARNING:summaries.services:AI follow-ups dropped: category={category}"])

    def test_invalid_summary_still_fails_even_with_valid_follow_ups(self):
        with self.assertRaises(SummaryError):
            self.call_with(response_bytes(["Only one."], follow_ups=VALID_FOLLOW_UPS))


@override_settings(SECURE_SSL_REDIRECT=False)
class FollowUpPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("follow-up-tester", password="test-only-password")
        cls.other = get_user_model().objects.create_user("follow-up-other", password="test-only-password")

    def setUp(self):
        self.url = reverse("summaries:create")
        self.accept_url = reverse("summaries:accept_follow_up")
        self.client.force_login(self.user)

    @override_settings(OPENROUTER_API_KEY="test-secret-key", OPENROUTER_MODEL="test-model-only")
    def post_notes(self, raw):
        with patch("summaries.services.urlopen") as call:
            call.return_value.__enter__.return_value.read.return_value = raw
            with CaptureQueriesContext(connection) as queries:
                response = self.client.post(self.url, {"notes": "Invented meeting notes"})
        self.assertFalse(any(q["sql"].lstrip().upper().startswith(
            ("INSERT", "UPDATE", "DELETE")) for q in queries))
        return response

    def test_valid_suggestions_render_as_accept_forms_without_creating_tasks(self):
        response = self.post_notes(response_bytes(follow_ups=VALID_FOLLOW_UPS))
        self.assertContains(response, "We discussed the role.")
        self.assertContains(response, 'id="follow-ups-title"')
        self.assertContains(response, f'action="{self.accept_url}"', count=2)
        self.assertContains(response, 'name="title" value="Send thank-you note to Dana"')
        self.assertContains(response, 'name="due_date" value="2026-12-12"')
        self.assertContains(response, 'name="due_date" value=""')
        self.assertContains(response, 'data-ignore-suggestion', count=2)
        self.assertEqual(Task.objects.count(), 0)

    def test_malformed_suggestions_show_summary_only(self):
        response = self.post_notes(response_bytes(follow_ups=[{"title": "Call", "due_date": "soon"}]))
        self.assertContains(response, 'id="summary-title"')
        self.assertContains(response, "We discussed the role.")
        self.assertNotContains(response, 'id="follow-ups-title"')
        self.assertNotContains(response, self.accept_url)
        self.assertEqual(Task.objects.count(), 0)

    def test_suggestion_titles_are_escaped(self):
        result = SummaryResult("Summary.", (FollowUp('<script>alert(1)</script>"'),))
        with patch("summaries.views.summarize_notes", return_value=result):
            response = self.client.post(self.url, {"notes": "notes"})
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, 'value="&lt;script&gt;alert(1)&lt;/script&gt;&quot;"')

    def test_ignoring_a_suggestion_creates_no_task(self):
        response = self.post_notes(response_bytes(follow_ups=VALID_FOLLOW_UPS))
        html = response.content.decode()
        # Ignore is a plain client-side button, never a form submission.
        self.assertIn('<button type="button" class="btn btn-text js-only" data-ignore-suggestion', html)
        self.client.get(self.url)
        self.assertEqual(Task.objects.count(), 0)

    def test_accepting_a_suggestion_creates_one_owned_task(self):
        response = self.client.post(self.accept_url, {"title": "Send thank-you note", "due_date": "2026-12-12"})
        self.assertRedirects(response, reverse("tasks:list"))
        task = Task.objects.get()
        self.assertEqual((task.owner, task.title, task.due_date, task.contact),
                         (self.user, "Send thank-you note", date(2026, 12, 12), None))
        self.assertIsNone(task.completed_at)
        self.assertContains(self.client.get(reverse("tasks:list")), "Send thank-you note")

    def test_accepting_with_htmx_swaps_in_confirmation(self):
        response = self.client.post(self.accept_url, {"title": "Share portfolio", "due_date": ""},
                                    headers={"HX-Request": "true"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response["HX-Trigger"]), {"toast": "Task added"})
        self.assertContains(response, "Added to")
        self.assertContains(response, reverse("tasks:list"))
        self.assertEqual(Task.objects.filter(owner=self.user, title="Share portfolio", due_date=None).count(), 1)

    def test_invalid_or_tampered_suggestions_create_no_task(self):
        contact = Contact.objects.create(owner=self.other, name="Not yours")
        for data in [{"title": "", "due_date": ""}, {"title": "x" * 201, "due_date": ""},
                     {"title": "Call", "due_date": "2026-02-30"},
                     {"title": "Call", "due_date": "", "contact": contact.pk}]:
            with self.subTest(data=data):
                response = self.client.post(self.accept_url, data)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)
                htmx = self.client.post(self.accept_url, data, headers={"HX-Request": "true"})
                self.assertEqual(htmx.status_code, 422)
        self.assertEqual(Task.objects.count(), 0)

    def test_accept_requires_login_post_and_csrf(self):
        data = {"title": "Call", "due_date": ""}
        self.assertEqual(self.client.get(self.accept_url).status_code, 405)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(self.accept_url, data).status_code, 403)
        self.client.logout()
        response = self.client.post(self.accept_url, data)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login/", response["Location"])
        self.assertEqual(Task.objects.count(), 0)

    def test_accepted_task_is_invisible_to_other_users(self):
        self.client.post(self.accept_url, {"title": "Private follow-up", "due_date": ""})
        other = Client()
        other.force_login(self.other)
        self.assertNotContains(other.get(reverse("tasks:list")), "Private follow-up")
        task = Task.objects.get()
        self.assertEqual(other.get(reverse("tasks:edit", args=[task.pk])).status_code, 404)
