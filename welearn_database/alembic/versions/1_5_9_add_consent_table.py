"""add consent table

Revision ID: 1_5_9
Revises: 1_5_8
Create Date: 2026-11-30 16:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "1_5_9"
down_revision: Union[str, None] = "1_5_8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "user_related"

# written out rather than read from ConsentPurpose and ConsentSource, so this
# revision keeps creating the same types if the enums change later
PURPOSES = ["audience", "replay", "third_party_content", "research", "profile"]
SOURCES = ["banner", "preferences", "welcome", "workshop", "content"]


def upgrade() -> None:
    op.create_table(
        "consent",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("inferred_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "purpose",
            postgresql.ENUM(*PURPOSES, name="consent_purpose", schema=SCHEMA),
            nullable=False,
        ),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("policy_version", sa.String(), nullable=False),
        sa.Column(
            "source",
            postgresql.ENUM(*SOURCES, name="consent_source", schema=SCHEMA),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["inferred_user_id"],
            [f"{SCHEMA}.inferred_user.id"],
            name="consent_inferred_user_id_fkey",
            ondelete="CASCADE",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        "consent_user_purpose_created_idx",
        "consent",
        ["inferred_user_id", "purpose", "created_at"],
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_index(
        "consent_user_purpose_created_idx", table_name="consent", schema=SCHEMA
    )
    op.drop_table("consent", schema=SCHEMA)
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.consent_purpose;")
    op.execute(f"DROP TYPE IF EXISTS {SCHEMA}.consent_source;")
