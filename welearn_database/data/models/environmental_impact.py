from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
    types,
)
from sqlalchemy.dialects.postgresql import ARRAY, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import Base

if TYPE_CHECKING:
    from .user_related import InferredUser


class LLMImpactSyncState(Base):
    """One canonical source per environment; checkpoints advance on full success."""

    __tablename__ = "llm_impact_sync_state"
    __table_args__ = (
        UniqueConstraint("environment", name="llm_impact_sync_environment_key"),
        UniqueConstraint(
            "source_endpoint", "project_id", name="llm_impact_sync_source_project_key"
        ),
        CheckConstraint(
            "length(environment) BETWEEN 1 AND 64",
            name="llm_impact_sync_environment_check",
        ),
        CheckConstraint(
            "environment ~ '^[a-zA-Z0-9_-]{1,64}$' "
            "AND source_endpoint ~ '^https?://[^/]+$' "
            "AND source_endpoint !~ '[@?#[:space:]]'",
            name="llm_impact_sync_source_check",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "processed_through IS NULL OR processed_through >= coverage_started_at",
            name="llm_impact_sync_coverage_check",
        ),
        CheckConstraint(
            "(processed_through IS NULL) = (last_success_at IS NULL)",
            name="llm_impact_sync_checkpoint_check",
        ),
        CheckConstraint(
            "(last_outcome = 'never' AND last_attempt_at IS NULL "
            "AND last_success_at IS NULL AND failure_code IS NULL) OR "
            "(last_attempt_at IS NOT NULL AND ("
            "(last_outcome = 'running' AND failure_code IS NULL) OR "
            "(last_outcome = 'succeeded' AND failure_code IS NULL "
            "AND last_success_at IS NOT NULL AND last_success_at >= last_attempt_at) OR "
            "(last_outcome = 'failed' AND failure_code IS NOT NULL)))",
            name="llm_impact_sync_outcome_check",
        ),
        CheckConstraint(
            "failure_code IS NULL OR failure_code ~ '^[a-z][a-z0-9_-]{0,63}$'",
            name="llm_impact_sync_failure_code_check",
        ).ddl_if(dialect="postgresql"),
        CheckConstraint(
            "(reconciled_from IS NULL AND reconciled_through IS NULL) OR "
            "(reconciled_from IS NOT NULL AND reconciled_through IS NOT NULL "
            "AND reconciled_from >= coverage_started_at "
            "AND reconciled_through >= reconciled_from "
            "AND processed_through IS NOT NULL "
            "AND reconciled_through <= processed_through)",
            name="llm_impact_sync_reconciliation_check",
        ),
        {"schema": "user_related"},
    )

    id: Mapped[UUID] = mapped_column(
        types.Uuid, primary_key=True, server_default=func.gen_random_uuid()
    )
    source_endpoint: Mapped[str] = mapped_column(String(512), nullable=False)
    project_id: Mapped[UUID] = mapped_column(types.Uuid, nullable=False)
    environment: Mapped[str] = mapped_column(String(64), nullable=False)
    coverage_started_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    processed_through: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    last_attempt_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    last_outcome: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="never"
    )
    failure_code: Mapped[str | None] = mapped_column(String(64))
    reconciled_from: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))
    reconciled_through: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True)
    )


class LLMImpactRun(Base):
    """Normalized model-run facts; a cleared user link must never be guessed."""

    __tablename__ = "llm_impact_run"
    __table_args__ = (
        Index("llm_impact_run_user_started_idx", "inferred_user_id", "started_at"),
        Index("llm_impact_run_source_ended_idx", "source_id", "ended_at"),
        CheckConstraint(
            "ended_at >= started_at AND last_ingested_at >= first_ingested_at",
            name="llm_impact_run_timestamps_check",
        ),
        CheckConstraint(
            "normalization_version >= 1",
            name="llm_impact_run_version_check",
        ),
        CheckConstraint(
            "operation IN ('chat', 'file_extraction', 'syllabus', "
            "'syllabus_feedback', 'read', 'read_outline', 'ideas', "
            "'selection', 'adaptation', 'verification')",
            name="llm_impact_run_operation_check",
        ),
        CheckConstraint(
            "(attribution_status = 'valid' AND principal_kind IS NOT NULL AND ("
            "principal_kind IN ('account', 'guest') OR "
            "(principal_kind = 'unattributed' AND inferred_user_id IS NULL))) OR "
            "(attribution_status IN ('missing', 'invalid') "
            "AND principal_kind IS NULL AND inferred_user_id IS NULL)",
            name="llm_impact_run_attribution_check",
        ),
        *(
            CheckConstraint(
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
            CheckConstraint(
                f"cardinality({field}) <= 32 "
                f"AND COALESCE(array_ndims({field}), 1) = 1 "
                f"AND array_position({field}, NULL) IS NULL "
                f"AND array_to_string({field}, '') !~ '[^a-z0-9_-]' "
                f"AND (cardinality({field}) = 0 OR array_to_string({field}, ',') "
                "~ '^[a-z][a-z0-9_-]{0,63}(,[a-z][a-z0-9_-]{0,63})*$')",
                name=f"llm_impact_run_{field}_check",
            ).ddl_if(dialect="postgresql")
            for field in ("warning_codes", "error_codes")
        ),
        CheckConstraint(
            "cardinality(diagnostic_issues) <= 3 "
            "AND COALESCE(array_ndims(diagnostic_issues), 1) = 1 "
            "AND array_position(diagnostic_issues, NULL) IS NULL "
            "AND diagnostic_issues <@ "
            "ARRAY['invalid_warnings', 'invalid_errors', 'invalid_error']::varchar[]",
            name="llm_impact_run_diagnostic_issues_check",
        ).ddl_if(dialect="postgresql"),
        {"schema": "user_related"},
    )

    run_id: Mapped[UUID] = mapped_column(types.Uuid, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(
        types.Uuid,
        ForeignKey(
            "user_related.llm_impact_sync_state.id",
            name="llm_impact_run_source_id_fkey",
        ),
        nullable=False,
    )
    trace_id: Mapped[UUID] = mapped_column(types.Uuid, nullable=False)
    operation: Mapped[str] = mapped_column(String(32), nullable=False)
    principal_kind: Mapped[str | None] = mapped_column(String(16))
    inferred_user_id: Mapped[UUID | None] = mapped_column(
        types.Uuid,
        ForeignKey(
            "user_related.inferred_user.id",
            name="llm_impact_run_inferred_user_id_fkey",
            ondelete="SET NULL",
        ),
    )
    attribution_status: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    ended_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), nullable=False)
    first_ingested_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    last_ingested_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=func.now()
    )
    model_has_error: Mapped[bool] = mapped_column(Boolean, nullable=False)
    normalization_version: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    energy_kwh_status: Mapped[str] = mapped_column(String(16), nullable=False)
    energy_kwh_min: Mapped[Decimal | None] = mapped_column(Numeric)
    energy_kwh_max: Mapped[Decimal | None] = mapped_column(Numeric)
    energy_kwh_issue: Mapped[str | None] = mapped_column(String(32))
    gwp_kgco2e_status: Mapped[str] = mapped_column(String(16), nullable=False)
    gwp_kgco2e_min: Mapped[Decimal | None] = mapped_column(Numeric)
    gwp_kgco2e_max: Mapped[Decimal | None] = mapped_column(Numeric)
    gwp_kgco2e_issue: Mapped[str | None] = mapped_column(String(32))
    water_l_status: Mapped[str] = mapped_column(String(16), nullable=False)
    water_l_min: Mapped[Decimal | None] = mapped_column(Numeric)
    water_l_max: Mapped[Decimal | None] = mapped_column(Numeric)
    water_l_issue: Mapped[str | None] = mapped_column(String(32))

    # CHECKs enforce code lengths; VARCHAR(n)[] bind casts can truncate first.
    warning_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, server_default=text("'{}'")
    )
    error_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, server_default=text("'{}'")
    )
    diagnostic_issues: Mapped[list[str]] = mapped_column(
        ARRAY(String), nullable=False, server_default=text("'{}'")
    )

    source: Mapped["LLMImpactSyncState"] = relationship()
    inferred_user: Mapped["InferredUser | None"] = relationship()
