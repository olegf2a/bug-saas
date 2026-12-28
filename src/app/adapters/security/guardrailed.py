"""Outbound secret/PII redaction for `TriageClassifierPort`/`GroundedAnswererPort`/
`AgentLLMPort`/`JudgePort` -- `openspec/changes/production-guardrails/tasks.md` task
5.1, the `llm-guardrails` spec's "Secrets and PII are redacted before any cloud LLM
call" requirement.

This is step 1 of 3 for this module (mirroring `adapters/llm/budgeted_cached.py`'s own
"step N of 3" framing): this task adds only the before-LLM-call redaction below. Task
5.2 will add the direct-prompt-injection input guard and task 5.3 the output guard,
both to these same four classes, in this same file -- neither is built here.

This module implements only the "before_llm" half of task 5.1's own two-point wording.
The "before_log" half -- redaction inside the tracing module's content path and at every
direct logger call site -- was found already complete, built proactively by an earlier
task (2.2/2.3) that read ahead in `design.md`:
`adapters/observability/instrumented.py`'s `_traced_call` and `_record_success` already
call `redact()` unconditionally on `input_text`/`output_text` before ever attaching
content to a span -- `redact()` runs regardless of `settings.trace_content_enabled`;
that flag only gates whether the (already-redacted) content is attached to the span at
all. `tests/test_instrumented.py`'s
`test_secret_in_input_is_redacted_before_reaching_span` and
`test_secret_in_output_is_redacted_before_reaching_span` already cover exactly this.
Every direct `logger.info`/`logger.warning` call site in `src/app/` (the provider
adapters' `_log_call` helpers, `instrumented.py`'s own export-failure warnings,
`middleware.py`, `embeddings.py`, `mcp/server.py`, `api/bug_reports.py`) logs only
metadata (model name, latency, token counts, ids, counts) -- never raw ticket/question/
chunk/answer content. Nothing in this module duplicates or re-wires any of that.

Design (`design.md` Decisions 1/4):

- **`GuardrailedAdapter` is the innermost layer in the full decorator chain** --
  `BudgetedCachedAdapter(ResilientLLMAdapter(InstrumentedLLMAdapter(GuardrailedAdapter(
  primary))))` -- so redaction happens on exactly what is sent to the real provider
  adapter, and the classes here wrap a Port Protocol from OUTSIDE rather than changing
  any provider adapter's own message-building logic (matching task 4.4's precedent: a
  cross-cutting concern is never bolted onto an adapter's own prompt-building code).
- **One thin class per Port Protocol** (`GuardrailedTriageClassifier`/
  `GuardrailedGroundedAnswerer`/`GuardrailedAgentLLM`/`GuardrailedJudge`), mirroring
  `instrumented.py`/`resilient.py`/`budgeted_cached.py`'s established shape: each class
  reads as its own Port Protocol's method signatures, sharing the one piece of logic
  that is actually shared -- calling `redact()` -- via the module-level `redact` import
  itself, with no extra private helper needed since each call site is already a single
  `redact(...)` expression.
- **Redaction runs on structured fields independently, never on one flattened payload
  string** (Decision 4): `question` and each `RetrievedChunk.content` are each passed
  to `redact()` on their own, and likewise for each `AgentMessage.content` and each
  `reference_facts` entry -- so a redaction match in one field can never consume part
  of a neighboring field. `RetrievedChunk`/`AgentMessage` are plain Pydantic
  `BaseModel`s with a mutable-by-convention `.content` field; this module never
  mutates one in place, always producing a redacted copy via
  `.model_copy(update={"content": ...})`.
- **Outbound-only: the wrapped port's return value is passed back unchanged.**
  Scanning a model's own *returned* answer for a leaked secret or system-prompt
  excerpt is task 5.3's separate "output guard" job, not this one.
- **Developer-authored, non-user-content arguments pass through completely
  untouched**: `TicketMetadata` (an enum/datetime bundle, no free text), `ToolSpec`
  (static tool metadata), and `rubric` (a fixed, developer-authored judging rubric)
  are never redacted or reconstructed.
- **No `settings` parameter.** Unlike `trace_content_enabled`, there is no "disable
  redaction" toggle -- Decision 1 says redaction always runs on what is sent to a cloud
  LLM. Tasks 5.2/5.3 will add whatever constructor parameters THEY need when they extend
  these same four classes; none are pre-guessed here.
"""

from __future__ import annotations

from collections.abc import Iterator

from app.adapters.security.redaction import redact
from app.models.agent import AgentMessage, AgentStep, ToolSpec
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer, RetrievedChunk
from app.models.triage import TicketMetadata, TriageEvent, TriageResult
from app.ports import (
    AgentLLMPort,
    GroundedAnswererPort,
    JudgePort,
    TriageClassifierPort,
)


class GuardrailedTriageClassifier:
    """`TriageClassifierPort` wrapper redacting `ticket_text` before delegating to the
    wrapped port. `metadata` carries no free text (`TicketMetadata`'s source/kind enums
    and `occurred_at` datetime) and is passed through unchanged.
    """

    def __init__(self, wrapped: TriageClassifierPort) -> None:
        self._wrapped = wrapped

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        return self._wrapped.classify(redact(ticket_text), metadata)

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        yield from self._wrapped.classify_stream(redact(ticket_text), metadata)


class GuardrailedGroundedAnswerer:
    """`GroundedAnswererPort` wrapper redacting `question` and each chunk's `.content`
    independently (Decision 4) before delegating to the wrapped port.
    """

    def __init__(self, wrapped: GroundedAnswererPort) -> None:
        self._wrapped = wrapped

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        redacted_chunks = [
            chunk.model_copy(update={"content": redact(chunk.content)})
            for chunk in chunks
        ]
        return self._wrapped.answer(redact(question), redacted_chunks)


class GuardrailedAgentLLM:
    """`AgentLLMPort` wrapper redacting each `AgentMessage.content` independently
    (Decision 4) before delegating to the wrapped port. `tools` is static,
    developer-authored tool metadata, not user input, and is passed through unchanged.
    """

    def __init__(self, wrapped: AgentLLMPort) -> None:
        self._wrapped = wrapped

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        redacted_messages = [
            message.model_copy(update={"content": redact(message.content)})
            for message in messages
        ]
        return self._wrapped.step(redacted_messages, tools)


class GuardrailedJudge:
    """`JudgePort` wrapper redacting `input_text`, `output_text`, and each
    `reference_facts` entry independently (Decision 4) before delegating to the wrapped
    port. `rubric` is a fixed, developer-authored judging rubric and is passed through
    unchanged.
    """

    def __init__(self, wrapped: JudgePort) -> None:
        self._wrapped = wrapped

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        redacted_reference_facts = [redact(fact) for fact in reference_facts]
        return self._wrapped.judge(
            rubric, redact(input_text), redact(output_text), redacted_reference_facts
        )
