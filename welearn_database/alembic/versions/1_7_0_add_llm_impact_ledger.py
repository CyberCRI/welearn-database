"""add the model-run environmental impact ledger and synchronization state

Revision ID: 1_7_0
Revises: 1_6_1
Create Date: 2026-12-14

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "1_7_0"
down_revision = "1_6_1"
branch_labels = None
depends_on = None

SCHEMA = "user_related"


def upgrade() -> None:
    op.create_table(
        "llm_impact_sync_state",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("source_endpoint", sa.String(512), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("environment", sa.String(64), nullable=False),
        sa.Column("coverage_started_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("processed_through", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column(
            "last_outcome", sa.String(16), nullable=False, server_default="never"
        ),
        sa.Column("failure_code", sa.String(64), nullable=True),
        sa.Column("reconciled_from", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("reconciled_through", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.UniqueConstraint("environment", name="llm_impact_sync_environment_key"),
        sa.UniqueConstraint(
            "source_endpoint", "project_id", name="llm_impact_sync_source_project_key"
        ),
        sa.CheckConstraint(
            "length(environment) BETWEEN 1 AND 64",
            name="llm_impact_sync_environment_check",
        ),
        sa.CheckConstraint(
            "environment ~ '^[a-zA-Z0-9_-]{1,64}$' "
            "AND source_endpoint ~ '^https?://[^/]+$' "
            "AND source_endpoint !~ '[@?#[:space:]]'",
            name="llm_impact_sync_source_check",
        ),
        sa.CheckConstraint(
            "processed_through IS NULL OR processed_through >= coverage_started_at",
            name="llm_impact_sync_coverage_check",
        ),
        sa.CheckConstraint(
            "(processed_through IS NULL) = (last_success_at IS NULL)",
            name="llm_impact_sync_checkpoint_check",
        ),
        sa.CheckConstraint(
            "(last_outcome = 'never' AND last_attempt_at IS NULL "
            "AND last_success_at IS NULL AND failure_code IS NULL) OR "
            "(last_attempt_at IS NOT NULL AND ("
            "(last_outcome = 'running' AND failure_code IS NULL) OR "
            "(last_outcome = 'succeeded' AND failure_code IS NULL "
            "AND last_success_at IS NOT NULL AND last_success_at >= last_attempt_at) OR "
            "(last_outcome = 'failed' AND failure_code IS NOT NULL)))",
            name="llm_impact_sync_outcome_check",
        ),
        sa.CheckConstraint(
            "failure_code IS NULL OR failure_code ~ '^[a-z][a-z0-9_-]{0,63}$'",
            name="llm_impact_sync_failure_code_check",
        ),
        sa.CheckConstraint(
            "(reconciled_from IS NULL AND reconciled_through IS NULL) OR "
            "(reconciled_from IS NOT NULL AND reconciled_through IS NOT NULL "
            "AND reconciled_from >= coverage_started_at "
            "AND reconciled_through >= reconciled_from "
            "AND processed_through IS NOT NULL "
            "AND reconciled_through <= processed_through)",
            name="llm_impact_sync_reconciliation_check",
        ),
        schema=SCHEMA,
    )
    op.create_table(
        "llm_impact_run",
        sa.Column("run_id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("trace_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.String(32), nullable=False),
        sa.Column("principal_kind", sa.String(16), nullable=True),
        sa.Column("inferred_user_id", sa.Uuid(), nullable=True),
        sa.Column("attribution_status", sa.String(16), nullable=False),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("ended_at", sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column(
            "first_ingested_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "last_ingested_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("model_has_error", sa.Boolean(), nullable=False),
        sa.Column("normalization_version", sa.SmallInteger(), nullable=False),
        *(
            column
            for metric in ("energy_kwh", "gwp_kgco2e", "water_l")
            for column in (
                sa.Column(f"{metric}_status", sa.String(16), nullable=False),
                sa.Column(f"{metric}_min", sa.Numeric(), nullable=True),
                sa.Column(f"{metric}_max", sa.Numeric(), nullable=True),
                sa.Column(f"{metric}_issue", sa.String(32), nullable=True),
            )
        ),
        sa.Column(
            "warning_codes",
            postgresql.ARRAY(sa.String()),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "error_codes",
            postgresql.ARRAY(sa.String()),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "diagnostic_issues",
            postgresql.ARRAY(sa.String()),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            [f"{SCHEMA}.llm_impact_sync_state.id"],
            name="llm_impact_run_source_id_fkey",
        ),
        sa.ForeignKeyConstraint(
            ["inferred_user_id"],
            [f"{SCHEMA}.inferred_user.id"],
            name="llm_impact_run_inferred_user_id_fkey",
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "ended_at >= started_at AND last_ingested_at >= first_ingested_at",
            name="llm_impact_run_timestamps_check",
        ),
        sa.CheckConstraint(
            "normalization_version >= 1",
            name="llm_impact_run_version_check",
        ),
        sa.CheckConstraint(
            "operation IN ('chat', 'file_extraction', 'syllabus', "
            "'syllabus_feedback', 'read', 'read_outline', 'ideas', "
            "'selection', 'adaptation', 'verification')",
            name="llm_impact_run_operation_check",
        ),
        sa.CheckConstraint(
            "(attribution_status = 'valid' AND principal_kind IS NOT NULL AND ("
            "principal_kind IN ('account', 'guest') OR "
            "(principal_kind = 'unattributed' AND inferred_user_id IS NULL))) OR "
            "(attribution_status IN ('missing', 'invalid') "
            "AND principal_kind IS NULL AND inferred_user_id IS NULL)",
            name="llm_impact_run_attribution_check",
        ),
        *(
            sa.CheckConstraint(
                f"({metric}_status = 'available' AND {metric}_min IS NOT NULL "
                f"AND {metric}_max IS NOT NULL AND {metric}_issue IS NULL "
                f"AND {metric}_min >= 0 AND {metric}_max >= {metric}_min "
                f"AND CAST({metric}_max AS TEXT) NOT IN ('NaN', 'Infinity', '-Infinity')) OR "
                f"({metric}_status IN ('missing', 'error', 'invalid') "
                f"AND {metric}_min IS NULL AND {metric}_max IS NULL "
                f"AND {metric}_issue IS NOT NULL AND {metric}_issue IN ("
                "'missing_ecologits', 'invalid_ecologits', 'missing_metric', "
                "'source_error', 'invalid_metric', 'unsupported_unit', "
                "'invalid_value', 'invalid_range'))",
                name=f"llm_impact_run_{metric}_estimate_check",
            )
            for metric in ("energy_kwh", "gwp_kgco2e", "water_l")
        ),
        *(
            sa.CheckConstraint(
                f"cardinality({field}) <= 32 "
                f"AND COALESCE(array_ndims({field}), 1) = 1 "
                f"AND array_position({field}, NULL) IS NULL "
                f"AND array_to_string({field}, '') !~ '[^a-z0-9_-]' "
                f"AND (cardinality({field}) = 0 OR array_to_string({field}, ',') "
                "~ '^[a-z][a-z0-9_-]{0,63}(,[a-z][a-z0-9_-]{0,63})*$')",
                name=f"llm_impact_run_{field}_check",
            )
            for field in ("warning_codes", "error_codes")
        ),
        sa.CheckConstraint(
            "cardinality(diagnostic_issues) <= 3 "
            "AND COALESCE(array_ndims(diagnostic_issues), 1) = 1 "
            "AND array_position(diagnostic_issues, NULL) IS NULL "
            "AND diagnostic_issues <@ "
            "ARRAY['invalid_warnings', 'invalid_errors', 'invalid_error']::varchar[]",
            name="llm_impact_run_diagnostic_issues_check",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "llm_impact_run_user_started_idx",
        "llm_impact_run",
        ["inferred_user_id", "started_at"],
        schema=SCHEMA,
    )
    op.create_index(
        "llm_impact_run_source_ended_idx",
        "llm_impact_run",
        ["source_id", "ended_at"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index(
        "llm_impact_run_source_ended_idx", table_name="llm_impact_run", schema=SCHEMA
    )
    op.drop_index(
        "llm_impact_run_user_started_idx", table_name="llm_impact_run", schema=SCHEMA
    )
    op.drop_table("llm_impact_run", schema=SCHEMA)
    op.drop_table("llm_impact_sync_state", schema=SCHEMA)
