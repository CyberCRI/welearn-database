import io
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import ClassVar
from unittest import TestCase, skipUnless
from uuid import uuid4

import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from welearn_database.data.models import Base, LLMImpactRun

UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[1]
RUN_TABLE = Base.metadata.tables["user_related.llm_impact_run"]
STATE_TABLE = Base.metadata.tables["user_related.llm_impact_sync_state"]
TABLES = [STATE_TABLE, RUN_TABLE]


def migration_scripts() -> ScriptDirectory:
    config = Config()
    config.set_main_option("script_location", str(ROOT / "welearn_database/alembic"))
    return ScriptDirectory.from_config(config)


class TestImpactMigrationOffline(TestCase):
    def test_single_head_and_reversible_offline_sql(self):
        scripts = migration_scripts()
        self.assertEqual(scripts.get_heads(), ["1_7_0"])
        revision = scripts.get_revision("1_7_0")
        self.assertEqual(revision.down_revision, "1_6_1")
        output = io.StringIO()
        context = MigrationContext.configure(
            dialect_name="postgresql",
            opts={"as_sql": True, "output_buffer": output},
        )
        with Operations.context(context):
            revision.module.upgrade()
            revision.module.downgrade()
        sql = output.getvalue()
        self.assertLess(
            sql.index("CREATE TABLE user_related.llm_impact_sync_state"),
            sql.index("CREATE TABLE user_related.llm_impact_run"),
        )
        self.assertLess(
            sql.index("DROP TABLE user_related.llm_impact_run"),
            sql.index("DROP TABLE user_related.llm_impact_sync_state"),
        )


@skipUnless(
    os.getenv("WELEARN_TEST_POSTGRES_URL"),
    "Set WELEARN_TEST_POSTGRES_URL to a disposable PostgreSQL server with CREATEDB",
)
class TestImpactPostgres(TestCase):
    admin: ClassVar[sa.Engine]
    engine: ClassVar[sa.Engine]
    database_name: ClassVar[str]
    revision: ClassVar[ModuleType]

    @classmethod
    def setUpClass(cls):
        url = make_url(os.environ["WELEARN_TEST_POSTGRES_URL"])
        cls.admin = sa.create_engine(url, isolation_level="AUTOCOMMIT")
        cls.addClassCleanup(cls.admin.dispose)
        cls.database_name = f"welearn_impact_test_{uuid4().hex}"
        with cls.admin.connect() as connection:
            connection.execute(sa.text(f'CREATE DATABASE "{cls.database_name}"'))
        cls.addClassCleanup(cls.drop_database)
        cls.engine = sa.create_engine(url.set(database=cls.database_name))
        cls.addClassCleanup(cls.engine.dispose)
        cls.revision = migration_scripts().get_revision("1_7_0").module

    @classmethod
    def drop_database(cls):
        with cls.admin.connect() as connection:
            connection.execute(sa.text(f'DROP DATABASE "{cls.database_name}"'))

    def setUp(self):
        self.connection = self.engine.connect()
        self.addCleanup(self.connection.close)
        transaction = self.connection.begin()
        self.addCleanup(transaction.rollback)
        self.connection.execute(sa.text("SET LOCAL TIME ZONE 'UTC'"))
        self.connection.execute(sa.schema.CreateSchema("user_related"))
        # Only the existing FK target is needed; no application database is used.
        self.users = sa.Table(
            "inferred_user",
            sa.MetaData(),
            sa.Column("id", sa.Uuid(), primary_key=True),
            schema="user_related",
        )
        self.users.create(self.connection)
        self.migrate("upgrade")
        self.now = datetime(2026, 12, 14, 12, tzinfo=UTC)
        self.coverage = self.now - timedelta(days=14)
        self.source_id = uuid4()
        self.user_id = uuid4()
        self.connection.execute(self.users.insert().values(id=self.user_id))
        self.connection.execute(
            STATE_TABLE.insert().values(**self.source_values(id=self.source_id))
        )

    def migrate(self, direction: str):
        context = MigrationContext.configure(self.connection)
        with Operations.context(context):
            getattr(self.revision, direction)()

    def source_values(self, **overrides: object) -> dict[str, object]:
        return {
            "id": uuid4(),
            "source_endpoint": "https://api.smith.langchain.com",
            "project_id": uuid4(),
            "environment": "test",
            "coverage_started_at": self.coverage,
            **overrides,
        }

    def run_values(self, **overrides: object) -> dict[str, object]:
        values: dict[str, object] = {
            "run_id": uuid4(),
            "source_id": self.source_id,
            "trace_id": uuid4(),
            "operation": "chat",
            "principal_kind": "account",
            "inferred_user_id": self.user_id,
            "attribution_status": "valid",
            "started_at": self.now,
            "ended_at": self.now + timedelta(seconds=1),
            "model_has_error": False,
            "normalization_version": 1,
        }
        for metric in ("energy_kwh", "gwp_kgco2e", "water_l"):
            values.update(
                {
                    f"{metric}_status": "available",
                    f"{metric}_min": Decimal("1e-50"),
                    f"{metric}_max": Decimal("3e-50"),
                }
            )
        return {**values, **overrides}

    def assert_rejected(self, statement):
        with self.assertRaises(IntegrityError), self.connection.begin_nested():
            self.connection.execute(statement)

    def test_migration_round_trip_preserves_existing_users(self):
        self.connection.execute(RUN_TABLE.insert().values(**self.run_values()))
        self.migrate("downgrade")
        self.assertEqual(
            sa.inspect(self.connection).get_table_names(schema="user_related"),
            ["inferred_user"],
        )
        self.assertEqual(
            self.connection.scalar(sa.select(self.users.c.id)), self.user_id
        )
        self.migrate("upgrade")
        self.assertEqual(
            self.connection.scalar(
                sa.select(sa.func.count()).select_from(LLMImpactRun)
            ),
            0,
        )

    def test_models_match_migration_including_constraints_and_indexes(self):
        expected = sa.MetaData()
        self.users.to_metadata(expected)
        for table in TABLES:
            table.to_metadata(expected)
        context = MigrationContext.configure(
            self.connection,
            opts={"include_schemas": True, "compare_server_default": True},
        )
        self.assertEqual(compare_metadata(context, expected), [])
        migration_checks = {
            table.name: sa.inspect(self.connection).get_check_constraints(
                table.name, schema="user_related"
            )
            for table in TABLES
        }
        self.migrate("downgrade")
        expected.create_all(self.connection)
        for table in TABLES:
            self.assertEqual(
                sa.inspect(self.connection).get_check_constraints(
                    table.name, schema="user_related"
                ),
                migration_checks[table.name],
            )

    def test_decimal_ranges_zero_missing_metrics_and_aware_timestamps(self):
        offset = timezone(timedelta(hours=2))
        values = self.run_values(
            started_at=self.now.astimezone(offset),
            ended_at=(self.now + timedelta(seconds=1)).astimezone(offset),
            gwp_kgco2e_status="error",
            gwp_kgco2e_min=None,
            gwp_kgco2e_max=None,
            gwp_kgco2e_issue="source_error",
            water_l_min=Decimal(0),
            water_l_max=Decimal(0),
            warning_codes=["model-approximation"],
            error_codes=["missing_token_usage"],
            diagnostic_issues=["invalid_warnings"],
            model_has_error=True,
        )
        self.connection.execute(RUN_TABLE.insert().values(**values))
        row = self.connection.execute(sa.select(RUN_TABLE)).one()
        self.assertEqual(row.energy_kwh_min, Decimal("1e-50"))
        self.assertEqual(row.energy_kwh_max, Decimal("3e-50"))
        self.assertEqual(row.water_l_min, Decimal(0))
        self.assertEqual(row.gwp_kgco2e_status, "error")
        self.assertIsNone(row.gwp_kgco2e_min)
        self.assertEqual(row.started_at, self.now)
        self.assertEqual(row.started_at.utcoffset(), timedelta(0))
        self.assertIsNotNone(row.first_ingested_at.tzinfo)
        self.assertIsNotNone(row.last_ingested_at.tzinfo)
        self.assertEqual(row.warning_codes, ["model-approximation"])
        self.assertEqual(row.error_codes, ["missing_token_usage"])
        self.assertEqual(row.diagnostic_issues, ["invalid_warnings"])
        self.assertTrue(row.model_has_error)
        self.assert_rejected(RUN_TABLE.insert().values(**values))
        self.connection.execute(
            RUN_TABLE.insert().values(**{**values, "run_id": uuid4()})
        )
        self.assertEqual(
            self.connection.scalar(
                sa.select(sa.func.count()).select_from(LLMImpactRun)
            ),
            2,
        )

    def test_deleted_and_unknown_users_keep_estimates_without_identity(self):
        values = self.run_values()
        self.connection.execute(RUN_TABLE.insert().values(**values))
        self.connection.execute(
            self.users.delete().where(self.users.c.id == self.user_id)
        )
        row = self.connection.execute(sa.select(RUN_TABLE)).one()
        self.assertIsNone(row.inferred_user_id)
        self.assertEqual(row.principal_kind, "account")
        self.assertEqual(row.attribution_status, "valid")
        self.assertEqual(row.energy_kwh_min, values["energy_kwh_min"])
        self.assert_rejected(RUN_TABLE.insert().values(**self.run_values()))
        self.connection.execute(
            RUN_TABLE.insert().values(**self.run_values(inferred_user_id=None))
        )
        self.assertEqual(
            self.connection.scalar(sa.select(sa.func.count()).select_from(self.users)),
            0,
        )
        self.assertEqual(
            self.connection.scalar(
                sa.select(sa.func.count())
                .select_from(LLMImpactRun)
                .where(LLMImpactRun.inferred_user_id.is_not(None))
            ),
            0,
        )

    def test_attribution_constraints_do_not_allow_null_bypasses(self):
        for fields in (
            {"principal_kind": "guest"},
            {"principal_kind": "guest", "inferred_user_id": None},
            {"principal_kind": "unattributed", "inferred_user_id": None},
            {
                "attribution_status": "missing",
                "principal_kind": None,
                "inferred_user_id": None,
            },
            {
                "attribution_status": "invalid",
                "principal_kind": None,
                "inferred_user_id": None,
            },
        ):
            with self.subTest(valid=fields):
                self.connection.execute(
                    RUN_TABLE.insert().values(**self.run_values(**fields))
                )
        for invalid_fields in (
            {"principal_kind": None},
            {"principal_kind": "unknown"},
            {"principal_kind": "unattributed"},
            {"attribution_status": "invalid"},
            {"attribution_status": "missing"},
            {"attribution_status": "unknown"},
            {"attribution_status": "missing", "principal_kind": None},
        ):
            with self.subTest(invalid=invalid_fields):
                self.assert_rejected(
                    RUN_TABLE.insert().values(**self.run_values(**invalid_fields))
                )

    def test_invalid_metric_states_and_ranges_are_rejected_independently(self):
        for metric in ("energy_kwh", "gwp_kgco2e", "water_l"):
            for fields in (
                {"min": None},
                {"max": None},
                {"min": Decimal(-1)},
                {"min": Decimal(2), "max": Decimal(1)},
                {"min": Decimal("NaN"), "max": Decimal("NaN")},
                {"max": Decimal("Infinity")},
                {"min": Decimal("-Infinity")},
                {"status": "missing"},
                {"status": "error", "min": None, "max": None},
                {"status": "invalid", "min": None, "max": None, "issue": "unknown"},
                {"status": "unknown"},
                {"issue": "source_error"},
            ):
                with self.subTest(metric=metric, fields=fields):
                    self.assert_rejected(
                        RUN_TABLE.insert().values(
                            **self.run_values(
                                **{
                                    f"{metric}_{key}": value
                                    for key, value in fields.items()
                                }
                            )
                        )
                    )

    def test_diagnostic_lists_and_temporal_invariants_are_bounded(self):
        for field in ("warning_codes", "error_codes"):
            for codes in (
                [None],
                ["private@example.org"],
                ["valid,another"],
                ["valid\nanother"],
                [""],
                ["UPPERCASE"],
                ["a" * 65],
                [f"code-{n}" for n in range(33)],
            ):
                with self.subTest(field=field, codes=codes):
                    self.assert_rejected(
                        RUN_TABLE.insert().values(**self.run_values(**{field: codes}))
                    )
        for fields in (
            {"diagnostic_issues": ["unknown"]},
            {"diagnostic_issues": [None]},
            {"diagnostic_issues": ["invalid_error"] * 4},
            {"normalization_version": 0},
            {"ended_at": self.now - timedelta(seconds=1)},
            {"first_ingested_at": self.now, "last_ingested_at": self.coverage},
            {"operation": "unknown"},
            {"source_id": uuid4()},
        ):
            with self.subTest(fields=fields):
                self.assert_rejected(
                    RUN_TABLE.insert().values(**self.run_values(**fields))
                )
        self.connection.execute(
            RUN_TABLE.insert().values(
                **self.run_values(
                    warning_codes=["null", "a" * 64, *[f"code-{n}" for n in range(30)]],
                    diagnostic_issues=[
                        "invalid_warnings",
                        "invalid_errors",
                        "invalid_error",
                    ],
                )
            )
        )

    def test_source_isolation_and_sync_state_invariants(self):
        table = STATE_TABLE
        state = self.connection.execute(sa.select(table)).one()
        self.assertIsNone(state.processed_through)
        self.assertIsNone(state.last_success_at)
        self.assertEqual(state.last_outcome, "never")
        for fields in (
            {},
            {"environment": ""},
            {"environment": "invalid environment"},
            {
                "source_endpoint": "https://user:password@example.org",
                "environment": "other",
            },
            {
                "source_endpoint": "https://example.org?token=secret",
                "environment": "other",
            },
            {"environment": "other", "project_id": state.project_id},
        ):
            with self.subTest(source=fields):
                self.assert_rejected(
                    table.insert().values(**self.source_values(**fields))
                )
        self.connection.execute(
            table.insert().values(
                **self.source_values(environment="another-environment")
            )
        )
        update = table.update().where(table.c.id == self.source_id)
        for fields in (
            {"processed_through": self.now},
            {"last_success_at": self.now},
            {"last_outcome": "failed", "last_attempt_at": self.now},
            {"last_outcome": "succeeded", "last_attempt_at": self.now},
            {"last_outcome": "running"},
            {"last_outcome": "other"},
            {"reconciled_from": self.coverage},
            {"reconciled_from": self.now, "reconciled_through": self.coverage},
        ):
            with self.subTest(state=fields):
                self.assert_rejected(update.values(**fields))
        self.connection.execute(
            update.values(last_outcome="running", last_attempt_at=self.now)
        )
        self.connection.execute(
            update.values(
                last_outcome="succeeded",
                processed_through=self.now,
                last_success_at=self.now + timedelta(seconds=1),
                reconciled_from=self.coverage,
                reconciled_through=self.now,
            )
        )
        for fields in (
            {"processed_through": self.coverage - timedelta(seconds=1)},
            {"last_outcome": "failed", "failure_code": "private error"},
            {"reconciled_through": self.now + timedelta(seconds=1)},
        ):
            with self.subTest(after_success=fields):
                self.assert_rejected(update.values(**fields))
        self.connection.execute(
            update.values(
                last_outcome="failed",
                last_attempt_at=self.now + timedelta(minutes=5),
                failure_code="source_unavailable",
            )
        )
        state = self.connection.execute(
            sa.select(table).where(table.c.id == self.source_id)
        ).one()
        self.assertEqual(state.processed_through, self.now)
        self.assertEqual(state.last_success_at, self.now + timedelta(seconds=1))
        self.assertEqual(state.failure_code, "source_unavailable")
        self.connection.execute(RUN_TABLE.insert().values(**self.run_values()))
        self.assert_rejected(table.delete().where(table.c.id == self.source_id))
