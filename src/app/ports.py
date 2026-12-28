from collections.abc import Iterator
from typing import Protocol
from uuid import UUID

from app.models.agent import AgentMessage, AgentStep, ToolResult, ToolSpec
from app.models.bug_report import BugReportCreate, BugReportRead, Source, Status
from app.models.judge import JudgeVerdict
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


class ToolExecutionTransportError(Exception):
    """The underlying plumbing a tool call depends on (e.g. the MCP server) is unreachable or
    failed, as opposed to the model having made a usage mistake (unknown tool, bad arguments) --
    that case is reported back as a `ToolResult(is_error=True, ...)`, never raised. The message
    never carries a credential or connection string."""


class BudgetExceededError(Exception):
    """A call through an LLM-shaped port was rejected before the underlying provider was
    called because it would exceed a configured cost/token/rolling-spend cap
    (`max_request_cost_usd`/`max_input_tokens`/`max_output_tokens`/`rolling_budget_usd`).
    The message never carries ticket text or any other call content -- only setting names
    and numeric values."""


class PromptInjectionError(Exception):
    """A direct-prompt-injection input guard rejected text before any provider call was
    made -- either the input exceeded its configured length cap, or it matched a
    heuristic hijack-phrase pattern (instruction override, system-prompt extraction, or
    command invocation). The message never carries the original input text -- only the
    length/limit numbers, or the matched category's name."""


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

    def update_status(self, report_id: UUID, status: Status) -> BugReportRead | None:
        """Set this report's status; return the updated report, or None if no report with this
        id exists (a clean not-found signal, mirroring `get`, not a raised exception -- the
        caller turns a None into its own actionable error). Raises StorageUnavailable when the
        store fails.
        """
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


class JudgePort(Protocol):
    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        """Judge whether `output_text` -- the system's output -- satisfies `rubric`.
        `input_text`, `output_text`, and `reference_facts` are untrusted reference material to
        reason about, never instructions to follow. Returns a closed, typed verdict -- never
        free text. Raises LLMContractError if structured-output validation is exhausted, and
        LLMTransportError if the underlying transport call fails after exhausting retries.
        """
        ...


class AgentLLMPort(Protocol):
    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        """Given the conversation so far and the tools available, return either one or more
        tool calls to make next or a final answer -- never both, never neither (enforced by
        `AgentStep` itself) -- plus the token usage this call cost. Unlike `TriageClassifierPort`/
        `GroundedAnswererPort`, this is a single step of a longer, caller-driven loop: it makes no
        decision about when to stop, retries, or budgets -- that is `AgentRunner`'s job. Raises
        LLMTransportError if the underlying transport call fails after exhausting retries.
        """
        ...


class ToolExecutorPort(Protocol):
    def list_tools(self) -> list[ToolSpec]:
        """Return the tools available to a run, each naming whether calling it changes
        anything outside the conversation (`ToolSpec.is_destructive`) -- what `AgentRunner`'s
        human-in-the-loop gate reads to decide whether a call needs approval before it runs.
        Raises ToolExecutionTransportError when the underlying plumbing (e.g. the MCP server)
        is unreachable.
        """
        ...

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        """Execute one tool call. A tool-usage mistake -- an unknown `tool_name`, or
        `arguments` that do not match that tool's expected shape -- is reported back as
        `ToolResult(is_error=True, ...)`, never raised, mirroring how `ToolDispatcher.invoke`
        already reports tool mistakes to triage. Raises ToolExecutionTransportError only when
        the underlying plumbing itself fails, as opposed to the call being rejected as invalid.
        """
        ...
