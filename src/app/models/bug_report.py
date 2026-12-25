from enum import StrEnum
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator


class Kind(StrEnum):
    BUG = "bug"
    ALERT = "alert"


class Source(StrEnum):
    SENTRY = "sentry"
    JIRA = "jira"
    MANUAL = "manual"
    # Reports seeded by the eval harness (evals/seed.py) for agent-surface golden-dataset
    # cases -- always paired with a deterministic external_id so they're idempotent and
    # identifiable (openspec/changes/evals-ci/design.md Decision 9). Never emitted by a real
    # ingest path.
    EVAL = "eval"


class Status(StrEnum):
    QUEUED = "queued"
    TRIAGED = "triaged"


class BugReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Kind
    source: Source
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(max_length=20000)
    occurred_at: AwareDatetime
    severity: str | None = Field(default=None, max_length=50)
    stack_trace: str | None = Field(default=None, max_length=50000)
    external_id: str | None = Field(default=None, min_length=1, max_length=255)

    @field_validator(
        "title", "description", "severity", "stack_trace", "external_id", mode="after"
    )
    @classmethod
    def _reject_nul(cls, value: str | None) -> str | None:
        # PostgreSQL text cannot hold U+0000; reject it at the boundary (422).
        if value is not None and "\x00" in value:
            raise ValueError("must not contain NUL characters")
        return value


class BugReportRead(BugReportCreate):
    id: UUID
    status: Status
    created_at: AwareDatetime


class BugReportAccepted(BaseModel):
    id: UUID
    status: Status
