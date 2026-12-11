# Technical challenges and testing strategy

## Project and deployed stack

**OfferChat** helps students and job seekers manage networking contacts, summarize meeting notes, and track follow-ups. It uses Django 5.2, Python 3.12, server-rendered HTML with Bootstrap and htmx, and server-side OpenRouter calls. Render hosts [staging](https://offerchat-staging.onrender.com) and [production](https://offerchat-production.onrender.com); each has its own Neon PostgreSQL database. Configuration comes from environment variables. Local development and CI use SQLite with `DEBUG=true` and no `DATABASE_URL`.

This is the **Sprint 4** version of the document. Each item below states its status. Only items marked **Done** count as finished and live on production. Status was last checked on **December 10, 2026 (ET)**. All Sprint 4 feature PRs (#53, #55, #56) are merged to `main`, and the [staging release checks passed](https://github.com/OfirF1110/MGT656-Final-Project/issues/50#issuecomment-7609537255) for continuous deployment, AI follow-ups and error tracking. Production verification is still pending in release check [#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50).

| # | Item | Sprint 4 status (Dec 10) |
|---|---|---|
| 1 | Continuous integration: tests and linting | **Done.** Merged in PR #43 and required on `main`. CI on `main` runs Ruff and 209 tests. |
| 2 | Structured AI output that drives app behavior | **Summary done** (PRs #33, #34). Follow-up suggestions that become tasks ([#41](https://github.com/OfirF1110/MGT656-Final-Project/issues/41), [PR #55](https://github.com/OfirF1110/MGT656-Final-Project/pull/55)) are **merged and verified on staging**. Production check pending in #50. |
| 3 | Health check and error tracking | **Health check done** (PR #7). Error tracking ([#42](https://github.com/OfirF1110/MGT656-Final-Project/issues/42), [PR #56](https://github.com/OfirF1110/MGT656-Final-Project/pull/56)) is **merged and verified on staging**. Production check pending in #50. |
| 4 | Continuous deployment | **Merged and verified on staging** ([#37](https://github.com/OfirF1110/MGT656-Final-Project/issues/37), [PR #53](https://github.com/OfirF1110/MGT656-Final-Project/pull/53)). Render auto-deployed `5225472` after CI passed. The manual production promotion is pending in #50. |

Change an item to **Done** only after #50 confirms it on production.

## 1. Continuous integration: tests and linting

**Done. Started in Sprint 3: [#36](https://github.com/OfirF1110/MGT656-Final-Project/issues/36), [PR #43](https://github.com/OfirF1110/MGT656-Final-Project/pull/43).** GitHub Actions runs Ruff and the complete Django suite on every pull request and push to `main`. It uses Python 3.12, SQLite, a test-only signing value, and no deployment or OpenRouter credentials.

- **Files:** `.github/workflows/ci.yml`, `requirements.txt`, the app test files below, and the README's Continuous Integration section, all on `main`. Ruff is pinned to 0.14.14 in the workflow.
- **Evidence:** PR #43 was reviewed and merged as `8bd6f4e`. [The initial PR run](https://github.com/OfirF1110/MGT656-Final-Project/actions/runs/46567785001) passed Ruff and all 137 tests; [the post-merge run on main](https://github.com/OfirF1110/MGT656-Final-Project/actions/runs/46707023018) also passed. After the Sprint 4 merges, [the run on `main` at `5225472`](https://github.com/OfirF1110/MGT656-Final-Project/actions/runs/48684401540) passed Ruff and all 209 tests.
- **See it working:** open a PR's **Checks** tab, then **Tests and lint**. A failed lint or test step produces a failed check; fix the reported issue on the same branch and rerun. Repository administrators can inspect **Settings > Branches > main** to confirm the required check and its GitHub Actions source.
- **Merge protection enabled for everyone:** the saved branch rule for `main` requires **Tests and lint**, with results accepted from GitHub Actions. Missing or failing results block merging for everyone, including administrators. **Do not allow bypassing the above settings** is enabled; the branch API reports required-check enforcement as `everyone`. Administrator bypass is disabled. This checkpoint verifies the saved configuration, not a deliberately failing test PR.

## 2. Structured AI output that drives app behavior

**Started — [PR #33](https://github.com/OfirF1110/MGT656-Final-Project/pull/33) and [PR #34](https://github.com/OfirF1110/MGT656-Final-Project/pull/34), both merged for [#24](https://github.com/OfirF1110/MGT656-Final-Project/issues/24).** The server requests a strict JSON schema with a `sentences` array, then independently validates the response before displaying a summary. It requires two or three nonempty strings, limits their length, rejects protocol artifacts and incomplete responses, and preserves the submitted notes when an error occurs.

- **Files:** `summaries/services.py` (provider request, validation, sanitized diagnostics), `summaries/forms.py`, `summaries/views.py`, `summaries/urls.py`, `templates/summaries/form.html`, and `summaries/tests.py`.
- **See it working:** log in on staging, open `/summaries/`, and submit invented meeting notes. A valid response displays a short summary; empty notes show validation without calling the model. Run `python manage.py test summaries` for deterministic malformed-output, timeout, truncated-output, escaping, and notes-preservation cases. Live calls require private server configuration for OpenRouter.
- **Current boundary:** notes and summaries are not saved. A task is created only when the user accepts a follow-up suggestion (below). Occasional model output truncation remains a known failure handled with a safe error. Diagnostics record categories and bounded counts, not notes, summaries, or credentials.

**Sprint 4 extension: follow-up suggestions that become tasks. [#41](https://github.com/OfirF1110/MGT656-Final-Project/issues/41), [PR #55](https://github.com/OfirF1110/MGT656-Final-Project/pull/55). Merged and verified on staging; production check pending in #50.** The same strict `meeting_summary` schema now also returns a `follow_ups` array of at most three `{title, due_date}` items, where `due_date` is `YYYY-MM-DD` or null. It is still one model request. `parse_follow_ups` validates the suggestions again on the server. If any one is invalid, all are dropped, the summary still shows, and only a fixed category is logged. **Add task** posts to `/summaries/follow-ups/accept/` (login and CSRF required) and creates exactly one task for the current user through the normal `TaskForm`. **Ignore** only removes the suggestion from the page. Nothing is created without a click. It builds on the manually entered tasks from [#38 / PR #44](https://github.com/OfirF1110/MGT656-Final-Project/pull/44).

- **Files:** `summaries/services.py`, `summaries/views.py`, `summaries/urls.py`, `templates/summaries/_follow_up.html`, `templates/summaries/_follow_up_added.html`, `templates/summaries/form.html`, `static/js/app.js`, `static/css/theme.css`, and `summaries/tests.py`.
- **See it working:** on staging, submit invented notes that contain a promise and a deadline. Up to three suggestions appear. **Add task** creates one task in `/tasks/`, and **Ignore** creates none. With htmx the suggestion changes to "Added to tasks" in place; without JavaScript, accepting opens the task list with a confirmation message. Run `python manage.py test summaries` for the mocked-model cases.
- **Staging result (Dec 10, [#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50#issuecomment-7609537255)):** fictional meeting notes produced two suggestions. Accepting one created a task due December 15, and the ignored suggestion did not appear in Tasks.
- **Design choice:** accepting without JavaScript does not keep the other suggestions on screen, because keeping them would mean saving notes or suggestions, and notes and summaries are not saved.

## 3. Health check and error tracking

**Health check done. Error tracking merged and verified on staging; production check pending in #50.** The public `/health/` endpoint executes `SELECT 1` against the configured database. It returns HTTP 200 with `{"status": "ok"}` when the query succeeds, or HTTP 503 with `{"status": "unavailable"}` when it fails.

- **Files and PR:** `core/views.py`, `config/urls.py`, `core/tests.py`, and `render.yaml`; introduced in [PR #7](https://github.com/OfirF1110/MGT656-Final-Project/pull/7).
- **See it working:** visit [staging health](https://offerchat-staging.onrender.com/health/) and [production health](https://offerchat-production.onrender.com/health/). Run `python manage.py test core` for the existing successful health-request assertion. This probe establishes app/database reachability, not that login, AI, or every product journey works.
- **Remaining gap:** the database-failure/503 branch still lacks a dedicated automated test.

**Sprint 4 extension: error tracking. [#42](https://github.com/OfirF1110/MGT656-Final-Project/issues/42), [PR #56](https://github.com/OfirF1110/MGT656-Final-Project/pull/56).** Unhandled errors on staging and production are reported to Sentry (free plan), tagged with the environment name, with the deployed commit as the release. Sentry starts from `config/sentry.py` only when the private `SENTRY_DSN` variable is set on Render, and never under `manage.py test`, so local runs, tests and CI never contact it. Reports exclude request bodies, cookies, query strings, auth headers, local variables and tracing. A `before_send` hook removes any value whose key looks like a password, notes, summary or token, drops events it can't parse, and keeps database error text out of reports.

- **Files:** `config/sentry.py`, `config/settings.py`, `core/management/commands/sentry_check.py`, `core/test_sentry.py`, `render.yaml`, `.env.example`, `requirements.txt`, and the README's Error Tracking (Sentry) section.
- **See it working:** run `python manage.py sentry_check` with the environment's DSN. It prints an event id, and a `SentryCheckError` appears under Issues in Sentry for that environment. There is deliberately no public URL that raises an error. `core/test_sentry.py` sends a failing request through the real SDK to an in-memory transport and checks that no password, notes, summary, cookie or auth header reaches the report, without using the network.
- **Staging result (Dec 10, [#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50#issuecomment-7609537255)):** Leo confirmed that `sentry_check` sent an event tagged `staging` from `d5a7acd`, and that staging `/health/` returned `{"status":"ok"}`.
- **Production:** `SENTRY_DSN` and `SENTRY_ENVIRONMENT=production` are saved in Render. After the production release, run `sentry_check`, confirm that Sentry receives an event tagged `production`, and record the result in [#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50).

## 4. Continuous deployment

**Merged in [PR #53](https://github.com/OfirF1110/MGT656-Final-Project/pull/53) for [#37](https://github.com/OfirF1110/MGT656-Final-Project/issues/37) and verified on staging. The manual production promotion is pending in #50.** Staging deploys by itself after a merge to `main`, but only once **Tests and lint** passes on that commit. Production is released by hand, with one documented approval step, so it stays stable during the course A/B bot run.

- **Staging:** `render.yaml` sets `autoDeployTrigger: checksPass` on the staging service. In Render, staging's **Auto-Deploy** is set to **After CI Checks Pass**. A failing check means no deploy.
- **Production:** **Auto-Deploy** stays **Off**. After staging is verified, a teammate uses **Manual Deploy > Deploy a specific commit** to release the same commit that passed CI and staging. This is the team's chosen approval step.
- **Migrations and seed:** every deploy runs `build.sh`, which installs dependencies, collects static files, runs migrations and runs the seed command.
- **Failed deploys:** Render keeps the previous release serving traffic when a build or health check fails. The failure shows in Render's **Events** and deploy logs. If the build reached the migration or seed step, the team inspects the database before retrying.
- **Pausing during the A/B bot run:** production releases are scheduled outside noon–4 p.m. ET. After Sprint 4 submission, production releases stop until the bot run ends.
- **Files:** `render.yaml` and the README's deployment section, changed in PR #53. `build.sh` is unchanged.
- **See it working:** after a merge to `main`, open the commit's **Tests and lint** check on GitHub, then the staging service's **Events** in Render. The deploy for that commit starts only after the check passes. Then check `/health/` and the changed feature on staging.
- **Staging result (Dec 10, [#50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50#issuecomment-7609537255)):** after [PR #57](https://github.com/OfirF1110/MGT656-Final-Project/pull/57) merged, Render deployed `5225472` with trigger **Auto-Deploy**, and it reached **Live** in 55.7 seconds.
- **Setup issue found:** the first Sprint 4 merge (`582a80c`) passed CI but did not deploy. Render's GitHub App was installed only on the course organization, not on the account that owns this repository, so Render never saw the push. Installing the app on the owner account for this repository fixed it, and the empty test commit in PR #57 confirmed the automatic deploy.

## Testing strategy

| Level / area | What is covered | Files and implementation PRs |
|---|---|---|
| Models, validation, and services | Contact stage/date rules, tags, connection validation, form inputs, and AI request/response contracts. | `contacts/tests.py` ([#28](https://github.com/OfirF1110/MGT656-Final-Project/pull/28)); `summaries/tests.py` (#33, #34). |
| Django requests through the app | URLs, middleware, forms, views, templates, and database changes via Django's test client: contact CRUD/search/filter, htmx fragments, authentication, redirects, CSRF, escaping, and owner-scoped access returning 404 for another user's data. These are request integration tests, not real-browser tests. | `contacts/tests.py` (#28, [#30](https://github.com/OfirF1110/MGT656-Final-Project/pull/30)); `core/tests.py` (#7); `summaries/tests.py` (#33, #34). |
| Seed and data integrity | Repeated seed runs, safe handling of existing accounts, demo contact identity, renamed/duplicate contacts, and preservation of user edits. Contacts currently has 77 tests across its coverage areas. | `core/tests.py`; `contacts/tests.py` ([#29](https://github.com/OfirF1110/MGT656-Final-Project/pull/29), [#31](https://github.com/OfirF1110/MGT656-Final-Project/pull/31)). |
| A/B behavior | One public button, sticky assignment, one impression/click per visitor, timestamps, CSRF, and live click-rate statistics. | `abtest/tests.py` ([#8](https://github.com/OfirF1110/MGT656-Final-Project/pull/8)); shell regressions in `core/tests.py`. |
| Follow-up tasks — merged PR #44 | 44 tests cover overdue/date ordering, create/edit validation, marking done/reopening, Completed filtering, ownership isolation, linked-contact restrictions, and keeping tasks when a contact is deleted. | `tasks/tests.py` in [PR #44](https://github.com/OfirF1110/MGT656-Final-Project/pull/44), merged as `e316bff`; these tests and routes are now on `main`. |
| AI follow-up suggestions — merged PR #55 | Valid suggestions, empty or missing suggestions, 14 malformed-output cases, accepting with and without htmx, ignoring, tampered input, login/POST/CSRF checks, and ownership (404 for another user). | `summaries/tests.py` in [PR #55](https://github.com/OfirF1110/MGT656-Final-Project/pull/55). |
| Error tracking — merged PR #56 | 13 tests send failing requests through the real Sentry SDK to an in-memory transport: environment tag, no password, notes, summary, cookie or auth header in reports, and `/health/` still returning `{"status": "ok"}`. | `core/test_sentry.py` in [PR #56](https://github.com/OfirF1110/MGT656-Final-Project/pull/56). |

**Mocks:** AI service tests replace `summaries.services.urlopen`; selected page tests replace `summaries.views.summarize_notes`. Provider responses and failures are synthetic. Sentry tests capture events in an in-memory transport. Date-sensitive tests patch the date, and seed tests use disposable test credentials. Automated tests do not call OpenRouter, Sentry or any other external service. The full suite on `main` is 209 tests.

**Run locally:** use Python 3.12 and an isolated virtual environment, install `requirements.txt`, and run from the repository root. In a POSIX shell:

```bash
(
  unset DATABASE_URL OPENROUTER_API_KEY OPENROUTER_MODEL SENTRY_DSN
  export DEBUG=true SECRET_KEY=local-tests-only-not-for-deployment
  python manage.py check
  python manage.py makemigrations --check --dry-run
  python manage.py test
)
```

After installing the workflow's Ruff version, run `ruff check .`. On current `main`, `python manage.py test contacts tasks` runs both the contacts and task suites, using the same local test environment above.

**Limits and release checks:** SQLite tests do not verify Neon/PostgreSQL-specific behavior, Render configuration, external model quality/availability, or browser JavaScript/responsive layouts. There is no automated browser suite or model-quality evaluation set yet. These gaps are checked manually with fake data: both grader roles, contacts, a real AI summary, tasks after deployment, layouts at 390/820/1440px, and the public A/B page/stats. [Release check #50](https://github.com/OfirF1110/MGT656-Final-Project/issues/50) verifies staging and production after the final Sprint 4 merge. Staging passed on Dec 10; production verification is pending. Passing CI does not replace deployment verification.
