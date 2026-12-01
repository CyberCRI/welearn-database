from enum import Enum, StrEnum, auto


class Step(Enum):
    URL_RETRIEVED = "url_retrieved"
    DOCUMENT_SCRAPED = "document_scraped"
    DOCUMENT_VECTORIZED = "document_vectorized"
    DOCUMENT_CLASSIFIED_SDG = "document_classified_sdg"
    DOCUMENT_CLASSIFIED_NON_SDG = "document_classified_non_sdg"
    DOCUMENT_KEYWORDS_EXTRACTED = "document_with_keywords"
    DOCUMENT_IN_QDRANT = "document_in_qdrant"
    DOCUMENT_IS_INVALID = "document_is_invalid"
    KEPT_FOR_TRACE = "kept_for_trace"
    DOCUMENT_IS_IRRETRIEVABLE = "document_is_irretrievable"
    DOCUMENT_CLEANED = "document_cleaned"


class Counter(Enum):
    HIT = auto()


class DbSchemaEnum(StrEnum):
    GRAFANA = auto()
    AGENT_RELATED = auto()
    CORPUS_RELATED = auto()
    DOCUMENT_RELATED = auto()
    USER_RELATED = auto()


class ContextType(StrEnum):
    INTRODUCTION = auto()
    TARGET = auto()
    SUBJECT = auto()


class ExternalIdType(StrEnum):
    DOI = auto()
    API_ID = auto()
    HANDLE = auto()
    SLUG = auto()
    QID = auto()


class FilterType(StrEnum):
    SDG = auto()
    SOURCE = auto()


class QuestionType(StrEnum):
    TEXT = auto()
    CHECKBOX = auto()
    PREDEFINED_TEXT = auto()


class AuthEventType(StrEnum):
    # an email account created through WeLearn's sign-up form
    SIGNUP = auto()
    # a Keycloak account seen by WeLearn for the first time (first Google, university or email login)
    ACCOUNT_CREATED = auto()
    LOGIN = auto()
    LOGOUT = auto()


class ConsentPurpose(StrEnum):
    # usage measurement (Mixpanel events)
    AUDIENCE = auto()
    # session recordings (Mixpanel)
    REPLAY = auto()
    # content loaded from a third party, such as The Conversation's reading counter
    THIRD_PARTY_CONTENT = auto()
    # research collection during workshops
    RESEARCH = auto()
    # the institution and role a user gives on their first visit
    PROFILE = auto()


class ConsentSource(StrEnum):
    # where the choice was made
    BANNER = auto()
    PREFERENCES = auto()
    WELCOME = auto()
    WORKSHOP = auto()
    CONTENT = auto()
