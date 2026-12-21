"""grafana research views: participants per study and their data

Revision ID: 1_7_1
Revises: 1_7_0
Create Date: 2026-12-21 15:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1_7_1"
down_revision: Union[str, None] = "1_7_0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# created in this order, dropped in the reverse one: each view reads the ones
# before it
VIEWS = (
    "research_participant",
    "research_message",
    "research_returned_document",
    "research_request",
    "research_session",
    "research_activity_daily",
)

COMMENTS = {
    "research_participant": (
        "One row per study and participant: a user whose latest research "
        "choice for the study is a yes. joined_at is their first yes for the "
        "study; the other research views keep only what happened between "
        "joined_at and the end of the study."
    ),
    "research_message": (
        "Messages of the participants during their study: chat questions and "
        "answers, searches, syllabus requests, with the filters used."
    ),
    "research_returned_document": (
        "Documents returned to the participants during their study, with "
        "their title, URL and corpus, and whether and when they were opened. "
        "For a syllabus, is_clicked means the document was used to build it."
    ),
    "research_request": "API requests of the participants during their study.",
    "research_session": (
        "Sessions of the participants during their study, with their number "
        "of requests and the times of the first and last one."
    ),
    "research_activity_daily": (
        "Per day, study and group: active participants, chat questions, "
        "searches and opened documents."
    ),
}


def upgrade() -> None:
    # The latest research choice of a user for a study decides whether they
    # take part. A withdrawal from /mes-choix reuses the cohort of the
    # previous choice, so it is tied to the same study.
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.research_participant
AS WITH research_choice AS (
         SELECT consent.inferred_user_id,
            consent.granted,
            consent.created_at,
            consent.research_cohort_id,
            research_cohort.campaign_id,
            row_number() OVER (
                PARTITION BY consent.inferred_user_id, research_cohort.campaign_id
                ORDER BY consent.created_at DESC, consent.id DESC
            ) AS rank
           FROM user_related.consent
             JOIN user_related.research_cohort
               ON research_cohort.id = consent.research_cohort_id
          WHERE consent.purpose = 'research'
        ), first_yes AS (
         SELECT research_choice.inferred_user_id,
            research_choice.campaign_id,
            min(research_choice.created_at) AS joined_at
           FROM research_choice
          WHERE research_choice.granted
          GROUP BY research_choice.inferred_user_id, research_choice.campaign_id
        )
 SELECT research_choice.campaign_id,
    campaign.name AS study,
    campaign.end_at AS study_end_at,
    research_choice.research_cohort_id AS cohort_id,
    research_cohort.code AS cohort_code,
    research_cohort.label AS cohort_label,
    research_choice.inferred_user_id,
    first_yes.joined_at,
    research_choice.created_at AS consented_at,
    last_login.identity_provider
   FROM research_choice
     JOIN first_yes
       ON first_yes.inferred_user_id = research_choice.inferred_user_id
      AND first_yes.campaign_id = research_choice.campaign_id
     JOIN user_related.research_cohort
       ON research_cohort.id = research_choice.research_cohort_id
     JOIN user_related.data_collection_campaign_management campaign
       ON campaign.id = research_choice.campaign_id
     LEFT JOIN LATERAL (
         SELECT auth_event.identity_provider
           FROM user_related.auth_event
          WHERE auth_event.inferred_user_id = research_choice.inferred_user_id
            AND auth_event.event_type = 'login'
          ORDER BY auth_event.created_at DESC
         LIMIT 1
     ) last_login ON true
  WHERE research_choice.rank = 1 AND research_choice.granted;
    """
    )
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.research_message
AS SELECT participant.campaign_id,
    participant.study,
    participant.cohort_label,
    participant.inferred_user_id,
    chat_message.conversation_id,
    chat_message.id AS message_id,
    chat_message.role,
    chat_message.original_feature_name AS feature,
    chat_message.textual_content,
    chat_message.created_at,
    filters.sdg_filters,
    filters.corpus_filters
   FROM grafana.research_participant participant
     JOIN user_related.chat_message
       ON chat_message.inferred_user_id = participant.inferred_user_id
      AND chat_message.created_at >= participant.joined_at
      AND chat_message.created_at < participant.study_end_at
     LEFT JOIN LATERAL (
         SELECT array_agg(filter_used_in_query.filter_value
                    ORDER BY filter_used_in_query.filter_value)
                  FILTER (WHERE filter_used_in_query.filter_type = 'sdg') AS sdg_filters,
            array_agg(filter_used_in_query.filter_value
                    ORDER BY filter_used_in_query.filter_value)
                  FILTER (WHERE filter_used_in_query.filter_type = 'source') AS corpus_filters
           FROM user_related.filter_used_in_query
          WHERE filter_used_in_query.message_id = chat_message.id
     ) filters ON true;
    """
    )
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
    returned_document.clicked_at
   FROM grafana.research_message message
     JOIN user_related.returned_document
       ON returned_document.message_id = message.message_id
     LEFT JOIN document_related.welearn_document
       ON welearn_document.id = returned_document.document_id
     LEFT JOIN corpus_related.corpus
       ON corpus.id = welearn_document.corpus_id;
    """
    )
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.research_request
AS SELECT participant.campaign_id,
    participant.study,
    participant.cohort_label,
    participant.inferred_user_id,
    endpoint_request.session_id,
    endpoint_request.id AS request_id,
    endpoint_request.endpoint_name,
    endpoint_request.http_code,
    endpoint_request.created_at
   FROM grafana.research_participant participant
     JOIN user_related.session
       ON session.inferred_user_id = participant.inferred_user_id
     JOIN user_related.endpoint_request
       ON endpoint_request.session_id = session.id
      AND endpoint_request.created_at >= participant.joined_at
      AND endpoint_request.created_at < participant.study_end_at;
    """
    )
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.research_session
AS SELECT participant.campaign_id,
    participant.study,
    participant.cohort_label,
    participant.inferred_user_id,
    session.id AS session_id,
    session.host,
    session.created_at,
    session.end_at,
    count(endpoint_request.id) AS requests,
    min(endpoint_request.created_at) AS first_request_at,
    max(endpoint_request.created_at) AS last_request_at
   FROM grafana.research_participant participant
     JOIN user_related.session
       ON session.inferred_user_id = participant.inferred_user_id
      AND session.created_at < participant.study_end_at
      AND session.end_at > participant.joined_at
     LEFT JOIN user_related.endpoint_request
       ON endpoint_request.session_id = session.id
      AND endpoint_request.created_at >= participant.joined_at
      AND endpoint_request.created_at < participant.study_end_at
  GROUP BY participant.campaign_id,
    participant.study,
    participant.cohort_label,
    participant.inferred_user_id,
    session.id;
    """
    )
    op.execute(
        """
CREATE OR REPLACE VIEW grafana.research_activity_daily
AS WITH activity AS (
         SELECT research_request.campaign_id,
            research_request.study,
            research_request.cohort_label,
            research_request.inferred_user_id,
            research_request.created_at AS at,
            'request' AS kind
           FROM grafana.research_request
        UNION ALL
         SELECT research_message.campaign_id,
            research_message.study,
            research_message.cohort_label,
            research_message.inferred_user_id,
            research_message.created_at,
            research_message.feature
           FROM grafana.research_message
          WHERE research_message.role = 'user'
        UNION ALL
         SELECT research_returned_document.campaign_id,
            research_returned_document.study,
            research_returned_document.cohort_label,
            research_returned_document.inferred_user_id,
            research_returned_document.clicked_at,
            'click'
           FROM grafana.research_returned_document
          WHERE research_returned_document.clicked_at IS NOT NULL
        )
 SELECT date_trunc('day', activity.at) AS day,
    activity.campaign_id,
    activity.study,
    activity.cohort_label,
    count(DISTINCT activity.inferred_user_id) AS active_participants,
    count(*) FILTER (WHERE activity.kind = 'chat') AS chat_questions,
    count(*) FILTER (WHERE activity.kind = 'search') AS searches,
    count(*) FILTER (WHERE activity.kind = 'click') AS opened_documents
   FROM activity
  GROUP BY date_trunc('day', activity.at),
    activity.campaign_id,
    activity.study,
    activity.cohort_label;
    """
    )
    for view in VIEWS:
        text = COMMENTS[view].replace("'", "''")
        op.execute(f"COMMENT ON VIEW grafana.{view} IS '{text}';")


def downgrade() -> None:
    for view in reversed(VIEWS):
        op.execute(f"DROP VIEW IF EXISTS grafana.{view};")
