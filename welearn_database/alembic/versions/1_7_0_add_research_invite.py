"""add research invite: campaign study name and IdPs, invites, consent link, click time

Revision ID: 1_7_0
Revises: 1_6_1
Create Date: 2026-12-17 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "1_7_0"
down_revision: Union[str, None] = "1_6_1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "user_related"


def upgrade() -> None:
    op.add_column(
        "data_collection_campaign_management",
        sa.Column("name", sa.String(), nullable=True),
        schema=SCHEMA,
    )
    op.add_column(
        "data_collection_campaign_management",
        sa.Column("identity_providers", postgresql.ARRAY(sa.String()), nullable=True),
        schema=SCHEMA,
    )

    op.create_table(
        "research_invite",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("campaign_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="research_invite_code_key"),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            [f"{SCHEMA}.data_collection_campaign_management.id"],
            name="research_invite_campaign_id_fkey",
        ),
        schema=SCHEMA,
    )

    op.add_column(
        "consent",
        sa.Column("research_invite_id", sa.Uuid(), nullable=True),
        schema=SCHEMA,
    )
    op.create_foreign_key(
        "consent_research_invite_id_fkey",
        "consent",
        "research_invite",
        ["research_invite_id"],
        ["id"],
        source_schema=SCHEMA,
        referent_schema=SCHEMA,
    )

    op.add_column(
        "returned_document",
        sa.Column("clicked_at", sa.TIMESTAMP(), nullable=True),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_column("returned_document", "clicked_at", schema=SCHEMA)
    op.drop_constraint(
        "consent_research_invite_id_fkey", "consent", schema=SCHEMA, type_="foreignkey"
    )
    op.drop_column("consent", "research_invite_id", schema=SCHEMA)
    op.drop_table("research_invite", schema=SCHEMA)
    op.drop_column(
        "data_collection_campaign_management", "identity_providers", schema=SCHEMA
    )
    op.drop_column("data_collection_campaign_management", "name", schema=SCHEMA)
