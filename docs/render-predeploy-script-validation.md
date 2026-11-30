# Render pre-deploy launch correction — 30 November 2026

The Render command containing an inline quoted PGOPTIONS assignment failed before
Flask output. Adding `/usr/bin/env` exposed `env: ‘-c’: No such file or directory`.
The assignment was not preserved as one argument. Move shell syntax into the
version-controlled `backend/predeploy.sh`; configure the existing API with:

```text
/bin/sh /app/predeploy.sh
```

The script changes to its own directory, exports a 5-second PostgreSQL lock timeout
and a 60-second per-statement timeout, then replaces itself with Flask. It does
not retry, seed data, change application behavior, or swallow failures. Render's
existing pre-deploy process remains the only migration executor.

## Executed local validation

- Built the existing backend Dockerfile from approved release eb5a93c plus this
  script, without production credentials; the test containers used an internal
  Docker network with no published database port.
- PostgreSQL 18.7: initialized revision 036 and populated 21 synthetic employees,
  two goals and two check-ins. The actual script upgraded through 037 to 038,
  preserving every pre-existing field. Seven assessment tables were present.
- Successful script/container execution took 3.898 seconds locally. This is not
  a production runtime estimate; production was reported as PostgreSQL 18.4.
- A test Flask executable confirmed the script exports the exact timeout values,
  runs from the backend directory even when invoked elsewhere, and propagates
  exit status 37 unchanged. Automated tests retain success/failure coverage.
- An existing reader blocked migration DDL. The actual script returned nonzero
  on lock timeout (7.619 seconds including container/application startup), left
  revision 036 and zero assessment tables, and succeeded after the synthetic
  blocking transaction ended. No production transaction was canceled.

The Docker base tag is mutable: this validates the release source and actual
script in a rebuilt image, not byte-for-byte identity with a prior Render build.

## Release gates

This correction is separate from the completed UI feature scope. Review and CI
must identify the final release SHA before deployment. Refresh the production
read-only revision/count/lock snapshot, maintenance coordination, PITR eligibility
and deployment holds. Deploy the final approved SHA once using the command above;
do not run a separate Shell migration. Stop on failure, verify database state,
and diagnose before any retry. No production configuration was changed by this
validation.

Verify backend SHA, revision 038 and preserved records before promoting a Ready
Vercel candidate from the same final SHA. The old eb5a93c candidate does not prove
the identity of this correction's candidate. Keep automatic deployment/domain
assignment disabled, cron schedules unchanged and assessment reminders unscheduled.
No additional recurring infrastructure is required.
