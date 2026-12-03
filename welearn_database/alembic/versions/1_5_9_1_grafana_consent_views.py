"""grafana consent views

Revision ID: 1_5_9_1
Revises: 1_5_9
Create Date: 2026-12-03 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1_5_9_1"
down_revision: Union[str, None] = "1_5_9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # the consent table only gets new rows: a user's choice in force for a
    # purpose is their latest row, read with consent_user_purpose_created_idx
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.consent_current
AS SELECT DISTINCT ON (consent.inferred_user_id, consent.purpose)
    consent.inferred_user_id,
    consent.purpose,
    consent.granted,
    consent.policy_version,
    consent.source,
    consent.created_at
   FROM user_related.consent
  ORDER BY consent.inferred_user_id, consent.purpose, consent.created_at DESC;
    """
    )
    # every choice made, a withdrawal or a refusal too, counted per day
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.consent_choices_daily
AS SELECT date_trunc('day', consent.created_at) AS day,
    consent.purpose,
    consent.source,
    consent.granted,
    count(*) AS choices,
    count(DISTINCT consent.inferred_user_id) AS users
   FROM user_related.consent
  GROUP BY date_trunc('day', consent.created_at),
    consent.purpose,
    consent.source,
    consent.granted;
    """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS grafana.consent_choices_daily;")
    op.execute("DROP VIEW IF EXISTS grafana.consent_current;")
