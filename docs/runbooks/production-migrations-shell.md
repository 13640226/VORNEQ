# Production migrations via Render Shell

Status: active since 2026-10-26. Owner decisions recorded in the platform review.

## Why this path exists

- `vorneq-production-db` blocks all internet traffic (PostgreSQL inbound IP rules empty, 2026-10-26).
- GitHub Actions can no longer reach Production. These workflows are disabled:
  `migrate-production.yml`, `inspect-production-migration-preflight.yml`,
  `inspect-production-db-identity.yml`, `inspect-database-identity.yml`.
- The VORNEQ web service has **no Pre-Deploy Command**. Deploys never run migrations
  (also enforced for `render.yaml` by `apps/core/tests/test_render_blueprint.py`).
- Migrations run only from the Render **Shell** of the VORNEQ service, which reaches the
  database over Render's internal network.

Render One-Off Jobs are API-only and are not used here.

## Rules

1. Every step needs a separate, explicit owner approval in writing:
   deploy, preflight, apply. Approval of one step never covers the next. Where and how to
   write it: `docs/governance/FREIGABEORDNUNG_V1.md`, sections 2 and 5.
2. Never print or paste `DATABASE_URL`, passwords or tokens.
3. The Shell runs inside the **currently deployed** build. A new migration is available
   only after the commit that contains it has been deployed.
4. Prefer backward-compatible migrations (add nullable columns first, use them later),
   because code is live before `migrate` runs. Use Render maintenance mode if not.

## Order for a commit that contains migrations

1. Merge the PR.
2. Deploy the commit (owner approval). Check the live commit and `/health/`.
   The deploy run ends with a notice about `schema_all_apps`. `MIGRATION FEHLT` is expected
   here and means: go on with step 3 now. The run itself stays green.
3. Run **Preflight** (below). Read-only.
4. Owner reviews the Preflight output and approves Apply.
5. Run **Apply** (below).
6. Check `/health/` and record the result.

## Ledger migrations are always listed as open

The preflight and `migrate --plan` show every migration of `ai_ledger` as open, seen on
Staging and Production on 2027-01-02. These tables live in a separate database, and the
router keeps them out of this one. They are not part of a release:

- Apply by name: `python manage.py migrate <app> <migration>`.
- Do not use `migrate --noinput` without an app. Tested locally, it creates no ledger table
  here, but it records the ledger migrations as applied.
- `migrate --check` therefore always fails. Use `showmigrations <app>` and
  `schema_all_apps` in `/health/` instead.

## Preflight (read-only)

Dashboard: VORNEQ, then Shell. Paste as one line:

```sh
export DJANGO_SETTINGS_MODULE=config.settings_render VORNEQ_ALLOW_INSPECT_MIGRATION_PREFLIGHT=yes VORNEQ_INSPECT_MIGRATION_PREFLIGHT_LABEL="Production Migration Preflight" && python manage.py shell -c "from django.db import connection; c=connection.cursor(); c.execute('select current_database()'); print('DB:', c.fetchone()[0])" && python manage.py migration_preflight && python manage.py inspect_migration_preflight && python manage.py migrate --plan
```

Expected:

- `DB: vorneq_production_db`
- `Migration preflight passed: history is consistent and no conflicts were detected.`
- `RESULT: SAFE`
- `migrate --plan` lists the expected migrations and those of `ai_ledger`, nothing else

Stop if any line differs, if a traceback appears, or if `DB:` is not `vorneq_production_db`.

Verified on 2026-10-26 20:03 (instance 754b2, commit 5ed0397): all four lines as expected,
no pending migrations.

## Apply (only after a separate approval of the Preflight output)

Apply each migration by name. The command in the next section is the tested pattern:
change commit, database, app and migration. It stops before any change if the commit,
the database or the plan differs.

Expected: `DB: vorneq_production_db`, `Applying ... OK` for this migration only, and
`[X]` in `showmigrations`.

## One additive migration, with limits: `research.0001_initial`

For the change in PR #969. It creates two tables and one foreign key to `core_identity`
and changes no existing row. Do it on Staging first, then on Production. The rules above
apply: deploy, preflight and apply each need their own approval.

Only this migration is applied, and PostgreSQL gives up instead of waiting for a lock. If it
gives up, the whole migration is undone.

**Until it is applied,** do not delete an Identity in the Django administration. It fails
with error 500, because Django looks into the missing table. Nothing is deleted then.

Before Production: note the time of the latest backup shown by Render.

Preflight (read-only). `<SHA>` is the approved commit, `<DB>` is `vorneq_production_db`,
or on Staging the name that `/health/` of Staging shows:

```sh
export DJANGO_SETTINGS_MODULE=config.settings_render
[ "$RENDER_GIT_COMMIT" = "<SHA>" ] && echo SHA-OK && \
python manage.py shell -c "from django.db import connection as x; c=x.cursor(); c.execute('select current_database()'); n=c.fetchone()[0]; print('DB:', n); assert n == '<DB>'" && \
python manage.py migration_preflight && \
python manage.py migrate research 0001_initial --plan && echo DONE || echo STOP
```

Expected:

- `SHA-OK`, `DB: <DB>` and at the end `DONE`
- open: `research.0001_initial` and the migrations of `ai_ledger`, nothing else
- the plan at the end names only `research.0001_initial`

Stop if anything differs. `inspect_migration_preflight` knows only older migrations, so its
`RESULT: SAFE` says nothing about this one.

Apply (only after a separate approval of the preflight output):

```sh
export DJANGO_SETTINGS_MODULE=config.settings_render
[ "$RENDER_GIT_COMMIT" = "<SHA>" ] && echo SHA-OK && \
python manage.py shell -c "from django.db import connection as x; c=x.cursor(); c.execute('select current_database()'); n=c.fetchone()[0]; print('DB:', n); assert n == '<DB>'" && \
[ "$(python manage.py migrate research 0001_initial --plan | grep -E '^[a-z_]+\.[0-9]')" = "research.0001_initial" ] && echo PLAN-OK && \
PGOPTIONS="-c lock_timeout=5s -c statement_timeout=60s" python manage.py migrate research 0001_initial --noinput && \
python manage.py showmigrations research && echo DONE || echo STOP
```

Expected: `SHA-OK`, `DB: <DB>`, `PLAN-OK`, `Applying research.0001_initial... OK`,
`[X] 0001_initial` and `DONE`. After up to ten minutes `/health/` shows
`schema_all_apps: ok`. Then rebuild the cron job `vorneq-conversations-purge`: open
"Deploys" and press "Manual Build". Do not press "Trigger Run"; it would delete expired data
at once. `privacy_purge --dry-run` in the Shell must end without error and without `research_tables=missing`.

If it stops with `canceling statement due to lock timeout`, nothing was changed. Find out
what holds the lock before another attempt.

Going back: deploy the previous commit and keep the tables; the older code works with them.
Never run `migrate research zero`. It deletes all projects.

Done on 2027-01-02 with commit `f1486ae7`, by the owner in the Render Shell: first Staging,
then Production, each without an error. The case of a held lock was tested only locally, on a
disposable PostgreSQL 16.

## Two additive migrations with a short window: `marketplace.0003` and `core.0012`

For the change in PR #967. They create two tables and one empty column in `core_entitlement`
and change no existing row. Do it on Staging first, then on Production. Deploy, preflight,
apply and backfill each need their own approval.

**The window.** The Shell only has the deployed code, so the deploy comes first. From that
moment until the migration is applied, profile, product page and download answer signed-in
people with error 500. Visitors, the home page and the market list work. `/health/` keeps
answering 200 with `status: ok`; only `schema_all_apps` says `missing_table`. A green deploy run
and a green smoke test therefore do not show that the migration is missing. Without the
migration these pages stay broken: go on at once, or deploy the previous commit again.

Keep the window short: choose a quiet hour, open the Shell right after the deploy run is
green and have both commands below ready with their values filled in. On Production the owner
can write the approvals for preflight and apply before the deploy, each naming the commit.
The commands stop by themselves if commit, database or plan differ.

Before Production: everything below finished on Staging, and the time of the latest backup
shown by Render is noted.

Preflight (read-only):

```sh
export DJANGO_SETTINGS_MODULE=config.settings_render
[ "$RENDER_GIT_COMMIT" = "<SHA>" ] && echo SHA-OK && \
python manage.py shell -c "from django.db import connection as x; c=x.cursor(); c.execute('select current_database()'); n=c.fetchone()[0]; print('DB:', n); assert n == '<DB>'" && \
python manage.py migration_preflight && \
python manage.py migrate core 0012_product_release --plan && echo DONE || echo STOP
```

Expected: `SHA-OK`, `DB: <DB>`, a plan that names only `marketplace.0003_product_release` and
`core.0012_product_release`, and `DONE`. The list above the plan also shows `ai_ledger`.

Apply:

```sh
export DJANGO_SETTINGS_MODULE=config.settings_render
[ "$RENDER_GIT_COMMIT" = "<SHA>" ] && echo SHA-OK && \
python manage.py shell -c "from django.db import connection as x; c=x.cursor(); c.execute('select current_database()'); n=c.fetchone()[0]; print('DB:', n); assert n == '<DB>'" && \
case "$(python manage.py migrate core 0012_product_release --plan | grep -E '^[a-z_]+\.[0-9]' | tr '\n' ' ')" in "marketplace.0003_product_release core.0012_product_release "|"core.0012_product_release ") echo PLAN-OK;; *) false;; esac && \
PGOPTIONS="-c lock_timeout=5s -c statement_timeout=60s" python manage.py migrate core 0012_product_release --noinput && \
python manage.py showmigrations marketplace core | grep -E 'marketplace|core|0003_product_release|0012_product_release' && echo DONE || echo STOP
```

Expected: `PLAN-OK`, `Applying ... OK` for both, `[X]` in front of both and `DONE`. Then open
the profile page while signed in. `schema_all_apps` needs up to ten minutes to say `ok`.

If it stops with `canceling statement due to lock timeout`, the first migration may already be
applied. Nothing is half done: run the same command again. It accepts that case.
Run after a full success it ends with `STOP` and without `PLAN-OK`, because nothing is left to do;
`python manage.py showmigrations marketplace core` tells the two cases apart.

Backfill, after the window and without hurry. First the report, which changes nothing:

```sh
python manage.py backfill_product_releases
```

It lists products whose approval or file is missing. Read the report, then, with its own
approval, add `--apply`. Access that people already have stays. `file never verified, needs a
review` is expected for every old product. If it says `file not readable`, stop and find out
where the files are.

Last, rebuild the cron job `vorneq-conversations-purge` ("Deploys", "Manual Build") on the same
day, before 03:17 UTC. Its old build does not know the new tables.

Going back: deploy the previous commit and keep the tables; the older code works with them,
with the old fault that a buyer gets 404 after a text change. Do not reverse the migrations.
After every return to the new code run the backfill again, first as a report.

Done on 2027-01-02 with commit `80ce35ed`, by the owner in the Render Shell: first Staging,
then Production, each without an error. On Staging the backfill report said `would create: 0`,
so `--apply` was not needed. The Production report was not recorded. On Staging a trial with
temporary data, undone at the end, covered review, approval, buyer download and a text change.
Tested only locally: a held lock, wrong commit and database, and the same trial against an
imitation of S3.

## Restoring the GitHub path

Only with a new owner decision: add a network path from GitHub Actions to the database
(inbound IP rule) and re-enable the four workflows with `gh workflow enable`.
