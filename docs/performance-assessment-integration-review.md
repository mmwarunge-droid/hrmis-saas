# Controlled performance/profile integration review — 29 November 2026

## Repository state and integration strategy

Fetched main is `ffc721e86498864c966b75fc09fa33d90a0ee31d`. PR #81 began at the expected `04626ecd78d1498428d9a0d87db8f3cab900cbe8`; PR #79 remains OPEN at `8db7d669ad0732a73c523f4414e353e44fdb1611`. Both reported mergeable with successful existing checks. Neither was merged. PR #78's interactive org chart and PR #80's runner correction are in main.

A disposable detached worktree combined these exact heads without publishing a merge. The only conflict was adjacent new imports in `EmployeeDetails.jsx`. Moving the assessment imports below the existing imports on PR #81 resolves this conflict mechanically: a three-way file merge now succeeds and matches the tested combined file. No CSS, permission, backend workflow or header behavior was changed. PR #79 code remains outside PR #81.

Recommended order, requiring separate approval: merge #79 first; fetch main into #81 and verify that the resulting tree matches this rehearsal; rerun CI and authenticated navigation before merging #81. If main or either PR changes, repeat the comparison and affected tests. This rehearsal is not a GitHub merge or a production release.

## Combined validation executed

- Full frontend: **247 passed, 78 files**, 209.69 seconds.
- Relevant backend: **49 passed**, 98.54 seconds, covering assessment workflow/foundation, goals/measurement, employees, org chart and tenant context.
- PostgreSQL 16: **5 passed**, covering the three assessment migration/concurrency tests and two org-chart manager-lock tests. Fresh disposable assessment database; no production connections.
- Actual Flask/PostgreSQL/Redis authenticated multi-actor browser acceptance: **1 complete journey passed**, 2.1 minutes. Administrator MFA; authoring/publication; employee drafts/resume/submission; manager feedback; HR read-only completion; cross-tenant and forged-stage denial; six viewport widths and axe scans; org-chart → employee profile → Performance → Assessments. Added strict 390px profile cover-boundary checks using PR #79's bounded geometry helper, plus My Profile geometry after the employee self-service journey.
- Profile-header browser suite: **27 passed**, 2.4 minutes. Both pages at 320/390/768/1024/1440/1920px, long identities, custom and tenant branding, controls, tabs, smooth-scroll readiness, accessibility and native Chromium 125/150/200% zoom. These header fixtures deliberately intercept APIs; the separate multi-actor journey uses the actual backend.
- Ruff, ESLint, production Vite build and whitespace checks passed. Existing bundle-size and test-library warnings remain.

The first relevant backend attempt loaded an earlier version of the new privacy test using bearer authentication, which this repository does not accept in that scenario. Corrected the fixture to real cookie-based login; isolated privacy test and the complete 49-test rerun passed. No application authentication was weakened. No unresolved local test failure remains.

## Privacy and UI findings

A new persisted-response regression verifies employee list/detail and both nested/flat org-chart API responses contain neither the private answer marker nor assessment response/outcome fields. The authenticated browser also checks that submitted employee and manager answers are absent from those APIs. Assessment answers remain confined to permission- and assignment-scoped performance routes; HR sees completed submissions, never private drafts. Existing cross-tenant and unauthorized-manager tests pass.

Employee profiles retain Goals and add Assessments under Performance. Quantitative target/outcome and qualitative unscored behavior remain covered by goal tests; assessment outcomes do not overwrite operational check-ins. The shared ProfileHeader from #79 and the assessment cards coexist without cover overlap. Only the avatar overlaps the cover boundary.

The assessment UI explicitly says **“Automated deadline reminders are unavailable.”** The authoring screen likewise discloses unscheduled reminders, in-app-only notifications, the 500-employee publication cap and catalogue limits. Browser acceptance now asserts the reminder notice is visible.

## Migrations and release gates

Current main ends at `036_private_form_drafts`; the combined tree has one head, `038_goal_measurement`, following `037_performance_assessments`. No competing revision or migration from #79 exists. Migration 037 adds tenant-scoped assessment tables, composite FKs, supporting unique constraints and dedicated permissions. Migration 038 preserves existing goals/check-ins with quantitative/higher defaults and adds explicit measurement semantics. Populated upgrade, tenant-FK rejection, lossless legacy-only downgrade and refusal to destroy assessment/qualitative history pass.

Remote PostgreSQL 16/18 CI already passed at the original #81 head; the updated head must pass again before merge readiness is finalized. Combined local rehearsal uses PostgreSQL 16; no local PostgreSQL 18 runtime is available. Backend migrations are unchanged by this correction or PR #79.

Production release still requires explicit approval, current deployment-hold verification, a recoverable backup and a reviewed migration window with representative-volume lock/runtime rehearsal. Do not assume an old application understands new qualitative/lower goal semantics. Prefer a compatibility roll-forward after new-style records exist; retain schema/history and never delete records to force downgrade. Code rollback does not reverse submitted records or manager decisions.

Automatic reminders remain unscheduled; assessment email remains disabled. Publication is capped at 500 people (100-person fixture, not a load guarantee); catalogue pagination/search remains limited. Safari/iOS and full screen-reader certification remain outside this evidence. Reopen starts a full new round; reviewer reassignment requires dedicated permission/reason and explicit delegation outside the reporting line.

No production database, employee record, Render/Vercel setting, cron command or deployment hold changed. No new dependency or paid infrastructure: **$0 added fixed recurring cost**. Final updated-head CI links and commit identity are recorded in PR #81. Stop for explicit approval before merging.
