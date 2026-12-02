from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Kind(StrEnum):
    BUG = "bug"
    ALERT = "alert"


class Source(StrEnum):
    SENTRY = "sentry"
    JIRA = "jira"
    MANUAL = "manual"


class Status(StrEnum):
    QUEUED = "queued"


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


class BugReportRead(BugReportCreate):
    id: UUID
    status: Status
    created_at: datetime


class BugReportAccepted(BaseModel):
    id: UUID
    status: Status
