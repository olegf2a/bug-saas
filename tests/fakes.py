import hashlib
import math
import re
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import ValidationError

from app.adapters.llm.grounded_answerer import (
    empty_evidence_answer,
    validate_grounded_answer,
)
from app.adapters.llm.retry import (
    MAX_TOOL_ROUNDS,
    MAX_VALIDATION_ATTEMPTS,
    StopSignal,
    coerce_tool_args,
    summarize,
)
from app.adapters.llm.tools import ToolDispatcher
from app.models.agent import AgentMessage, AgentStep, ToolResult, ToolSpec
from app.models.bug_report import BugReportCreate, BugReportRead, Source, Status
from app.models.judge import JudgeVerdict
from app.models.knowledge import (
    ChunkRecord,
    Citation,
    GroundedAnswer,
    RetrievedChunk,
    SearchQuery,
)
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
)
from app.ports import LLMContractError, RecentReportsPort

# One (tool_name, raw_args) pair per proposed tool call, several of which may be
# "proposed" within a single scripted round (turn) before the terminal outcome.
ScriptedTurn = list[tuple[str, dict[str, object]]]


class InMemoryReportRepository:
    def __init__(self) -> None:
        self._by_id: dict[UUID, BugReportRead] = {}
        self._by_external: dict[tuple[str, str], UUID] = {}
        self.calls: list[str] = []

    def add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]:
        self.calls.append("add")
        if report.external_id is not None:
            key = (report.source.value, report.external_id)
            existing_id = self._by_external.get(key)
            if existing_id is not None:
                return self._by_id[existing_id], False
        stored = BugReportRead(
            **report.model_dump(),
            id=uuid4(),
            status=Status.QUEUED,
            created_at=datetime.now(UTC),
        )
        self._by_id[stored.id] = stored
        if report.external_id is not None:
            self._by_external[(report.source.value, report.external_id)] = stored.id
        return stored, True

    def get(self, report_id: UUID) -> BugReportRead | None:
        return self._by_id.get(report_id)

    def update_status(self, report_id: UUID, status: Status) -> BugReportRead | None:
        self.calls.append("update_status")
        existing = self._by_id.get(report_id)
        if existing is None:
            return None
        updated = existing.model_copy(update={"status": status})
        self._by_id[report_id] = updated
        return updated

    def commit(self) -> None:
        self.calls.append("commit")

    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        """Satisfies `RecentReportsPort`: reports matching `source`, newest first.

        "Newest" is by `created_at` (set at `add()` time), mirroring the ordering
        `PgRecentReportsRepository` uses in production.
        """
        matching = [r for r in self._by_id.values() if r.source is source]
        matching.sort(key=lambda r: r.created_at, reverse=True)
        return matching[:limit]


class FakeTriageClassifier:
    """`TriageClassifierPort` double scripted by two independent, orthogonal inputs.

    - `outcomes`: consumed in order by `classify_stream`'s own retry loop, capped at
      `MAX_VALIDATION_ATTEMPTS`. An `"invalid"` entry constructs a `TriageResult` that
      violates the model's business invariant (`severity=CRITICAL` with a too-low
      `confidence`), which raises `pydantic.ValidationError`; the fake catches that
      internally and moves to the next entry, exactly mirroring the *observable*
      contract a real adapter provides (succeed, or raise `LLMContractError` once
      attempts are exhausted) without reimplementing an SDK call.
    - `tool_turns`: each entry is a round of zero or more `(tool_name, raw_args)` pairs
      "proposed" before the outcome loop runs. Every pair is dispatched through a real
      `ToolDispatcher` (built from the `recent_reports`/`owners` passed in, same shape as
      the real adapters' constructors), so allowlist/validation/truncation behavior is
      the genuine shared code, not fake-specific logic. Rounds beyond `MAX_TOOL_ROUNDS`
      are never dispatched.

    `self.attempts` counts how many `outcomes` entries were consumed, for tests that
    assert retry counts (e.g. `fake.attempts == 2` for `["invalid", <valid>]`).
    """

    def __init__(
        self,
        outcomes: Sequence[TriageResult | Literal["invalid"]],
        tool_turns: Sequence[ScriptedTurn] = (),
        recent_reports: RecentReportsPort | None = None,
        owners: dict[Source, str] | None = None,
    ) -> None:
        self._outcomes = outcomes
        self._tool_turns = tool_turns
        self._dispatcher = ToolDispatcher(
            recent_reports
            if recent_reports is not None
            else InMemoryReportRepository(),
            owners if owners is not None else {},
        )
        self.calls: list[tuple[str, TicketMetadata]] = []
        self.attempts = 0

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        for event in self.classify_stream(ticket_text, metadata):
            if event.kind is TriageEventKind.DONE:
                if event.result is None:  # pragma: no cover - defensive
                    raise LLMContractError("DONE event carried no result")
                return event.result
        raise LLMContractError(
            "classification stream ended without a terminal DONE event"
        )

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        self.calls.append((ticket_text, metadata))

        for tool_round, turn in enumerate(self._tool_turns):
            if tool_round >= MAX_TOOL_ROUNDS:
                break
            for tool_name, raw_args in turn:
                yield TriageEvent(
                    kind=TriageEventKind.TOOL_START,
                    tool_name=tool_name,
                    tool_args=coerce_tool_args(raw_args),
                )
                result = self._dispatcher.invoke(tool_name, raw_args)
                yield TriageEvent(
                    kind=TriageEventKind.TOOL_RESULT,
                    tool_name=tool_name,
                    tool_result_summary=summarize(result),
                )

        for outcome in self._outcomes:
            if self.attempts >= MAX_VALIDATION_ATTEMPTS:
                break
            self.attempts += 1
            if outcome == "invalid":
                try:
                    TriageResult(
                        severity=Severity.CRITICAL,
                        category=TriageCategory.UNKNOWN,
                        summary="forced invalid outcome",
                        suggested_actions=["none"],
                        confidence=0.1,
                        reasoning="scripted invalid outcome for testing",
                    )
                except ValidationError:
                    continue
            else:
                yield TriageEvent(kind=TriageEventKind.DONE, result=outcome)
                return

        raise LLMContractError(
            f"LLM response failed validation after {self.attempts} attempts"
        )


class InMemoryKnowledgeIndexRepository:
    """`KnowledgeIndexPort` double over plain dicts: no DB, no transaction, no real failure
    injection (nothing in `services/indexing.py`'s tests needs a simulated `StorageUnavailable`
    for this fake; add one the same way `InMemoryReportRepository`/`FakeTriageClassifier` would
    if a later test needs it).

    `self.replace_calls` records one `(document_id, source_type, doc_hash, embedding_model)`
    entry per `replace_document_chunks` call, in order, so a test can assert an unchanged
    document's second `index_all` pass did not call it again (`len(fake.replace_calls) == 1`).
    """

    def __init__(self) -> None:
        self._hashes: dict[str, str] = {}
        self._source_types: dict[str, str] = {}
        self._chunks: dict[str, list[ChunkRecord]] = {}
        self.replace_calls: list[tuple[str, str, str, str]] = []

    def get_document_hash(self, document_id: str) -> str | None:
        return self._hashes.get(document_id)

    def chunks_for(self, document_id: str) -> list[ChunkRecord]:
        """Test helper, not part of `KnowledgeIndexPort`: the chunks currently stored for
        `document_id`, or an empty list if it is not indexed.
        """
        return self._chunks.get(document_id, [])

    def replace_document_chunks(
        self,
        document_id: str,
        source_type: str,
        doc_hash: str,
        chunks: list[ChunkRecord],
        embedding_model: str,
    ) -> None:
        self.replace_calls.append((document_id, source_type, doc_hash, embedding_model))
        self._hashes[document_id] = doc_hash
        self._source_types[document_id] = source_type
        self._chunks[document_id] = list(chunks)

    def delete_documents_not_in(self, source_type: str, document_ids: set[str]) -> None:
        stale_ids = [
            document_id
            for document_id, stored_source_type in self._source_types.items()
            if stored_source_type == source_type and document_id not in document_ids
        ]
        for document_id in stale_ids:
            del self._hashes[document_id]
            del self._source_types[document_id]
            del self._chunks[document_id]


_WORD_RE = re.compile(r"[a-z0-9]+")


class FakeEmbeddingAdapter:
    """`EmbeddingPort` double with no network call: a deterministic, content-derived
    hashed bag-of-words vector (the "hashing trick"), not a random-but-deterministic one.

    Each lowercased word in the text is hashed (SHA-256, not the randomized builtin
    `hash()`, so results are stable across processes/runs) into one of `dim` buckets, with
    a hash-derived sign (+1/-1) added to reduce bucket-collision bias; the resulting vector
    is L2-normalized. Two texts sharing many words land in overlapping buckets and end up
    with high cosine similarity; texts with disjoint vocabulary land in disjoint buckets and
    end up with cosine similarity near zero. This is what later groups (hybrid retrieval,
    grounded-answering tests) rely on for realistic-looking ranking without a real embedding
    call: the same input text always produces the exact same vector, and near-duplicate text
    is measurably closer than unrelated text.
    """

    def __init__(self, dim: int = 768) -> None:
        self._dim = dim

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self._dim
        for word in _WORD_RE.findall(text.lower()):
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self._dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(component * component for component in vector))
        if norm == 0.0:
            return vector
        return [component / norm for component in vector]


class FakeRetriever:
    """`RetrieverPort` double over a fixed, in-memory list of `RetrievedChunk` fixtures.

    Applies the exact same pre-filter-before-truncate semantics `PgHybridRetriever` applies in
    SQL (design.md Decision 6): `query.filters.source_type` first excludes every chunk of the
    other source, and only THEN is the remaining (already fixture-ordered) list truncated to
    `query.top_k` — never the reverse. This is what proves the pre-filtering contract at the
    service/API layer (`services/knowledge.py`'s `ask`, behind `api/knowledge.py`'s
    `/knowledge/query` endpoint) without a real database: a fixture can put the globally
    "best" chunk in the wrong source_type first, and this fake must still never return it for a
    filtered query, the same way the real adapter's SQL `WHERE` (not a Python post-filter)
    must not either.
    """

    def __init__(self, chunks: Sequence[RetrievedChunk]) -> None:
        self._chunks = list(chunks)
        self.queries: list[SearchQuery] = []

    def retrieve(self, query: SearchQuery) -> list[RetrievedChunk]:
        self.queries.append(query)
        source_type = query.filters.source_type
        matching = (
            self._chunks
            if source_type is None
            else [chunk for chunk in self._chunks if chunk.source_type == source_type]
        )
        return matching[: query.top_k]


class FakeGroundedAnswerer:
    """`GroundedAnswererPort` double scripted by `outcomes`, consumed in order and capped at
    `MAX_VALIDATION_ATTEMPTS` -- the same `outcomes` pattern `FakeTriageClassifier` uses.

    A `"bad_citation"` entry constructs a `GroundedAnswer` that cites a `chunk_id` guaranteed
    not to be among the `chunks` actually passed to that `answer()` call, then runs its
    serialized JSON through the real `validate_grounded_answer` (the exact citation check
    `AnthropicGroundedAnswerer`/`OllamaGroundedAnswerer` run) to decide whether to move on to
    the next scripted entry -- exactly mirroring how `FakeTriageClassifier`'s `"invalid"`
    outcome constructs a real invalid `TriageResult` and lets real Pydantic validation reject
    it, rather than hand-rolling a fake-only rejection path.

    Mirrors the real adapters' empty-`chunks` short-circuit too: when `chunks` is empty,
    `answer()` returns `empty_evidence_answer()` directly without consuming an `outcomes`
    entry, the same way a real adapter returns it without calling the model.

    `self.attempts` counts how many `outcomes` entries were consumed, for tests that assert
    retry counts (e.g. `fake.attempts == 2` for `["bad_citation", <valid>]`).
    """

    def __init__(
        self, outcomes: Sequence[GroundedAnswer | Literal["bad_citation"]]
    ) -> None:
        self._outcomes = outcomes
        self.calls: list[tuple[str, tuple[str, ...]]] = []
        self.attempts = 0

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        self.calls.append((question, tuple(chunk.chunk_id for chunk in chunks)))
        if not chunks:
            return empty_evidence_answer()

        allowed_chunk_ids = {chunk.chunk_id for chunk in chunks}
        for outcome in self._outcomes:
            if self.attempts >= MAX_VALIDATION_ATTEMPTS:
                break
            self.attempts += 1
            if outcome == "bad_citation":
                bogus = GroundedAnswer(
                    answer="scripted bad-citation outcome for testing",
                    citations=[
                        Citation(chunk_id="chunk-id-not-in-the-prompt", quote="n/a")
                    ],
                    insufficient_evidence=False,
                )
                signal, _, _ = validate_grounded_answer(
                    bogus.model_dump_json(), allowed_chunk_ids
                )
                if signal is not StopSignal.COMPLETE:
                    continue
            else:
                return outcome

        raise LLMContractError(
            f"LLM response failed validation after {self.attempts} attempts"
        )


class FakeAgentLLM:
    """`AgentLLMPort` double scripted by a fixed sequence of `AgentStep` outcomes, consumed
    in order -- one outcome per `step()` call, regardless of the `messages`/`tools` given.
    Mirrors `FakeTriageClassifier`/`FakeGroundedAnswerer`'s scripted-sequence style so later
    agent-loop tasks (step limit, token budget, doom-loop detection, HITL gate) can script
    their own sequences through this same fake rather than each inventing one.

    Running out of scripted outcomes raises `AssertionError`, not a silent default: a test's
    script length should match exactly the number of `step()` calls its scenario expects.
    """

    def __init__(self, outcomes: Sequence[AgentStep]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[tuple[list[AgentMessage], list[ToolSpec]]] = []

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        self.calls.append((list(messages), list(tools)))
        if not self._outcomes:
            raise AssertionError("FakeAgentLLM ran out of scripted outcomes")
        return self._outcomes.pop(0)


class FakeToolExecutor:
    """`ToolExecutorPort` double over a fixed `ToolSpec` list and a dict of scripted
    `ToolResult`s keyed by tool name. A tool name with no scripted result is reported as an
    unknown-tool error via `ToolResult(is_error=True, ...)`, mirroring the real contract:
    `execute()` never raises for a tool-usage mistake, only for the underlying plumbing
    failing (which this fake has no way to simulate yet -- add a flag the same way
    `InMemoryReportRepository`/`FakeTriageClassifier` would if a later test needs one).
    """

    def __init__(
        self, tools: Sequence[ToolSpec], results: dict[str, ToolResult]
    ) -> None:
        self._tools = list(tools)
        self._results = dict(results)
        self.calls: list[tuple[str, dict[str, object]]] = []

    def list_tools(self) -> list[ToolSpec]:
        return list(self._tools)

    def execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult:
        self.calls.append((tool_name, dict(arguments)))
        result = self._results.get(tool_name)
        if result is None:
            return ToolResult(
                content=f"error: unknown tool '{tool_name}'", is_error=True
            )
        return result


class FakeJudgeLLM:
    """`JudgePort` double scripted by a fixed sequence of `JudgeVerdict` outcomes, consumed
    in order -- one outcome per `judge()` call, regardless of the `rubric`/`input_text`/
    `output_text`/`reference_facts` given. Mirrors `FakeAgentLLM`'s scripted-sequence style:
    `judge()`, like `AgentLLMPort.step()`, is a single call with no retry loop of its own
    (unlike `FakeTriageClassifier`/`FakeGroundedAnswerer`'s `outcomes`, which are consumed by
    a retry loop inside the fake).

    Running out of scripted outcomes raises `AssertionError`, not a silent default: a test's
    script length should match exactly the number of `judge()` calls its scenario expects.
    """

    def __init__(self, outcomes: Sequence[JudgeVerdict]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[tuple[str, str, str, list[str]]] = []

    def judge(
        self,
        rubric: str,
        input_text: str,
        output_text: str,
        reference_facts: list[str],
    ) -> JudgeVerdict:
        self.calls.append((rubric, input_text, output_text, list(reference_facts)))
        if not self._outcomes:
            raise AssertionError("FakeJudgeLLM ran out of scripted outcomes")
        return self._outcomes.pop(0)
