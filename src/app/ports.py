from collections.abc import Iterator
from typing import Protocol
from uuid import UUID

from app.models.bug_report import BugReportCreate, BugReportRead, Source
from app.models.triage import TicketMetadata, TriageEvent, TriageResult


class StorageUnavailable(Exception):
    """The report store is unreachable or failed; the message never carries report content."""


class LLMContractError(Exception):
    """Structured-output/business-invariant validation of the LLM's response failed after
    exhausting the validation-retry loop. The message never carries ticket text or a key."""


class LLMTransportError(Exception):
    """The LLM transport call failed: either a non-retryable error (e.g. 401/403), or a
    retryable error (429/5xx/connection) that exhausted its retries. The message never carries
    ticket text or a key."""


class ReportRepository(Protocol):
    def add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
        """Store a report; return it and whether it was newly created.

        Idempotent on (source, external_id) when external_id is not None:
        a repeat returns the existing report and False. Without external_id
        every call creates a new report. Raises StorageUnavailable when the store fails.
        """
        ...

    def get(self, report_id: UUID) -> BugReportRead | None:
        """Return the report with this id, or None if missing. Raises StorageUnavailable."""
        ...

    def commit(self) -> None:
        """Make everything added so far durable. Raises StorageUnavailable on failure."""
        ...


class TriageClassifierPort(Protocol):
    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        """Classify a report. `ticket_text` is untrusted free text; `metadata` is trusted,
        already-known structured data. Returns a closed, typed result — never free text.
        Implementations MUST NOT make tool calls or network requests as a side effect of
        classification beyond calling the LLM/model itself.
        Raises LLMContractError if structured-output/invariant validation is exhausted, and
        LLMTransportError if the underlying transport call fails after exhausting retries.
        """
        ...

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        """Same classification as `classify`, streamed as `TriageEvent`s ending in a DONE
        event carrying the final `TriageResult`. Raises LLMContractError/LLMTransportError
        under the same conditions as `classify`, rather than yielding an ERROR event — ERROR
        is reserved for transports (e.g. SSE) that need a terminal event instead of a raised
        exception once streaming has already started.
        """
        ...


class RecentReportsPort(Protocol):
    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        """Return up to `limit` most recent reports for `source`, newest first.
        Raises StorageUnavailable when the store fails.
        """
        ...
