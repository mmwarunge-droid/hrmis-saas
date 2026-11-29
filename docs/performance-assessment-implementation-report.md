# Performance assessment implementation and validation — 29 November 2026

## Result and release boundary

Implemented locally on `feat/performance-assessments`, based on freshly fetched main `ffc721e86498864c966b75fc09fa33d90a0ee31d`, in `/tmp/hrmis-performance`. PR #78 and #80 remain in the base; PR #79 was still open at `8db7d669ad0732a73c523f4414e353e44fdb1611` when development began. No changes from that open branch were overwritten or merged. The original dirty IDE checkout is untouched.

**GO for authorized pull-request publication; production deployment remains gated.** Final publication review reconfirmed main and PR #79 unchanged. No integration merge was needed. Publication and remote CI are authorized; merge, production migrations, scheduler wiring and deployment require separate approval. No production service, record or deployment policy was changed.

Final review added a regression fix preserving future-opening notifications when deadlines are extended or a reviewer is reassigned before opening. Deadline reminders are still cancelled/rescheduled correctly, and close/cancel still cancel all pending deliveries. Administration now explicitly discloses the 500-employee cap, first-page catalogue limits, in-app-only notifications and unavailable automatic reminders. PostgreSQL 16/18 migration/concurrency CI jobs use disposable service containers; they add no recurring production infrastructure.

## Milestone record

| Milestone | Delivered | Database/API/permission change | Executed evidence and limitations |
|---|---|---|---|
| 1 — audit/design | Repository gap matrix and approved architecture | None at audit checkpoint | Existing baseline: 14 tests passed; audit retains its main-branch baseline |
| Migration A foundation | Seven tenant-scoped models; composite tenant FKs, uniqueness/state/deadline constraints; private-response policy | `037_performance_assessments` after verified head `036_private_form_drafts`; six dedicated permissions with reviewed role defaults | Before Migration B: 17 foundation/regression tests passed; populated PostgreSQL migration/guarded downgrade gate passed |
| 2 — authoring | Seven question types, employee/manager sections, required/optional fields, choices and rating bounds/meaning; draft save, ordering, preview, publication, duplicate version, archive; cycle dates/populations/goals/reminder preferences | Template/version/cycle routes; immutable published versions; snapshot population and reviewer at publication | Seven-type backend workflow; real browser template/cycle authoring and publication. Atomic publication capped at 500 employees; 100-person synthetic publication tested |
| 3 — employee | Tasks and profile entry, period selection, separate Self Assessment card, server drafts, resume, confirmation and immutable submit receipt | Assignment-aware response API, optimistic revision and row lock, `performance:self` | Draft privacy, required answers, false/zero values, stale-save rejection, identical submission retries; authenticated save/reload/submit |
| 4 — manager | Separate draft/submission, submitted self-answer viewing, authorized review, reassignment/delegation, historical actor identity | `performance:review`, `performance:reassign`; short tenant→cycle→assignment lock order for reviewer-sensitive operations | Real manager submission; PostgreSQL concurrent identical submissions create one response/event notification; old reviewer denied after reassignment; prior draft retained without disclosure to replacement |
| 5 — HR | Tenant progress counts, paginated outstanding/completed review list, cycle/status/reviewer/department/location/overdue filters, read-only completion, history, explicit audited controls | `performance:read_all`; independent admin/reopen permissions; no HR approval stage | HR cannot read private drafts or submit employee answers; full-stack HR completion and same-/cross-tenant denial. Reopening starts a complete new review round |
| 6 — KPI integration | Existing Goals support higher/lower quantitative calculations, explicit baseline/method and qualitative unscored outcomes; target snapshots and distinct employee/manager outcomes | `038_goal_measurement`; existing goals/check-ins extended, no duplicate KPI model | Five frontend tests established null-safe display before model change. Populated PostgreSQL legacy goal/check-in values retained through upgrade and lossless legacy-only downgrade/re-upgrade; lossy downgrade refused; later goal edits do not alter review snapshots |
| 7 — deadlines/reminders | Ordered UTC deadlines, explicit timezone display, late policy, audited extension; transactional in-app notices, unique reminder keys, controlled-clock retry/cancellation; bounded local dispatcher | `flask --app run.py performance-reminders --limit 100`; no change to existing scheduled commands | Retry failure/recovery, no duplicate delivery under overlapping PG runs, future-opening notice, cancellation after submission, extension invalidation and clean CLI exit pass. **No automatic scheduler is connected** |
| 8 — combined QA | Actual Flask + PostgreSQL + local Redis + generated MFA accounts; responsive and accessibility evidence | Tests and isolated acceptance harness only | Results below. No production accounts or records used |

## Final validation evidence

- **Full frontend: 245 passed, 77 files**, two workers, 72.86 seconds.
- **Full backend: 381 passed, 10 skipped**, 333.33 seconds. The final reviewer-reassignment notification regression was added afterward and validated in the focused run below.
- **Final focused assessment/foundation/goal tests: 28 passed**, 31.56 seconds, including the last notification correction.
- **Existing org-chart PostgreSQL concurrency: 2 passed**, 4.86 seconds.
- **Disposable PostgreSQL 16: 3 passed**, 6.78 seconds: populated upgrades, tenant-FK rejection, guarded/lossless downgrades, concurrent submission and overlapping reminder dispatch, and legacy goal/check-in preservation.
- **Authenticated Playwright: 1 complete multi-actor journey passed**, 30.4 seconds overall, against actual local Flask/PostgreSQL/Redis without intercepted APIs. Includes admin MFA, template/cycle authoring, employee task navigation, save/reload/submit, manager review, HR read-only completion, forged manager submission denial and cross-tenant 404.
- Browser checks cover **320, 390, 768, 1024, 1440 and 1920px**, keyboard focus to Save, desktop/mobile axe scans with no serious/critical findings, and enhanced **Org Chart → Employee Profile → Performance → Assessments** navigation. Width assertions wait for bounded animation-frame stability and retain strict no-overflow checks.
- **Ruff, ESLint, production Vite build (`VITE_API_BASE_URL=/api`) and diff whitespace checks pass.** Build retains the existing large-main-bundle warning (approximately 1.34 MB uncompressed).

The three opt-in performance PostgreSQL tests execute separately from the default backend suite, which skips them when no dedicated URL is provided. The other seven skips are account-token concurrency (1), email-uniqueness concurrency (2), org-chart concurrency (2), and signing concurrency (2), which require opt-in PostgreSQL URLs. Org-chart concurrency is also executed separately for this review; remaining skips are not claimed as passes. Warnings include existing SQLite circular-FK teardown, test JWT-key-length, legacy SQLAlchemy/date APIs, React act/router notices and Vite chunk size. No new dependency was added to suppress them.

## Defects and corrections during development

- Initial Alembic autogeneration also reported unrelated legacy employee timestamp/index drift. Those operations were excluded; Migration A only adds approved tables and supporting unique constraints/permissions.
- Flask-Migrate wraps a deliberately refused downgrade in `SystemExit`; corrected the test expectation while preserving refusal and verifying the unchanged revision/history.
- Existing nullable progress would display as `0%`. Introduced shared `GoalProgress`, explicit unscored qualitative display and nullable check-in handling before Migration B.
- New task integration required authenticated context in existing task tests; supplied the fixture context without weakening the existing onboarding/signing assertions.
- Reused frontend dependency symlinks caused a PDF worker path denial in Vitest. Used a local copy of existing locked dependencies; no package or lockfile change.
- Administration initially exposed editing before reference requests settled, and the shared form guard rejected a save as pending work. Added explicit initial loading and stale-request protection; retained the guard.
- Immediate post-resize geometry sampled the shell's existing padding transition. Added bounded settled-geometry sampling with useful diagnostics, without changing shell animation or relaxing overflow limits. Screenshots are captured only after settling.
- Real PostgreSQL audit timestamps can be timezone-aware. Appending `Z` to an already offset-bearing value caused a browser history render failure after successful submission. Normalized serialized timestamps and bound new assessment audit timestamps as aware UTC; added a regression and reran the actual journey.
- Final review restricted reassigned reviewers to the current employee submission, retained prior drafts without disclosing them, and prevented numeric actuals for qualitative review snapshots.

## Source inventory

New backend implementation:

- `app/models/performance.py` — seven models and tenant/state constraints.
- `app/services/performance_access.py`, `performance_validation.py`, `performance_service.py`, `performance_reminders.py` — object/field policy, bounded form schema, workflow transactions and local dispatcher.
- `app/services/goal_measurement.py` — explicit higher/lower/qualitative semantics.
- `app/routes/performance_routes.py` — tenant-scoped HTTP operations and paginated summaries/lists.
- `migrations/versions/037_performance_assessments.py`, `038_goal_measurement.py`.
- `app/tests/test_performance_foundation.py`, `test_performance_workflow.py`, `test_performance_postgres.py`, `test_goal_measurement.py`.

Existing backend files changed: `app/models/__init__.py`, `employee.py` (supporting unique constraint only), `goal.py`; `app/routes/__init__.py`; `app/schemas/goal_schema.py`; `app/services/goal_service.py`, `rbac_service.py`; `app/cli.py` (new standalone command only).

New frontend implementation: `src/api/performanceApi.js`; `src/pages/Performance.jsx`; `src/components/performance/{QuestionInput,AssessmentPanel,AssessmentControls,ReviewDashboard}.jsx`; `src/components/goals/GoalProgress.jsx`; `src/tests/Performance.test.jsx`.

Existing frontend files changed: `src/App.jsx`, `config/navigation.js`, `layouts/DashboardLayout.jsx` (tenant-scoped route registration), `pages/EmployeeDetails.jsx`, `Goals.jsx`, `Tasks.jsx`; `components/goals/GoalForm.jsx`, `GoalCheckInForm.jsx`; `tests/TasksWorkflow.test.jsx` (context fixtures).

Acceptance: `scripts/performance_acceptance.py`, `frontend/e2e/performance.config.js`, `frontend/e2e/integration/performance.spec.js`. The dedicated config excludes this synthetic stack journey from normal browser discovery. Documentation and the two generated screenshots are the remaining deliverables. Generated credentials, logs, database files, browser artifacts and dependencies are not part of the proposed source change.

## API surface

All routes use `/api/performance`, existing JWT/CSRF handling, trusted tenant selection and allowlisted responses:

- `GET/POST /templates`; `POST /templates/{version_id}/{save|preview|publish|duplicate|archive}`.
- `GET/POST /cycles`; `POST /cycles/{id}/{preview|publish|extend|close|cancel}`.
- `GET /assignments` with bounded pagination and authorized filters; `GET /summary` requires read-all.
- `GET /assignments/{id}`; `POST /assignments/{id}/{employee|manager}/{save|submit}`.
- `POST /assignments/{id}/{reassign|reopen|cancel}` with separate permission, revision and reason.

Existing `/api/goals` endpoints retain old quantitative payload behavior and add explicit measurement fields. Assessment outcomes never silently overwrite operational goal check-ins. General employee/directory/org-chart responses contain no assessment answers or ratings.

## Reproduction

Backend commands run from `backend` with `FLASK_SKIP_DOTENV=1`, the repository's installed Python dependencies and testing configuration:

```sh
python -m pytest app/tests/test_performance_foundation.py app/tests/test_performance_workflow.py app/tests/test_goal_measurement.py app/tests/test_goals.py -o addopts='' -q
PERFORMANCE_TEST_DATABASE_URL=postgresql+psycopg2://ubuntu@127.0.0.1:55439/performance_fresh python -m pytest app/tests/test_performance_postgres.py -o addopts='' -q
```

The PostgreSQL module requires a newly created disposable localhost database named `performance_*`; do not point it at existing user data. It upgrades/downgrades synthetic fixtures and is intentionally not a production health check.

For browser reproduction, use disposable PostgreSQL on port 55439 with an empty `performance_browser` database and local Redis on 6393. Generate a private mode-0600 JSON file named by `PERFORMANCE_FIXTURE` with random `password`, Base32 `mfa`, strong random `jwt` and a generated Fernet `encryption` key. Never commit that file. Start `scripts/performance_acceptance.py` from `backend` with `PYTHONPATH=.` and the fixture environment; it migrates only its hardcoded local database, seeds synthetic accounts and serves port 5063. Start Vite with `VITE_API_BASE_URL=http://localhost:5063/api` on localhost:5193, then run the existing e2e dependencies' Playwright command with `--config performance.config.js` and the same fixture environment. The script adds synthetic employee IDs to the private fixture. Do not reuse a production credential. Respect TOTP replay protection when repeating admin login within the same time window.

## Known limitations and operational decisions

- **Reminders are not automatically scheduled.** UI and API disclose this. Local dispatcher/clock/concurrency tests do not establish live operation. A scheduler change requires separate approval; no cron command, schedule, environment or deployment hold was changed.
- Email is explicitly disabled for assessment notifications; durable in-app delivery is the implemented channel. No tenant email preference or durable email outbox was invented.
- Publication is one atomic transaction capped at **500 employees**, with a 100-person test. Larger organizations need a separately tested batch-publication workflow; current measurements are not a 500-person latency SLO.
- The administrative authoring picker currently uses the first paginated template/cycle results and first 100 goals. Employees support loading further pages. A richer searchable authoring catalogue is follow-up work for large catalogues; assignment/review lists themselves are server-paginated.
- Reopen starts an entire new review round. Manager-only reopen is deferred; old submissions are retained. Reassignment retains old draft data but does not expose it to the replacement reviewer. Former managers lose live assignment access when reporting authority ends; recorded historical reviewer identity remains unchanged.
- Draft template questions can be edited; published definitions are immutable. Version duplication retains the template identity/title. A separate “copy as a differently named template” convenience is not provided.
- PostgreSQL **16** was exercised locally. PostgreSQL 18 is unavailable locally (Docker WSL integration disabled); dedicated remote CI now tests both 16 and 18. Remote results must be read from the PR checks; local evidence alone does not certify 18. No authenticated production tests, Safari/iOS certification, exhaustive screen-reader assessment or load test is claimed.
- Browser acceptance covers the complete four-actor workflow with text questions. All seven schema types and additional controls have complementary backend/component coverage; it is not exhaustive browser mutation coverage of every administrative control.
- PR #79 remains open at the approved head; its profile-header correction is not in this base. Reconcile and revalidate navigation if it merges first.

## Infrastructure, rollback and approval

Additional fixed recurring infrastructure: **$0**. This uses the current API/PostgreSQL and existing authentication/Valkey; no new dependency, server, database, cron, worker, disk or paid notification API. Rows and manual dispatcher execution can increase variable storage/compute usage. No upload/file-storage requirement was introduced.

Before a future release, review additive FK/index lock requirements and rehearse migrations on the production PostgreSQL major with representative volume. Backward-compatible legacy goal behavior is tested, but an old binary cannot interpret new qualitative/lower semantics correctly. After new-style data exists, roll forward with a compatibility fix or keep new goals inaccessible to an older application; do not blindly downgrade the schema or delete rows. Migration A refuses to remove nonempty assessment history; Migration B refuses lossy semantic/history removal. Code rollback does not reverse submitted employment records or audited manager decisions.

Temporary Flask/Vite/Redis/PostgreSQL acceptance processes are stopped after validation; generated disposable credential files and the temporary e2e dependency symlink are removed. Synthetic screenshots are retained in docs. Production auto-deploy holds, Render/Vercel settings, databases, employee records and the retained evidence worker remain untouched. Publication and remote CI are authorized. Merge, production migrations, scheduler wiring and deployment still require separate approval.

## Synthetic visual evidence

[Mobile employee draft](performance-assessment-evidence/mobile.png) · [Desktop HR completed review](performance-assessment-evidence/desktop.png).

These are generated synthetic accounts and answers from the real local acceptance stack, not customer records or intercepted API screenshots.

## Publication review

Migration ordering is a single chain: `036_private_form_drafts` → `037_performance_assessments` → `038_goal_measurement`. Composite tenant FKs protect assessment relationships; existing employee/goal rows gain supporting unique constraints only. Migration 038 retains existing numeric values and supplies quantitative/higher defaults. New history is protected by downgrade guards. These are not zero-lock migrations: supporting indexes, FK validation and check changes require a reviewed deployment window and representative-volume rehearsal before production. No production migration was run.

The review checked authoring, version immutability, seven answer schemas, stage permissions, private drafts, completed-feedback policy, deadline/retry semantics and shared goal calculations. Existing authentication, MFA, org-chart implementation, employee directory, notification implementation and scheduled commands were not replaced. Only assessment entry points were added to My Tasks and employee profiles. No application dependency, lockfile, storage upload, paid service or scheduler configuration is added.

No secrets, database files or logs are included. The two screenshots contain generated synthetic data. Local credentials and dependency symlinks are removed before staging. The original dirty IDE checkout remains untouched.
