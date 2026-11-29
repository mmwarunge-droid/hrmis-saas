# Performance management audit — 27 November 2026

## Follow-up implementation

The audit below records the pre-implementation main-branch baseline. Development was subsequently explicitly approved and implemented locally; see [the implementation and validation report](performance-assessment-implementation-report.md) for current feature status. Production remains unchanged.

## Scope and baseline

Milestone 1 only. Freshly fetched `origin/main` is `ffc721e86498864c966b75fc09fa33d90a0ee31d`. Dedicated local branch `feat/performance-assessments` uses an isolated `/tmp/hrmis-performance` worktree. The original IDE working tree and its unrelated edits were not changed.

GitHub verification found PR #78 merged (interactive org chart), PR #80 merged (browser runner correction), and PR #79 still **open** at `8db7d669ad0732a73c523f4414e353e44fdb1611`. The profile-header branch has not been incorporated here. Its later integration needs a fresh comparison; this work does not replace or merge it. No assessment reference screenshot accompanied this request; the written requirements govern the proposal.

This audit examined frontend routes/pages/components, registered backend routes/services/models, migration history, permissions and existing tests. Absence findings concern this checkout, not undisclosed external integrations. Source references below are relative to this report and line references refer to the audited commit.

## Feature-gap matrix

| Capability | Existing implementation and evidence | Missing functionality | Reusable components | Recommended change |
|---|---|---|---|---|
| Employee Performance tab | [EmployeeDetails.jsx](../frontend/src/pages/EmployeeDetails.jsx), lines 120, 290, 516–523: goal retrieval, tab count, Goals & KPI progress table | No assessment selector, self/manager forms or review state | Existing profile tabs and shared table | Add Goals / Assessments inside Performance; retain goals |
| Goals/KPIs | [goal.py](../backend/app/models/goal.py): tenant-scoped Goal and GoalCheckIn; target/current, unit, dates, weight, ownership, status, notes | No assessment links or historical review snapshots | Existing goal records/API/forms | Extend existing model only after approval |
| Goal interaction | [Goals.jsx](../frontend/src/pages/Goals.jsx), [GoalForm.jsx](../frontend/src/components/goals/GoalForm.jsx), [GoalCheckInForm.jsx](../frontend/src/components/goals/GoalCheckInForm.jsx) | No separate employee outcome and manager evaluation | Shared validation/form controls, goal selection | Review-stage outcomes distinct from operational check-ins |
| Goal API | [goal_routes.py](../backend/app/routes/goal_routes.py): list, summary, create, detail, PATCH, check-ins | No cycles, assessment submissions or manager review endpoint | Pagination, error conventions | New tenant-scoped assessment routes; preserve goal contracts |
| Calculation | [goal_service.py](../backend/app/services/goal_service.py), lines 21–45: current/target clamped to 0–100; health from dates | Lower-is-better, qualitative scoring; summary average is not a weighted review score | Decimal calculations, check-in history | Explicit measurement semantics; never infer overall ratings |
| Client-admin authoring | No assessment authoring models/routes/pages in audited main | Entire assessment authoring lifecycle | Existing RBAC and form shells | Versioned templates and cycle publication |
| Questionnaire builder | [onboarding.py](../backend/app/models/onboarding.py) and [onboarding_service.py](../backend/app/services/onboarding_service.py) support onboarding/training tasks; signature templates describe PDF fields | Neither is a general seven-type questionnaire builder | Shared input components; template UX patterns | Small validated question schema with employee/manager sections |
| Drafts | [form_draft.py](../backend/app/models/form_draft.py), [form_draft_routes.py](../backend/app/routes/form_draft_routes.py), [useFormDraft.js](../frontend/src/components/forms/useFormDraft.js): owner-scoped revision-aware server drafts | No assessment state/assignment permission in generic draft storage | Revision conflicts and unsaved-navigation patterns | Dedicated assessment response persistence; do not bypass submission locks with generic drafts |
| Employee self-assessment | None found | Assigned form, draft/save/submit, immutable receipt | Form, WorkflowFeedback, notification center | Dedicated response stage and server transition checks |
| Manager assessment | Goal check-in permissions exist; no separate performance-review responses | Manager tasks, employee-answer access policy, separate manager submission | Authoritative employee manager relationship | Snapshot reviewer and recheck authority; explicit reassignment |
| HR completed reviews | No assessment dashboard or read-only completion record | Cycle progress and authorized completed-answer visibility | Shared tables/filters and RBAC | Dedicated read-all permission, bounded queries |
| Review deadlines | Goals have start/due dates; no review cycle model | Separate opening/self/manager deadlines and extension history | Date controls, UTC timestamp utilities | Explicit cycle timezone, deadlines and late policy |
| Notifications | [notification_service.py](../backend/app/services/notification_service.py), lines 65–134: durable in-app rows and best-effort post-commit email; [notification_routes.py](../backend/app/routes/notification_routes.py) scopes to recipient | No durable assessment event deduplication/retry ledger | Existing Notification, safe relative action URLs | Transactional assessment delivery ledger; in-app first |
| Automated reminders | Signature-specific reminder rules exist; [cli.py](../backend/app/cli.py), lines 79–93 only expires signatures | No generic due-reminder dispatcher or performance reminder job | Existing scheduled compute, subject to approval | Propose separately wired bounded reminder command; do not claim existing automation |
| My Tasks | [Tasks.jsx](../frontend/src/pages/Tasks.jsx), lines 47–74 fetch onboarding and signing tasks | No assessment tasks or generic persisted task engine | Aggregated task UI, navigation | Derive employee/manager tasks from assignments, not duplicate task rows |
| Reporting relationships | [employee_service.py](../backend/app/services/employee_service.py), lines 128–166: authoritative manager, eligibility/cycle checks, tenant NO KEY UPDATE serialization; org-chart flat transport | Review ownership/history policies | Existing manager update workflow | Preserve manager identity at assignment/submission; no answer fields in employee/org-chart serializers |
| Tenant settings | [tenant.py](../backend/app/models/tenant.py): leave/MFA and organization settings | No tenant timezone or assessment notification preference found | Existing tenant scope, settings patterns | Explicit cycle timezone and reminder opt-in; email off until supported preferences exist |
| Navigation | [navigation.js](../frontend/src/config/navigation.js), lines 48–50: Performance group leads to Goals | Assessment authoring/HR routes and self-service entry | Existing permission-aware navigation | Add routes without changing org-chart/profile links |

## Direct answers to the ten audit questions

1. **Performance works for goals**, not assessments. It is not merely a placeholder. The unrelated payroll panel is a placeholder and remains out of scope.
2. A client administrator **cannot create an assessment** through the inspected application.
3. Shared forms, onboarding templates and private drafts exist; a reusable assessment questionnaire engine **does not**.
4. Employees **cannot submit self-assessments** today.
5. Managers can interact with authorized goals, but **cannot submit a separate manager assessment**.
6. HR **cannot view completed assessment records**, because that lifecycle is absent.
7. Goals and KPI targets/current results **are stored** with check-ins.
8. Goal due dates exist; **employee/manager review deadlines do not**.
9. Notifications exist; signature-specific reminder machinery exists; **assessment reminders do not**.
10. Existing scheduled compute is a possible host, **not an already integrated reminder mechanism**. Changing its command requires separate approval and isolation tests.

## Security and correctness findings

- Goal visibility deliberately includes organization/department goals and direct reports (`goal_service.py:60`). That scope is inappropriate for confidential assessments. `employee:read` and `goal:read` must never confer answer access.
- `TenantMixin` is not automatic row-level filtering. [decorators.py](../backend/app/utils/decorators.py), lines 65–90 requires trusted tenant context, including explicit organization selection by platform admins. Every new lookup, aggregate and relationship validation needs that boundary.
- [rbac_service.py](../backend/app/services/rbac_service.py) has no performance-assessment permission. A frontend “HR” label cannot authorize access.
- Generic drafts enforce ownership and revision, but cannot enforce assessment finality. Submitted assessment content must live behind assignment-aware APIs, not arbitrary draft keys.
- Notification creation defaults to email when an action URL is supplied. Assessment calls must explicitly disable email initially. Post-commit callbacks are not a reliable email retry queue. Notification metadata, logs and audits must omit answers/ratings.
- Profile goal retrieval currently loads at most 100 goals and maps failed auxiliary requests to empty arrays. New assessment panels need explicit loading/error/retry and real server pagination, rather than inheriting an apparent-empty failure.
- Current goal targets can change. Existing check-ins do not freeze the full original goal definition. Review records must snapshot targets, measurement methods and stage outcomes.
- Manager changes already serialize within a tenant. Ordinary assessment reading/draft saving must not take that tenant-wide lock. Short authorization-sensitive reviewer operations need a consistent lock order with existing reporting changes.

## Current scheduler configuration: account evidence

Read-only Render service GETs on 27 November 2026 verified the following metadata. No environment values were retrieved, no job was invoked, and no settings were changed. All three are Starter, `autoDeploy=no`, `suspended=not_suspended`, with build command `pip install -r requirements.txt`.

| Service / ID | Branch | Command | UTC schedule | Reuse assessment |
|---|---|---|---|---|
| hrmis-saas-evidence-cron / `crn-db2tc1p42hec73fre5fg` | `ops/evidence-worker-cron` | `python signature_evidence_worker.py --once` | `*/5 * * * *` | No: evidence queue and separate release branch |
| hrmis-saas-leave-accruals / `crn-da4n1149v7es738mds3g` | `main` | `flask --app run.py leave-accruals` | `15 1 * * *` | No: leave-ledger responsibility and daily cadence |
| hrmis-saas-signature-expiries / `crn-dab2ua7avr4c73ekn0lg` | `main` | `flask --app run.py signature-expiries` | `5 * * * *` | Candidate compute only; current command exclusively expires signatures |

The repository Render blueprint is not a complete representation of these live cron services. Applying it is not part of this work. This audit did not re-audit production deployment identity, API/DB capacity, Vercel permissions, invoices or production data. Previously established deployment holds were not changed. No claim of new production workflow verification is made.

## Validation and next step

Executed existing backend tests for goals, notifications, onboarding task notifications and form drafts: **14 passed, 34 warnings, 10.26 seconds**. Tests used the testing configuration, existing Python environment and disposable test fixtures, not production. SQLite teardown reports the existing circular-FK warning; this run is not PostgreSQL migration/concurrency certification.

See [the concrete schema and permission proposal](performance-assessment-design.md). Assessment implementation remains approval-gated; see [delivery status](performance-assessment-implementation-report.md).
