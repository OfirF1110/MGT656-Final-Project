# MGT656 Final Project

A personal networking assistant that turns professional relationships and meeting notes into useful follow-ups and recruiting opportunities.

---

## Major User Journeys

1. **Build and track your network.** As a student or job seeker, I log in, add contacts and their companies, record how people are connected, and track each relationship from initial outreach to meeting and follow-up.
2. **Capture meetings and act on them.** After a networking conversation, I paste rough notes, review the AI summary and suggested actions, and save the meeting to the relevant contacts. I return to my task list to complete follow-ups.
3. **Prepare for meetings and applications.** Before a meeting or application, I review the contact's history, generate a preparation brief or outreach draft, and look up people I already know at the target company.

---

## Core Features (MVP)

| Feature | Description |
|---|---|
| **Contact management** | Private accounts. Create, edit, search, and tag contacts with roles, companies, relationship stages, and last-contact dates. |
| **Network view** | A contact list and a simple relationship graph showing manually recorded connections. |
| **Meeting history** | Log conversations, link attendees, and keep editable notes and summaries. |
| **Follow-up tasks** | Review suggested actions, assign due dates, and mark tasks complete or dismissed. |
| **Recruiting workspace** | Save opportunities manually and find existing contacts at the same company. |

### Out of Scope

- Automated job-board crawling
- LinkedIn synchronization
- Email or calendar integrations
- Automatic message sending

---

## AI Feature

The LLM:

- Converts rough meeting notes into a **summary**, a list of **people mentioned**, and concrete **follow-up suggestions**.
- Drafts **personalized outreach** and **meeting preparation briefs** using saved contact history.

> Users review all AI output before saving tasks or using drafts.

---

## Run the Django Foundation

The current implementation provides the application foundation and authentication.
The product features described above are the planned MVP, not all shipped features.

Use Python 3.12. Create a virtual environment, then install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Set configuration in your shell environment (see `.env.example` for variable names).
Django does not load `.env` files automatically. Never commit actual credentials.

- `SECRET_KEY`: a random secret; use a separate value for each environment.
- `DEBUG`: `true` for local development, `false` on staging and production.
- `DATABASE_URL`: the Neon Postgres connection string, including TLS options.
  Local development can use SQLite if DEBUG is true and this variable is absent.
- `ALLOWED_HOSTS`: comma-separated hostnames. Render's hostname is added automatically.
- `GRADER_ADMIN_USERNAME`, `GRADER_ADMIN_PASSWORD`: dedicated fake grader admin.
- `GRADER_MEMBER_USERNAME`, `GRADER_MEMBER_PASSWORD`: dedicated fake grader member.
- `SENTRY_DSN`, `SENTRY_ENVIRONMENT`: optional error tracking (see below). Leave unset locally.

After configuring the environment:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed
.\.venv\Scripts\python.exe manage.py runserver
```

Open http://127.0.0.1:8000/login/ and use a seeded account. After logging in you land
on your contacts (`/contacts/`); all app pages are protected. `/health/` checks database
connectivity. Logout uses a POST form. Staff users can open `/styleguide/` to see every UI component.

**After any database reset, rerun migrations and `python manage.py seed`.**
Running seed again with the same credentials is safe and creates no duplicates.
It refuses to overwrite an existing same-name account with a different password.
Seed also gives each grader account 8 fake sample contacts (all six stages, tags, notes and two
connections; see `contacts/demo.py`). Re-running adds nothing and never overwrites a grader's edits.
Keep their passwords in private environment settings and course submission notes.

## Docs

| Doc | For |
|---|---|
| [AGENTS.md](AGENTS.md) | Project rules, commands and layout for teammates and AI agents (`CLAUDE.md` points here) |
| [docs/design/ui-guidelines.md](docs/design/ui-guidelines.md) | UI tokens, components, writing and the "add a page" checklist |
| [docs/design/contacts.md](docs/design/contacts.md) | Design of contact management (#10) and the app shell |
| [.github/pull_request_template.md](.github/pull_request_template.md) | What every pull request description contains |
| `docs/mgt656/` | Course-graded team, sprint and technical docs |

## Automated Tests

Use a dedicated test database, never an application database with real data.
For local SQLite tests in PowerShell, preserve and temporarily unset DATABASE_URL:

```powershell
$savedDatabaseUrl = $env:DATABASE_URL
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
try {
    # Keep DEBUG=true and SECRET_KEY set in this local shell.
    .\.venv\Scripts\python.exe manage.py test
}
finally {
    $env:DATABASE_URL = $savedDatabaseUrl
    Remove-Variable savedDatabaseUrl
}
```

Tests cover successful/failed login, protected-page redirects, logout,
grader permissions, repeated seeding and seed failure handling.

## Staging and Production Deployment

| Environment | App URL | Neon project |
|---|---|---|
| Staging | https://offerchat-staging.onrender.com | `mgt656-staging` |
| Production | https://offerchat-production.onrender.com | `mgt656-production` |

Production is a separate Render web service running `main`, with its own Neon
PostgreSQL database (`offerchat_production`). Configure a separate `SECRET_KEY`
and the appropriate `DATABASE_URL` in each service's private environment settings.
Keep all grader passwords and connection strings out of git.

See `DEVELOPMENT.md` and `render.yaml` for the Render + Neon setup.
Build: `bash build.sh` (dependencies, static files, migrations and seed).
Start: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --access-logfile - --error-logfile -`.
Set the private environment variables before deployment, then verify both accounts
on each environment. Do not mark deployment complete based only on local test results.

Production was verified on November 15, 2026, at commit `48b0a0b`:

- Migrations and seed completed during deployment; seed added 16 demo contacts.
- Both grader accounts logged in and each displayed 8 sample contacts.
- The admin grader could access Django administration.
- [Health check](https://offerchat-production.onrender.com/health/) returned `{"status": "ok"}`.
- [A/B page](https://offerchat-production.onrender.com/020c45f) displayed the team
  nicknames and its variant button; [stats](https://offerchat-production.onrender.com/020c45f/stats)
  returned JSON including `preferred`.

The services use Render's free plan and may take time to wake after inactivity.
- **Staging:** In Render, set **Auto-Deploy** to **After CI Checks Pass**.
  The staging Blueprint declares the same setting in `render.yaml`. After a merge
  to `main`, confirm **Tests and lint** passed on the merge commit. Check Render's
  **Events** for a successful deployment of that commit, then verify `/health/`
  and the affected features on staging.
- **Production:** Keep **Auto-Deploy** set to **Off**. After staging verification,
  use **Manual Deploy > Deploy a specific commit** to release the same passing
  commit. Verify the deployed commit and repeat the production checks above.
- **A/B bot window:** Schedule production releases outside noon–4 p.m. ET.
  After Sprint 4 submission, hold production releases until the bot run ends.
  Use the stats URL to record counts during the run.
- **Failed deployment:** Check the failed event and deploy logs in Render. Confirm
  the previous release is still serving traffic and check its health. If the build
  reached the migration or seed step, inspect the database before retrying.

## Continuous Integration

GitHub Actions runs Ruff and the Django test suite on pull requests and pushes
to `main`. Open the pull request's **Checks** tab and select **Tests and lint**
to see the result. If it fails, open the job log, find the failing step, fix
the reported issue, and push the fix to the same branch.

The workflow uses SQLite and a test-only signing value. It does not use
deployment secrets or make live OpenRouter calls.

## Error Tracking (Sentry)

Unhandled errors on staging and production go to Sentry (free plan), tagged with
the environment name. Sentry is off unless `SENTRY_DSN` is set, so local runs,
tests and CI never contact it. Setup lives in `config/sentry.py`.

Reports never include request bodies (passwords, meeting notes, AI summaries),
cookies, query strings, auth or session headers, or local variables. A
`before_send` hook removes anything that slips through. Performance tracing is off.

Setup (once):

1. In Sentry, create a **Django** project and copy its DSN.
2. In the Render dashboard, open each service's **Environment** and add
   `SENTRY_DSN` (the DSN) and `SENTRY_ENVIRONMENT` (`staging` on the staging
   service, `production` on the production service). Never commit the DSN.
   Saving the variables redeploys the service, so change production only
   outside the A/B bot window (noon–4 p.m. ET).

Manual check that an error reaches Sentry:

```powershell
# In Render's Shell tab, or locally with the staging DSN:
$env:SENTRY_DSN = "<staging DSN>"; $env:SENTRY_ENVIRONMENT = "staging"
.\.venv\Scripts\python.exe manage.py sentry_check
```

It prints `Sent test error to Sentry. Event id: ...`. In Sentry, open **Issues**,
filter by the environment and find `SentryCheckError` with that event id. If
Render's free plan has no shell, run it locally as shown (local runs still need
`DEBUG=true` and `SECRET_KEY`). There is deliberately no public URL that raises
an error. Tests in `core/test_sentry.py` send a failing request through the real
Sentry SDK to an in-memory transport and check that no private data is included.
