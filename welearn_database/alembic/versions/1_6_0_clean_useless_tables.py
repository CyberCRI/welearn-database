from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "1_6_0"
down_revision: Union[str, None] = "1_5_9_1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DOCUMENT_RELATED_SCHEMA = "document_related"


def upgrade() -> None:
    op.drop_table("analytic_counter", schema=DOCUMENT_RELATED_SCHEMA)
    op.drop_table("user_profile", schema="user_related")
    op.execute(f"DROP TYPE IF EXISTS {DOCUMENT_RELATED_SCHEMA}.counter;")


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
