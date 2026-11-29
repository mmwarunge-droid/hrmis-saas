# Performance assessment design — approval proposal

27 November 2026. **Approved for local development and implemented with the bounded decisions below.** The original Milestone 1 design is retained below for traceability; the [implementation report](performance-assessment-implementation-report.md) is authoritative for delivered behavior and executed validation. It reuses Flask, PostgreSQL, existing goals, audit events, notification center and React controls. No paid dependency, new database, Redis use, worker or cron is proposed.

## Implementation decisions and deviations

- Migration A is `037_performance_assessments`; Migration B is `038_goal_measurement`. A passed its isolated PostgreSQL, authorization and regression gates before B development. Null-safe frontend rendering was tested before nullable goal semantics were enabled.
- Seven assessment tables are implemented. Questions/options are immutable versioned JSON rather than separate question/option rows. Existing employee/goal tables receive supporting tenant/id unique constraints; audit and notifications are reused.
- Publication is atomic with a hard 500-employee bound; 100-person publication is tested. The originally proposed resumable batch activation is deferred rather than exposing partial cycles.
- Reopen creates a full new employee/manager round. Manager-only reopen and its prior-response FK are deferred. Reassignment preserves old drafts, copies the submitted self response into a new round when necessary and keeps actual authorship/submission time.
- Archived templates cannot be used for new cycles. Duplication creates a new version under the same identity/title; published questions cannot be edited.
- Ordinary readers cannot access assessment content. HR sees completed content and progress metadata; reviewer reassignment does not grant earlier private review rounds. Former managers lose current access after reporting authority ends; their immutable author identity remains in history.
- The implementation uses explicit UTC date inputs and a validated cycle timezone for presentation, avoiding ambiguous local input times. There is no new tenant timezone preference.
- Durable in-app notifications and a bounded local dispatcher are implemented and tested. Future-opening notices also need the dispatcher. Automated reminders remain explicitly unavailable; no production scheduler is wired. Email is disabled.
- Legacy goal/check-in preservation, both downgrade guards, real PostgreSQL concurrent submissions/delivery and authenticated four-actor browser acceptance passed. See the report for exact counts and remaining release gates.

## Workflow and state

Template versions: `draft → published`; published question definitions are immutable. Archiving the template prevents new selection but preserves existing reviews. Editing/duplicating creates a new draft version with stable question/option identifiers and explicit version numbers.

Cycle: `draft → published → closed`, with separate `cancelled`. Published assignments become visible only after the opening timestamp. Closing does not manufacture completed reviews. Individual assignments: `not_started → employee_in_progress → awaiting_manager → manager_in_progress → completed`; cancellation is an explicit administrative action with reason. Optional draft saves may skip the in-progress state on direct submission. Completion occurs atomically with valid manager submission and requires a submitted employee response. No extra HR approval stage.

Overdue is derived from the active stage deadline and current time, not a destructive state. Default proposed late policy is **allow late submission until cycle closure**, visibly labelled late; administrators may explicitly choose block-after-deadline. Deadline extensions are audited, revisioned and invalidate unsent old reminder occurrences. Required questions are validated server-side. False, zero and permitted empty optional values must not be mistaken for missing answers.

Reopening requires its own permission and reason. It creates a new review round, preserving all previous submitted responses. Reopening employee work requires a new manager submission in the new round; manager-only reopening may refer to the prior immutable employee submission. No endpoint silently edits a completed round. Cancellation and archive are not deletion.

## Proposed migration A: additive assessment records

Use existing UUID and timestamp conventions. Each table is tenant-scoped. Migration `037_performance_assessments` follows verified head `036_private_form_drafts`; `038_goal_measurement` implements the subsequent KPI extension. Both have isolated PostgreSQL test evidence in the report.

| Proposed table | Principal fields and constraints |
|---|---|
| `performance_templates` | Tenant, title, description, archive timestamp, creator; identity shared by versions |
| `performance_template_versions` | Tenant, template FK, unique template/version number, draft/published state, revision, bounded validated questions JSON, published time; no duplication per employee |
| `performance_review_cycles` | Tenant, immutable published version FK, name, period dates, opening/self/manager timestamps, IANA timezone, lifecycle, late/feedback policies, reminder configuration, deadline revision, selected population/goal selection snapshot |
| `performance_assignments` | Tenant, cycle FK, employee FK, assigned reviewer employee/user IDs, assigned subject user ID, state, current round, revision, reviewer revision, frozen employee/job/department/location summary; unique cycle/employee |
| `performance_responses` | Tenant, assignment FK, round, stage employee/manager, draft/submitted, revision, actor user/employee identity, typed answers and goal outcomes JSON, submitted time, optional prior employee response FK for manager-only reopen; unique assignment/round/stage |
| `performance_goal_snapshots` | Tenant, assignment FK, source goal ID, original title/description/period/unit/target/baseline/direction/method/weight; immutable after activation; stage outcomes reference these IDs in responses |
| `performance_notification_deliveries` | Tenant, assignment FK, deterministic event key, recipient, channel, due/next-attempt times, state, attempts, safe failure code, Notification FK; unique tenant/event key; includes stage/round/deadline/reviewer revision in reminder keys |

Reuse existing `AuditLog` for publish, assign, submit, complete, cancel, extend, reopen and reassign history. Append state/identity/reason metadata only, not answers. The transition and audit event commit together. Return history only through assignment-authorized serialization, not a broadly exposed raw audit feed.

Foreign-key design: composite tenant/id references between new tables, backed by unique constraints; same-tenant employee/goal references need additive `(tenant_id,id)` unique indexes on the existing referenced tables. Platform users can have no tenant, so user FKs remain identity references plus explicit role/tenant/account-link validation. Ordinary staff are tenant members. Restrict hard deletion of referenced employees/goals while review history exists; soft termination/archive remain supported. Preserve actor IDs and minimum identity snapshots if an account is removed. Tenant erasure remains a separate retention-controlled operation; no erasure endpoint is introduced.

Indexes: assignments `(tenant_id, employee_id, cycle_id)`, `(tenant_id, reviewer_user_id, state)`, `(tenant_id, cycle_id, state)`; cycles `(tenant_id,state,employee_deadline)` and manager deadline; responses assignment/round/stage unique; deliveries partial pending/due index and unique event key. Use bounded server pagination, eager-load only required names, no answer JSON in list/summary queries. Validate JSON depth, total payload size, question count and text/options lengths; do not accept arbitrary HTML or executable schemas.

Publication resolves employee/dept/location selections to a fixed eligible population. Later hires are not silently added. Missing/inactive managers or unlinked accounts are reported before activation, not assigned to arbitrary HR staff. Large publications use idempotent bounded batches while cycle remains draft, then a short activation transaction after count/eligibility validation. No notifications or respondent visibility before successful activation. Publication preview binds to version/revision and population/settings digest; changed inputs require another preview.

## Proposed migration B: evolve existing goals without duplicating them

Separately reviewable after migration A. Extend Goal with measurement type (`quantitative`/`qualitative`), direction (`higher`/`lower`), optional baseline and written measurement method. Preserve every existing goal as quantitative/higher with the current target, actual and progress behavior. Existing weights and dates are reused. Permit null numeric target/current/progress only for qualitative goals, with corresponding conditional constraints; update GoalCheckIn nullability/validation consistently. API clients must handle qualitative null percentages explicitly before these records become creatable.

- Legacy higher progress remains `clamp(actual / target * 100, 0, 100)` for positive targets.
- Explicit higher baseline: `clamp((actual - baseline) / (target - baseline) * 100, 0, 100)`; require target > baseline.
- Lower: require a defined baseline > target and use `clamp((baseline - actual) / (baseline - target) * 100, 0, 100)`. Zero target is valid here; division by zero is rejected.
- Qualitative: no computed percentage without a specified scoring method. Text outcome and an explicitly configured rating are separate from quantitative achievement.
- Keep raw outcomes (including exceeding targets) visible beside clamped progress. Do not invent a final agreed outcome: employee actual and manager evaluation are separate, labelled records. No mandatory overall score; if a later weighted summary is enabled, exclude unscored goals and explicitly define denominator/weights rather than averaging unrelated percentages.

Goals selected for a review must be tenant- and employee-applicable, including explicitly assigned shared goals. Snapshot targets at assignment activation. Freeze employee outcomes at self submission and manager evaluation at manager submission. Editing a live goal afterward cannot alter completed reviews. Submitting an assessment does not automatically overwrite the operational goal's current value; an authorized explicit check-in remains the existing route.

Migration rehearsal must cover fresh upgrade, existing goal/check-in data, constraints/indexes, cross-tenant FK rejection, interrupted migration rollback and downgrade. A downgrade may drop empty new tables, but must refuse destructive removal of populated review history or lossy conversion of qualitative/lower goals. Prefer application rollback retaining additive data; do not promise a lossless downgrade of new semantics. No production migration is authorized.

## Permission and visibility proposal

New backend permissions, not frontend role names:

| Permission | Proposed default grants | Scope |
|---|---|---|
| `performance:self` | EMPLOYEE, MANAGER and linked staff roles | Own assigned self response only; own submitted history |
| `performance:review` | MANAGER | Explicitly assigned review, valid current reporting relationship or audited delegation |
| `performance:admin` | CLIENT_ADMIN, ORGANIZATION_OWNER, scoped SUPER_ADMIN | Author/version/publish/assign/extend/cancel in selected tenant; no implicit private draft access |
| `performance:read_all` | CLIENT_ADMIN, ORGANIZATION_OWNER, HR_CONSULTANT, scoped SUPER_ADMIN | Tenant progress metadata and completed reviews; no private drafts |
| `performance:reassign` | CLIENT_ADMIN, ORGANIZATION_OWNER, scoped SUPER_ADMIN | Explicit reviewer transfer/delegation with reason |
| `performance:reopen` | CLIENT_ADMIN, ORGANIZATION_OWNER, scoped SUPER_ADMIN | New audited round, never editing an old submission |

Authorized HR authoring can be granted `performance:admin` explicitly; HR_CONSULTANT does not automatically gain editing power from its label. Check actual linked employee identity as well as permissions. A line manager without review permission needs an explicit grant, not a UI workaround.

Employee drafts are private to that employee. Manager sees the submitted self section only once their review is actionable, never employee drafts. Manager drafts remain private to the assigned reviewer. Proposed default feedback release is after completion; a cycle can choose HR-only manager feedback, clearly disclosed before publication. HR normal completion UI is read-only; active dashboards expose counts/status only. General employee, directory, search and org-chart APIs never serialize responses or ratings.

Snapshot reviewer at assignment. After a reporting change, block further old-reviewer edits and require explicit reassignment or delegation; do not transfer draft authorship. Reassignment archives the prior manager draft for restricted audit, creates a fresh stage draft and invalidates old review authorization/reminders. Submitted historical reviewer identity never changes. Employees continue to view their own submitted history; previous reviewers can view only their own completed contribution and the employee submission they reviewed, subject to active account/tenant access. A new manager does not automatically inherit historical private reviews.

Inactivity/termination blocks new submissions and notifications, preserves history and leaves a visible administrative exception. Administrators may cancel/reassign with reason, not auto-complete. Deactivated users cannot access records. Scope denial should consistently return the existing non-disclosing not-found response for inaccessible objects; insufficient action permission returns 403.

## Transactions and API contract

Proposed `/api/performance` routes: templates and version draft CRUD/preview/publish/duplicate/archive; cycles CRUD/preview/publish/summary; assignment list/detail, self draft/submit, manager draft/submit, reassign, reopen, cancel, extend-deadline; tasks and scoped history. Reuse `/api/goals` for goal selection/check-ins. Use UUID converters, Marshmallow validation, trusted tenant context and explicit field allowlists. Expected statuses: 201 creation; 200 save/receipt including identical submission retry; 409 stale revision/invalid transition; existing 422 validation convention; 403 action denial; 404 inaccessible object.

Use optimistic revision on drafts and locked assignment rows for submissions. The locked row is reloaded before validating stage, deadline, reviewer and revision. Identical submitted-content retries return the original receipt, while a different payload cannot overwrite it. Unique response/event keys provide a second guard. One transaction writes submission, state, history and durable notification intent; rollback leaves all unchanged.

Lock order when reporting authority must be synchronized: tenant NO KEY UPDATE first, cycle shared lock if needed to serialize deadline/closure changes, then assignments in UUID order, then response/delivery rows. Keep authorization-sensitive tenant locks short; no email/network calls under locks. Ordinary reads and employee draft saves take no tenant lock. Cycle extension/closure and publication must use the same cycle/assignment order. Test concurrent manager changes/reassignment/submission and independent tenants on real PostgreSQL; avoid introducing an inverse assignment→tenant acquisition path.

## Time, reminders and infrastructure

No tenant timezone setting was found. Require an explicit cycle IANA timezone, visibly defaulting to UTC, with conversion to the application's consistent UTC storage and ISO UTC API timestamps. Do not infer timezone from country or the operator's browser. Validate period start ≤ period end and opening ≤ self deadline ≤ manager deadline. Handle daylight-saving ambiguity explicitly. Late means strictly after the deadline; frozen-clock tests cover equality.

Reminder offsets are configurable bounded unique values relative to each stage deadline, including on/after-deadline occurrences. Emit only while the stage remains actionable, recipient active and authorized, and cycle reminders enabled. Re-evaluate those conditions transactionally at dispatch. Extension/reassignment/reopen revisions invalidate stale pending events; delivered history is retained. Use Notification with `email_delivery=False`; no answers in title/body/metadata. Immediate publication and self-submission notifications use the same unique delivery keys.

A bounded dispatcher selects due work, takes assignment locks before delivery locks in the common order, and inserts Notification plus marks delivery sent in one transaction. Concurrent runs cannot duplicate delivery. Failed transactions remain eligible; retry attempts use backoff and a finite failure/reporting state without leaking payloads. No network call is needed for durable in-app delivery. Task lists derive directly from assignments, so notifications are not the authority for work existence. No continuous polling.

**Automation is not implemented or wired.** Candidate: an approved wrapper command on the existing hourly signature-expiry cron, retaining the existing expiry function and independently invoking performance reminders in separate transactions. Failure of either function must not prevent the other being attempted; report combined nonzero failure, timings and bounded counts. Prove both commands remain idempotent and measure runtime before changing that service. Keep evidence cron and leave accruals untouched. This requires separate scheduler approval; do not quietly change `signature-expiries` behavior. Until approved and deployed, advertise reminders as unavailable, not automated.

Hourly execution implies nominal reminder delay up to one hour plus run/queue time, with longer delay during outages and bounded-batch catch-up. Core submission and immediate notifications do not depend on that schedule. No finite outage-proof latency guarantee. Target added fixed recurring cost **$0** using existing compute; incremental cron execution, PostgreSQL storage and email (if later approved) can increase usage charges. No pricing or capacity certification is claimed from metadata alone.

## UI and incremental delivery

Extend Employee Details Performance with Goals / Assessments and period selector. Reuse Form, WorkflowFeedback, inputs, buttons, cards, modal confirmation, table and unsaved-navigation behavior. Add equivalent own-assessment access from My Tasks/self-service without exposing other employees. Render separate Self Assessment / Manager Assessment cards with CSS shrinkable columns, stacked on mobile; waiting/submitted/read-only/loading/empty/error states are explicit. Do not place private answers in localStorage/sessionStorage or org-chart query payloads. Clear stale data on tenant/user changes and ignore obsolete requests.

Builder uses add/remove and accessible up/down ordering controls, not a new drag library. Questions have stable IDs, section, type, required flag, descriptions, choices or scale bounds/labels. Server validates allowed options, uniqueness, finite numeric values and numeric/rating ranges. Preview and rendering share the same question components. Plain text rendering avoids raw HTML/XSS.

| Milestone | Work and gate |
|---|---|
| 1 | This audit, state/permission design and migration proposal; no migration |
| 2 | After schema approval: migration A, templates, seven question types, cycle setup, preview/assignment/publication; migration/authoring/tenant tests |
| 3 | Self forms, private revisioned drafts, validation, atomic submission and receipt; employee journey |
| 4 | Reviewer authorization, separate manager drafts/submission, reassignment and history; real PG concurrency |
| 5 | Read-only completed reviews, HR counts/filters and bounded pagination; privacy tests |
| 6 | After model-change approval: migration B, target/actual UI and frozen goal snapshots; legacy-goal regressions |
| 7 | Durable reminders/clock tests and dry-run command; scheduler wiring only after separate approval and runtime evidence |
| 8 | Combined synthetic full-stack journeys, responsive/accessibility/security tests and release report; no deployment without approval |

Acceptance must execute all four actor journeys and deterministic reminder journey, all seven question types, immutable versions/rounds, concurrent submits/drafts/reminders, cross-tenant and same-tenant unauthorized access, manager changes, termination, deadline extensions, large cycles, stale frontend responses, legacy goals and org-chart→profile navigation. Test at 320/390/768/1024/1440/1920px, long questions/names, keyboard and status/error announcements. Use real disposable PostgreSQL for locks/migrations and generated local MFA accounts for actual Flask browser tests; intercept-only UI tests are not full-stack evidence. Capture synthetic screenshots only after UI exists. Revalidate PR #79 integration if main advances.

## Original approval boundary (now satisfied for development)

The user approved migration A and conditionally approved B after A validation; these development gates have been followed. These are application/schema approvals only. Scheduler configuration, production migrations, publication/merge and deployment remain separate gates. Implementation is reported separately; publication and production are not authorized.
