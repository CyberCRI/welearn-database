# WeLearn Database

This repository contains the database schema and sample data for the WeLearn application, an online learning platform.

## Pypi Package
You can install this pacakge via pypi :

```bash
pip install welearn-database
```
or you can read pypi page [here](https://pypi.org/project/welearn-database/)

## Environment Variables
Before running the application, make sure to set the following environment variables:
```
PG_USER=<pg user>
PG_PASSWORD=<pg password>
PG_HOST=<pg address>
PG_PORT=<pg port, 5432 by default>
PG_DB=<pg database name>
PG_DRIVER=<driver to use, pg default is : postgresql+psycopg2>
PG_SCHEMA=document_related,corpus_related,user_related,agent_related
LOG_LEVEL=INFO
LOG_FORMAT=[%(asctime)s][%(name)s][%(levelname)s] - %(message)s
```

## Versioning rules
Versioning is important for this package since it's used to follow alembic revision. The general idea is ‘semantic revision’, but slightly adapted:


- MAJOR version: When a major modification has taken place involving a fundamental change to the architecture that completely breaks compatibility, such as the removal or addition of a central table or schema, such as `welearn_document` or `document_related`
- MINOR version: when non-central tables or schemas are added/modified or if different alembic branches are merged (easier to fix like that than discussing about who have the first version)
- PATCH: when columns are added to tables, views are created, values are added to an enumeration, or constraints are modified


## Release Workflow
A schema change goes from code to the prod database in seven steps. The commands for steps 3 and 7 are in [Database Migrations](#database-migrations).

1. **Change the code.** On a feature branch, edit the models in `welearn_database/data/models`.
2. **Write the Alembic migration.** Add one revision for the release in `welearn_database/alembic/versions`. Name its id after the version with underscores, and point `down_revision` at the previous one:
   ```bash
   poetry run alembic revision -m "add my table" --rev-id 1_5_8
   # creates welearn_database/alembic/versions/1_5_8_add_my_table.py
   ```
   `--autogenerate` can draft it from the models, but it ignores indexes and compares against the database in `.env`, so always read and fix the result. Test `upgrade` then `downgrade` on a local database (`welearn-fullstack`, `scripts/bootstrap-db.sh`). `poetry run alembic heads` must show a single head. Open the PR and get it merged on `main`.
3. **Update the dev databases.** On Azure dev, preview the SQL with `--sql`, then run `alembic -x env=dev upgrade <revision>` (VPN on). On Scaleway dev, generate the SQL and run it in pgAdmin (see [Scaleway dev](#scaleway-dev-run-the-sql-in-pgadmin)). If the change only adds tables or columns, the API already deployed on dev keeps working. If it renames or drops something, deploy the matching API at the same time.
4. **Tag a `.dev` version and make a pre-release.**
   - In `pyproject.toml`, set `version = "1.5.8.dev0"` and merge it on `main`.
   - Create a GitHub release with the same tag (`1.5.8.dev0`) on `main`, with "Set as a pre-release" checked.
   - Pushing the tag runs the workflow, which publishes the package to PyPI. Every push also publishes to TestPyPI.
   - PyPI normalizes the version: a tag `1.5.7.dev` is published as `1.5.7.dev0`.
5. **Validate in dev.**
   - In the API, pin the exact pre-release, `welearn-database = "1.5.8.dev0"`, then run `poetry lock`. A caret constraint like `^1.5.7` never picks up a `.dev` version.
   - Deploy on dev and test the feature.
   - If you need a fix, publish `1.5.8.dev1` the same way. If the migration itself changed, run `downgrade` then `upgrade` on dev again.
6. **Tag the prod version, coordinated with the API.**
   - Set `version = "1.5.8"` (no `.dev`), merge it, and create a normal GitHub release (not a pre-release) tagged `1.5.8`.
   - In the API, a PR moves the dependency to `^1.5.8`.
   - Agree with the API team on when it goes out: that PR must not reach an environment whose database hasn't been migrated (step 7).
7. **Update the prod database.**
   - Migrate staging first, then prod. Both are on Azure; Scaleway only has a dev environment for now.
   - Make sure a recent backup exists, then preview with `--sql` and run `alembic -x env=<staging|prod> upgrade <revision>`. For `prod`, `env.py` asks you to type the environment name before it goes on.
   - After that, deploy the API version that uses the new schema.

## Database Migrations
Migrations are Alembic revisions in `welearn_database/alembic/versions`. Run them from a clone of this repository, after `poetry install`, not from the package installed from PyPI.

### Setup
- Create one file per environment at the root of the repository, copied from `.env.example`: `.env.dev`, `.env.staging`, `.env.prod`. Only `PG_HOST`, `PG_DB` and the credentials change between them. `PG_DB` is the database name (the API calls it `PG_DATABASE`).
- These files are git-ignored. Keep them private with `chmod 600 .env.*`.
- Pick the database with `-x env=<name>`, which loads `.env.<name>`. The flag goes before the subcommand: `poetry run alembic -x env=staging current`. The file's values override variables exported in your shell.
- Without `-x env`, `env.py` loads `.env` (handy for a local database), and a variable already exported in your shell wins. Check that `env | grep PG_` prints nothing, or only the values you expect.
- The dev and staging databases need the VPN.
- The Scaleway database isn't reachable from your machine, so it has no `.env` file. See [Scaleway dev](#scaleway-dev-run-the-sql-in-pgadmin).

### Check where the database is
```bash
poetry run alembic -x env=dev current   # revision the database is at
poetry run alembic heads                # latest revision in this repository
poetry run alembic history              # full chain
```
`env.py` prints the target first, for example `Target: staging -> <host>/welearn_datastack_staging`. For `prod`, or a host with `prod` in its name, it asks you to type the environment name before it connects.

The staging database has no `alembic_version` table yet, so `current` prints no revision there. Before its first `upgrade`, check which revision its schema matches and record it with `poetry run alembic -x env=staging stamp <revision>`. `stamp` changes nothing but `alembic_version`.

### Preview the SQL (`--sql`, nothing is applied)
```bash
poetry run alembic -x env=dev upgrade 1_5_6:1_5_7 --sql > 1_5_7.sql
```
- Offline mode only writes the SQL out. It doesn't connect to the database, doesn't change it, and doesn't update `alembic_version`. The SQL is the same for every environment, so any `-x env` works.
- It needs a `from:to` range, because it can't read the database's current revision.
- If you see `-- Running upgrade 1_5_6 -> 1_5_7` followed by SQL, nothing was applied.
- If you run the file by hand (psql, DBeaver…), it ends with `UPDATE alembic_version …`. That table lives in the `public` schema.

### Apply the migration
```bash
poetry run alembic -x env=staging upgrade 1_5_7   # or: upgrade head
poetry run alembic -x env=staging current         # should print 1_5_7
```
- Upgrading to a named revision runs only what you expect.
- A real run logs `INFO … Running upgrade 1_5_6 -> 1_5_7, …` and prints no SQL.

### Roll back
```bash
poetry run alembic -x env=staging downgrade 1_5_6
```
This runs the revision's `downgrade()`. For `1_5_7`, that drops the `feature`, `thread` and `guest_feature_usage` tables.

### Scaleway dev: run the SQL in pgAdmin
The Scaleway database is only reachable from inside the cluster, so Alembic can't connect to it. Generate the SQL locally and run it in the cluster's pgAdmin:
1. In pgAdmin, check where the database is:
   ```sql
   SELECT version_num FROM public.alembic_version;
   ```
2. Generate the SQL from that revision to the target one. Nothing connects: `-x env=dev` only fills in the URL Alembic needs.
   ```bash
   poetry run alembic -x env=dev upgrade 1_5_6:1_5_7 --sql > 1_5_7.sql
   ```
3. Read the file, then paste it into pgAdmin's Query Tool on the Scaleway database and run it. It is wrapped in `BEGIN;` … `COMMIT;`, so it applies fully or not at all, and it ends with `UPDATE public.alembic_version …`.
4. Run the query from step 1 again: it should print the target revision.

To roll back, generate the downgrade the same way, with the range reversed: `poetry run alembic -x env=dev downgrade 1_5_7:1_5_6 --sql > 1_5_7_down.sql`.

### Order across environments
Migrate dev (Azure with `-x env=dev`, Scaleway through pgAdmin), then staging (`-x env=staging`), then prod (`-x env=prod`). An environment must be migrated before an API version that uses the new tables is deployed there. A migration that only adds tables, like `1_5_7`, doesn't break an older API running on the migrated database.

## Database Schema
The database schema is organized into four main schemas:
- `document_related`: Contains tables related to documents and their metadata.
- `corpus_related`: Contains tables related to corpora and their metadata.
- `user_related`: Contains tables related to users and their profiles.
- `agent_related`: Contains tables related to agents and their interactions.

## Environmental impact ledger

[Revision `1_7_0`](welearn_database/alembic/versions/1_7_0_add_llm_impact_ledger.py)
adds two tables to the existing `user_related` schema. The exported
[ORM models](welearn_database/data/models/environmental_impact.py) are
`LLMImpactRun` and `LLMImpactSyncState`:

```python
from welearn_database.data.models import LLMImpactRun, LLMImpactSyncState
```

### Source and synchronization state

`llm_impact_sync_state` binds a source UUID to a LangSmith endpoint origin
(scheme, host and optional port, without a trailing slash, credentials, query
or fragment), project UUID and environment. Environment is unique: each
environment has one canonical source, not multiple mirrored projects. The
endpoint/project pair is also unique. Treat this binding and its coverage start
as immutable once ingestion begins; do not relabel existing runs by editing it.
No LangSmith credentials are stored.

These timestamps deliberately mean different things:

- `coverage_started_at`: approved beginning of the tracked period, not account
  creation or a claim that historical traces are complete.
- `processed_through`: completion-time boundary of the last fully processed
  incremental window; null before the first successful synchronization.
- `last_success_at`: time the last successful synchronization finished.
- `last_attempt_at`: time the most recent attempt started.
- `reconciled_from` / `reconciled_through`: the last **fully completed**
  reconciliation interval, not a cursor or proof that all older history was
  reconciled. Both are null until reconciliation succeeds.

`last_outcome` is `never`, `running`, `succeeded` or `failed`. A failed attempt
requires a bounded `failure_code` (at most 64 lowercase letters/digits,
underscores or hyphens, starting with a letter), never an exception message.
Failures retain the previous successful checkpoint and freshness timestamp.
The future worker must advance checkpoints and reconciliation bounds only after
processing a whole window successfully; the schema checks consistency, not
the worker's transaction history.

### Model-run records

`llm_impact_run.run_id` is the primary key, so replaying a LangSmith run cannot
create a second contribution. Retries with distinct run IDs remain distinct.
The source foreign key supplies endpoint/project/environment provenance;
the record also keeps trace UUID, operation, model timestamps, model-error flag,
first/last ingestion timestamps and a positive normalization version.
All new timestamps use PostgreSQL `TIMESTAMP WITH TIME ZONE`.

Each of `energy_kwh`, `gwp_kgco2e` and `water_l` has `_status`, `_min`, `_max`
and `_issue` columns. Available estimates require finite, nonnegative, ordered
bounds and no issue. Missing/error/invalid estimates require null bounds and a
bounded issue code, never fabricated zero. Unconstrained `NUMERIC` preserves
small decimal values and range endpoints without imposing a fixed scale.
Metrics remain independent. Warning/error code arrays are limited to 32
bounded codes each; diagnostic issues are allowlisted. There is no raw trace or
EcoLogits JSON, prompt, answer, token usage, email or free-text error column.

The importer must preserve `first_ingested_at` on corrections and explicitly
update `last_ingested_at` on every successful upsert. It must enforce the
normalizer's source/coverage rules before persistence. Indexes support
`(inferred_user_id, started_at)` and `(source_id, ended_at)` queries; no separate
totals table is maintained.

### Identity and deletion policy

`attribution_status` records syntax/contract validity (`valid`, `missing`,
`invalid`), **not** database membership. Only valid attribution carries the
recorded `principal_kind` (`account`, `guest`, `unattributed`).
`inferred_user_id` is the database link for the trace's `welearn_user_id`.

- Before linking, the importer must resolve the UUID against `inferred_user`.
  Unknown/deleted users must be recorded with a null link, never created.
  The foreign key rejects dangling UUIDs rather than silently accepting them.
- Deleting a user applies `ON DELETE SET NULL`: estimates and recorded principal
  kind remain, but the UUID link is cleared. No second copy of that UUID is kept.
- An unlinked account/guest record is not a valid personal contribution, even
  when its attribution syntax was valid. Invalid/missing attribution and the
  `unattributed` principal cannot carry a user link.
- Personal account totals must require a non-null matching user link,
  `attribution_status = 'valid'` and `principal_kind = 'account'`. Historical
  guest calls are not automatically reclassified after account linking.

Late imports and deletion races must use the same policy. If a user disappears
between lookup and insertion, the future importer must retry the affected
transaction with the link cleared, without dropping the estimate or recreating
the user. Overlapping imports must not guess or restore a cleared identity.
Run and trace IDs remain source identifiers; this is unlinking, not a claim of
irreversible anonymization or deletion from LangSmith.

### Migration and verification

This is an additive migration after `1_6_1`; it does not fetch/import any traces.
Downgrading drops both impact tables and their data, but leaves users intact.
Follow the [release workflow](#release-workflow) for the corresponding `1.7.0`
release: migrate each environment before deploying a consumer that uses the
new models. Publishing a package, updating the API dependency and enabling the
worker are separate actions.

Run the existing SQLite suite and offline migration check with:

```bash
poetry run python -m unittest discover -s tests
```

For the PostgreSQL integration tests, explicitly provide a **disposable** local
server URL whose role has `CREATEDB`:

```bash
WELEARN_TEST_POSTGRES_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/postgres \
  poetry run python -m unittest tests.test_environmental_impact -v
```

The tests do not read `.env` or application `PG_*` settings. They create a unique
test database, exercise upgrade/downgrade, model/migration parity, range precision,
source isolation, constraints and deletion, then drop only that database.
PostgreSQL-specific tests are skipped if the URL is absent; CI supplies a
dedicated PostgreSQL 16 service so those checks are required there. SQLite
remains sufficient for the old suite, not for verifying the new ledger's
PostgreSQL array/regex checks or decimal precision.

## How to Use
Data models are defined using SQLAlchemy ORM. You can import the models and use them to interact with the database.
```python
from welearn_database.data.models import WeLearnDocument
```
Every model are accessible there, schema are handled under the hood.
