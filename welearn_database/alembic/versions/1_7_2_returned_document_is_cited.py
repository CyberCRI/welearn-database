"""returned_document.is_cited, shown in grafana.research_returned_document

Revision ID: 1_7_2
Revises: 1_7_1
Create Date: 2026-12-22 12:00:00.000000

"""

import importlib.util
from pathlib import Path
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1_7_2"
down_revision: Union[str, None] = "1_7_1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COMMENT = (
    "Documents returned to the participants during their study, with "
    "their title, URL and corpus, and whether and when they were opened. "
    "For a chat answer, is_cited tells whether the answer cites the "
    "document, that is whether it was listed in the sources panel; the "
    "other documents were found by the search but not shown. is_cited is "
    "empty for searches, syllabi and rows written before it existed. "
    "For a syllabus, is_clicked means the document was used to build it."
)


def _research_views():
    """The 1_7_1 migration, to drop and create its views again."""
    path = Path(__file__).with_name("1_7_1_research_views.py")
    spec = importlib.util.spec_from_file_location("research_views_1_7_1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def upgrade() -> None:
    op.add_column(
        "returned_document",
        sa.Column("is_cited", sa.Boolean(), nullable=True),
        schema="user_related",
    )
    # OR REPLACE may only add columns at the end, which keeps the views built
    # on this one (research_activity_daily) and the grants in place
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.research_returned_document
AS SELECT message.campaign_id,
    message.study,
    message.cohort_label,
    message.inferred_user_id,
    message.conversation_id,
    message.message_id,
    message.feature,
    message.created_at AS shown_at,
    returned_document.document_id,
    welearn_document.title AS document_title,
    welearn_document.url AS document_url,
    corpus.source_name AS corpus,
    returned_document.is_clicked,
    returned_document.clicked_at,
    returned_document.is_cited
   FROM grafana.research_message message
     JOIN user_related.returned_document
       ON returned_document.message_id = message.message_id
     LEFT JOIN document_related.welearn_document
       ON welearn_document.id = returned_document.document_id
     LEFT JOIN corpus_related.corpus
       ON corpus.id = welearn_document.corpus_id;
    """
    )
    text = COMMENT.replace("'", "''")
    op.execute(f"COMMENT ON VIEW grafana.research_returned_document IS '{text}';")


def downgrade() -> None:
    # a view can't lose a column in place: the 1_7_1 views are dropped and
    # created again, so grants on them must be given again
    research_views = _research_views()
    research_views.downgrade()
    op.drop_column("returned_document", "is_cited", schema="user_related")
    research_views.upgrade()
