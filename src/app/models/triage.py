from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.models.bug_report import Kind, Source


class TicketMetadata(BaseModel):
    """Trusted, already-known structured fields about a ticket.

    Never derived from the untrusted ticket text itself.
    """

    source: Source
    kind: Kind
    occurred_at: AwareDatetime


class TriageCategory(StrEnum):
    BUG = "bug"
    FEATURE_REQUEST = "feature_request"
    DUPLICATE = "duplicate"
    NEEDS_INFO = "needs_info"
    UNKNOWN = "unknown"


class TriageResult(BaseModel):
    category: TriageCategory
    confidence: float = Field(ge=0, le=1)
    priority: Literal["low", "medium", "high", "critical"]
