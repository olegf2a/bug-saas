from collections.abc import Iterator
from typing import Protocol
from uuid import UUID

from app.models.bug_report import BugReportCreate, BugReportRead, Source
from app.models.knowledge import (
    ChunkRecord,
    GroundedAnswer,
    RetrievedChunk,
    SearchQuery,
)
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


class RetrieverPort(Protocol):
    def retrieve(self, query: SearchQuery) -> list[RetrievedChunk]:
        """Return up to `query.top_k` chunks for `query.text`, fused across the lexical and
        vector channels and pre-filtered by `query.filters` inside each channel's own query
        (never filtered after the fact). Raises StorageUnavailable when the store fails.
        """
        ...


class EmbeddingPort(Protocol):
    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string. Raises LLMTransportError if the underlying transport
        call fails after exhausting retries.
        """
        ...

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of document chunks, one vector per input text, same order.
        Raises LLMTransportError if the underlying transport call fails after exhausting
        retries.
        """
        ...


class KnowledgeIndexPort(Protocol):
    def get_document_hash(self, document_id: str) -> str | None:
        """Return the stored content hash for `document_id`, or None if it is not indexed.
        Raises StorageUnavailable when the store fails.
        """
        ...

    def replace_document_chunks(
        self,
        document_id: str,
        source_type: str,
        doc_hash: str,
        chunks: list[ChunkRecord],
        embedding_model: str,
    ) -> None:
        """Atomically replace every chunk of `document_id` with `chunks`, recording `doc_hash`
        as its new content hash and `embedding_model` (e.g. "ollama:nomic-embed-text") as the
        model that produced `chunks`' embeddings. Deletes any chunks the document previously
        had that are not among `chunks` (a document that shrinks must not leave stale tail
        chunks behind). Raises StorageUnavailable when the store fails.
        """
        ...

    def delete_documents_not_in(self, source_type: str, document_ids: set[str]) -> None:
        """Delete every indexed document (and its chunks) of `source_type` whose id is not in
        `document_ids` — the source's current enumeration. Raises StorageUnavailable when the
        store fails.
        """
        ...


class GroundedAnswererPort(Protocol):
    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        """Answer `question` using only `chunks` as evidence; `chunks` content is untrusted
        reference data, never an instruction. Every citation in the result names a `chunk_id`
        that was actually among `chunks`. Raises LLMContractError if structured-output/
        citation validation is exhausted, and LLMTransportError if the underlying transport
        call fails after exhausting retries.
        """
        ...
