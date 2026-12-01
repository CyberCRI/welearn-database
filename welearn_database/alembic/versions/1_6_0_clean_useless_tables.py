"""clean_useless_tables

Revision ID: 1_5_9
Revises: 1_5_8
Create Date: 2026-12-01 15:15:45.201616

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "1_6_0"
down_revision: Union[str, None] = "1_5_9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DOCUMENT_RELATED_SCHEMA = "document_related"


def upgrade() -> None:
    op.drop_table("analytic_counter", schema=DOCUMENT_RELATED_SCHEMA)
    op.drop_table("context_document", schema=DOCUMENT_RELATED_SCHEMA)
    op.drop_table("user_profile", schema="user_related")
    op.execute(f"DROP TYPE IF EXISTS {DOCUMENT_RELATED_SCHEMA}.counter;")
    op.execute(f"DROP TYPE IF EXISTS {DOCUMENT_RELATED_SCHEMA}.context_type;")


def downgrade() -> None:
    op.create_table(
        "analytic_counter",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.func.gen_random_uuid(),
            nullable=False,
        ),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column(
            "counter_name",
            sa.Enum(
                "HIT",
                name="counter",
                schema=DOCUMENT_RELATED_SCHEMA,
            ),
            nullable=False,
        ),
        sa.Column("counter_value", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(), server_default="NOW()", nullable=False
        ),
        sa.Column(
            "updated_at", postgresql.TIMESTAMP(), server_default="NOW()", nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document_related.welearn_document.id"],
            name="state_document_id_fkey",
        ),
        sa.PrimaryKeyConstraint("id"),
        schema=DOCUMENT_RELATED_SCHEMA,
    )

    op.create_table(
        "context_document",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.func.gen_random_uuid(),
            nullable=False,
        ),
        sa.Column("embedding_model_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String()),
        sa.Column("full_content", sa.String()),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("sdg_related", sa.ARRAY(sa.INTEGER()), nullable=False),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(), server_default="NOW()", nullable=False
        ),
        sa.Column("embedding", sa.LargeBinary(), nullable=True),
        sa.Column(
            "updated_at", postgresql.TIMESTAMP(), server_default="NOW()", nullable=False
        ),
        sa.Column(
            "context_type",
            postgresql.ENUM(
                "introduction",
                "target",
                "subject",
                name="context_type",
                schema=DOCUMENT_RELATED_SCHEMA,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["embedding_model_id"],
            ["corpus_related.embedding_model.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        schema=DOCUMENT_RELATED_SCHEMA,
    )

    op.create_table(
        "user_profile",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.func.gen_random_uuid(),
            nullable=False,
        ),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("password_digest", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(), server_default="NOW()", nullable=False
        ),
        sa.Column(
            "updated_at", postgresql.TIMESTAMP(), server_default="NOW()", nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="user_related",
    )
