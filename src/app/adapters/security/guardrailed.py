"""Direct-prompt-injection input guard and outbound secret/PII redaction for
`TriageClassifierPort`/`GroundedAnswererPort`/`AgentLLMPort`/`JudgePort` --
`openspec/changes/production-guardrails/tasks.md` tasks 5.1-5.2, the `llm-guardrails`
spec's "Secrets and PII are redacted before any cloud LLM call" and "An explicit hijack
attempt in direct input is blocked" requirements.

This is step 2 of 3 for this module (task 5.1 added the before-LLM-call redaction below;
this task, 5.2, adds the direct-prompt-injection input guard, consuming
`check_for_injection` from the standalone `adapters/security/injection_guard.py`
primitive). Task 5.3 will add the output guard to these same four classes, in this same
file -- not built here.

Task 5.1's before_log redaction half (already complete, built proactively in task
2.2/2.3) is unchanged and not re-described here -- see git history for that account.

Design (`design.md` Decisions 1/4/5):

- **`GuardrailedAdapter` is the innermost layer in the full decorator chain** --
  `BudgetedCachedAdapter(ResilientLLMAdapter(InstrumentedLLMAdapter(GuardrailedAdapter(
  primary))))` -- so the input guard rejects a hijack attempt, and redaction scrubs
  secrets/PII, on exactly what is about to be sent to the real provider adapter.
- **One thin class per Port Protocol** (`GuardrailedTriageClassifier`/
  `GuardrailedGroundedAnswerer`/`GuardrailedAgentLLM`/`GuardrailedJudge`), each calling
  the two shared primitives (`check_for_injection`, `redact`) directly rather than
  through an extra private helper, since each call site is already a single expression.
- **Per method, `check_for_injection` runs as the VERY FIRST statement -- before
  redaction, before calling the wrapped port.** If it raises `PromptInjectionError`,
  nothing else in the method runs: no redaction happens, the wrapped port is never
  called. This matches the established "pre-call check raises before the wrapped port is
  called" pattern already used by `adapters/llm/budgeted_cached.py`'s
  `_check_per_call_caps`/`tracker.check_and_reserve`. (For `classify_stream`, a
  generator function, this check -- like the redaction call already there since task
  5.1 -- only actually executes once the generator is first iterated, not at call time;
  this is an existing property of task 5.1's code, not something new introduced here.)
- **The guard is a *direct*-injection guard: it is applied only to genuinely
  user-supplied free text, never to developer-authored or retrieved/indirect content.**
  This is a deliberate scoping decision, separate from (and not a replacement for) this
  codebase's existing *indirect*-injection defenses -- the `<retrieved_chunk
  trust="untrusted">`/`<tool_result trust="untrusted">` XML-wrapping already in
  `grounded_answerer.py`/`services/agent_runner.py`, which handle content that arrives
  by way of retrieval or a tool result rather than directly from the caller. Concretely,
  per port, using the exact same "direct user input" convention `instrumented.py`/
  `budgeted_cached.py` already use for tracing/budget estimation:
    - `classify`/`classify_stream`: `ticket_text` only.
    - `answer`: `question` only -- **not** `chunks` (retrieved content, already defended
      by the untrusted-chunk wrapping above; screening it here would duplicate that
      defense against the wrong threat model and risks blocking a legitimate question
      just because a *retrieved* runbook chunk happens to contain hijack-shaped text).
    - `step`: `messages[-1].content if messages else ""` -- the newest message only, not
      the whole conversation history, matching `instrumented.py`/`budgeted_cached.py`'s
      own convention exactly.
    - `judge`: `input_text` only -- **not** `rubric` (developer-authored, already
      excluded from redaction in task 5.1 for the same reason) and **not**
      `reference_facts` (retrieved/indirect content, same reasoning as `chunks` above).
- **Redaction is unchanged from task 5.1**: still runs on each structured field
  independently (Decision 4), still only on genuinely outbound content, still never on
  `TicketMetadata`/`ToolSpec`/`rubric`.
- **Outbound-only: the wrapped port's return value is passed back unchanged.** Scanning
  a model's own *returned* answer is task 5.3's separate "output guard" job.
- **New constructor parameter: `settings: Settings | None = None`.** This is the first
  task to give these constructors a settings dependency (task 5.1 deliberately didn't,
  since pure redaction needs no config). It defaults to `None` rather than being
  required, specifically so the constructor calls task 5.1 already wrote in
  `tests/test_guardrailed.py` (which predate this task and pass only `wrapped`) keep
  working unmodified: `Settings` has one required field with no default
  (`database_url`), so it cannot be constructed as an eager parameter default, and this
  task's brief is explicit that that test file is not to be touched. When `settings` is
  `None`, the guard still runs (it is not an opt-in feature) using
  `_DEFAULT_INJECTION_GUARD_MAX_CHARS`, a local constant mirroring
  `Settings.injection_guard_max_chars`'s own documented default -- not a second
  independent magic number, just the same default value available without a `Settings`
  instance. The composition root (task 6.1) is expected to always pass a real
  `Settings` in production; the `None` path exists for exactly this kind of
  backward-compatible test construction.
"""

from __future__ import annotations

from collections.abc import Iterator

from app.adapters.security.injection_guard import check_for_injection
from app.adapters.security.redaction import redact
from app.core.config import Settings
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

# Mirrors `Settings.injection_guard_max_chars`'s own default (see module docstring's
# "New constructor parameter" note) -- used only when no `Settings` instance is supplied.
_DEFAULT_INJECTION_GUARD_MAX_CHARS = 20_000


def _resolve_max_chars(settings: Settings | None) -> int:
    if settings is None:
        return _DEFAULT_INJECTION_GUARD_MAX_CHARS
    return settings.injection_guard_max_chars


class GuardrailedTriageClassifier:
    """`TriageClassifierPort` wrapper rejecting a direct-injection attempt in
    `ticket_text` (task 5.2) before redacting it (task 5.1) and delegating to the wrapped
    port. `metadata` carries no free text (`TicketMetadata`'s source/kind enums and
    `occurred_at` datetime) and is passed through unchanged.
    """

    def __init__(
        self, wrapped: TriageClassifierPort, settings: Settings | None = None
    ) -> None:
        self._wrapped = wrapped
        self._max_chars = _resolve_max_chars(settings)

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        check_for_injection(ticket_text, self._max_chars)
        return self._wrapped.classify(redact(ticket_text), metadata)

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        check_for_injection(ticket_text, self._max_chars)
        yield from self._wrapped.classify_stream(redact(ticket_text), metadata)


class GuardrailedGroundedAnswerer:
    """`GroundedAnswererPort` wrapper rejecting a direct-injection attempt in `question`
    (task 5.2, not applied to `chunks` -- see module docstring's scoping note) before
    redacting `question` and each chunk's `.content` independently (task 5.1, Decision 4)
    and delegating to the wrapped port.
    """

    def __init__(
        self, wrapped: GroundedAnswererPort, settings: Settings | None = None
    ) -> None:
        self._wrapped = wrapped
        self._max_chars = _resolve_max_chars(settings)

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        check_for_injection(question, self._max_chars)
        redacted_chunks = [
            chunk.model_copy(update={"content": redact(chunk.content)})
            for chunk in chunks
        ]
        return self._wrapped.answer(redact(question), redacted_chunks)


class GuardrailedAgentLLM:
    """`AgentLLMPort` wrapper rejecting a direct-injection attempt in the newest message
    (task 5.2, `messages[-1].content`, matching `instrumented.py`/`budgeted_cached.py`'s
    own "newest message only" convention) before redacting each `AgentMessage.content`
    independently (task 5.1, Decision 4) and delegating to the wrapped port. `tools` is
    static, developer-authored tool metadata, not user input, and is passed through
    unchanged.
    """

    def __init__(self, wrapped: AgentLLMPort, settings: Settings | None = None) -> None:
        self._wrapped = wrapped
        self._max_chars = _resolve_max_chars(settings)

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        newest_content = messages[-1].content if messages else ""
        check_for_injection(newest_content, self._max_chars)
        redacted_messages = [
            message.model_copy(update={"content": redact(message.content)})
            for message in messages
        ]
        return self._wrapped.step(redacted_messages, tools)


class GuardrailedJudge:
    """`JudgePort` wrapper rejecting a direct-injection attempt in `input_text` (task
    5.2, not applied to `rubric`/`reference_facts` -- see module docstring's scoping
    note) before redacting `input_text`, `output_text`, and each `reference_facts` entry
    independently (task 5.1, Decision 4) and delegating to the wrapped port. `rubric` is
    a fixed, developer-authored judging rubric and is passed through unchanged.
    """

    def __init__(self, wrapped: JudgePort, settings: Settings | None = None) -> None:
        self._wrapped = wrapped
        self._max_chars = _resolve_max_chars(settings)

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        check_for_injection(input_text, self._max_chars)
        redacted_reference_facts = [redact(fact) for fact in reference_facts]
        return self._wrapped.judge(
            rubric, redact(input_text), redact(output_text), redacted_reference_facts
        )
