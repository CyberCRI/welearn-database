"""merge consent views and clean useless tables

Revision ID: 1_6_1
Revises: 1_5_9_1, 1_6_0
Create Date: 2026-12-03 11:23:08.010896

"""

from typing import Sequence, Union

# revision identifiers, used by Alembic.
revision: str = "1_6_1"
down_revision: Union[str, Sequence[str], None] = ("1_5_9_1", "1_6_0")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# 1_5_9_1 was released on its own (1.5.9.dev1) without 1_6_0: both start
# from 1_5_9 and touch different tables, so either can run first


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
