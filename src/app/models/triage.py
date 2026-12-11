from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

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


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TriageResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Severity
    category: TriageCategory
    summary: str = Field(min_length=1, max_length=280)
    suggested_actions: list[Annotated[str, Field(max_length=200)]] = Field(
        min_length=1, max_length=5
    )
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _critical_needs_confidence(self) -> "TriageResult":
        if self.severity is Severity.CRITICAL and self.confidence < 0.5:
            raise ValueError("severity=critical requires confidence >= 0.5")
        return self


class TriageEventKind(StrEnum):
    TOOL_START = "tool_start"
    TOOL_RESULT = "tool_result"
    DELTA = "delta"
    DONE = "done"
    ERROR = "error"


class TriageEvent(BaseModel):
    kind: TriageEventKind
    tool_name: str | None = None
    tool_args: dict[str, str | int] | None = None
    tool_result_summary: str | None = None
    delta_text: str | None = None
    result: TriageResult | None = None  # set only when kind is DONE
