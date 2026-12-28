"""Direct-prompt-injection input guard, outbound secret/PII redaction, and the output
guard, for `TriageClassifierPort`/`GroundedAnswererPort`/`AgentLLMPort`/`JudgePort` --
`openspec/changes/production-guardrails/tasks.md` tasks 5.1-5.3, the `llm-guardrails`
spec's "Secrets and PII are redacted before any cloud LLM call", "An explicit hijack
attempt in direct input is blocked", and "The final answer is scanned for leaked system
prompt or secrets" requirements.

This is step 3 of 3 for this module -- complete. Task 5.1 added the before-LLM-call
redaction; task 5.2 added the direct-prompt-injection input guard (`check_for_injection`
from the standalone `adapters/security/injection_guard.py` primitive); this task, 5.3,
adds the output guard on the RETURN path, consuming `guard_output` from the standalone
`adapters/security/output_guard.py` primitive. With this task the three-step plan this
module's earlier docstrings forecast is complete.

Task 5.1's before_log redaction half (already complete, built proactively in task
2.2/2.3) is unchanged and not re-described here -- see git history for that account.

**Task 5.3's addition (output guard):** after calling the wrapped port and before
returning its result, each wrapper now also applies `guard_output(...)` to the
relevant free-text output field(s) -- scanning a model's *final answer* for leaked
secrets/PII (reusing `redact()`, same as the inbound case) and for a substantial
verbatim excerpt of a known system prompt, if one is given. A detected system-prompt
leak replaces the whole field with a fixed placeholder rather than being surgically
redacted; see `output_guard.py`'s own module docstring for why. When any guarded field
actually differs from what the wrapped port returned, the result is a
`.model_copy(update={...})` -- never a mutation in place. When every guarded field is
byte-identical to the original (nothing to guard against -- the overwhelmingly common
case), the wrapped port's own result object is returned as-is rather than an
equal-but-distinct copy: `model_copy()` always constructs a new object even when the
update dict changes nothing, and several of this module's own pre-5.3 tests
(`tests/test_guardrailed.py`/`tests/test_injection_guard.py`) assert object identity
(`result is wrapped._result`) on exactly that no-op path, so skipping the copy when it
would be a no-op is required to keep those tests green, not merely an optimization.

**New constructor parameter: `system_prompt: str | None = None` (optional, keyword-
only).** Unlike task 5.2's `settings: Settings` (required -- every port needs the
injection-guard cap), this one defaults to `None` because most ports here genuinely have
no fixed, adapter-built system prompt to leak-check against:

- `AgentLLMPort`/`JudgePort` have no fixed system prompt at all. Task 4.4 confirmed the
  agent adapters (`anthropic_agent.py`/`ollama_agent.py`) build no static instructional
  text the way the classifier/answerer adapters do, and a judge's `rubric` is supplied
  per call, dynamically, by the caller -- not a fixed system prompt baked into the
  adapter. `GuardrailedAgentLLM`/`GuardrailedJudge` therefore realistically never get a
  non-`None` value.
- `TriageClassifierPort`/`GroundedAnswererPort` DO have a real, static, adapter-built
  system prompt/instruction prefix (task 4.4's own reordering work made this prefix
  explicit and byte-identical across calls), so these two are the ones that could
  realistically be constructed with a real `system_prompt` once wired. That wiring is
  NOT done here -- it is task 6.1's job, at the composition root, to pass the real
  adapter's own static-instruction constant in. Until then, every existing and new
  construction in this codebase still gets `system_prompt=None`, which simply skips the
  leak check while redaction keeps running unconditionally.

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
- **New constructor parameter: `settings: Settings`.** This is the first task to give
  these constructors a settings dependency (task 5.1 deliberately didn't, since pure
  redaction needs no config). It is required, matching the precedent set by task 4.2's
  `RollingBudgetTracker` on `BudgetedCachedTriageClassifier`/etc.: a new dependency a
  wrapper actually needs is a required constructor parameter, not an optional one with a
  shadow default, and existing call sites (here, `tests/test_guardrailed.py`) are updated
  to pass it rather than the wrapper growing a second, independent copy of
  `Settings.injection_guard_max_chars`'s own default. The composition root (task 6.1)
  passes the real `Settings` in production.
"""

from __future__ import annotations

from collections.abc import Iterator

from app.adapters.security.injection_guard import check_for_injection
from app.adapters.security.output_guard import guard_output
from app.adapters.security.redaction import redact
from app.core.config import Settings
from app.models.agent import AgentMessage, AgentStep, ToolSpec
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer, RetrievedChunk
from app.models.triage import TicketMetadata, TriageEvent, TriageEventKind, TriageResult
from app.ports import (
    AgentLLMPort,
    GroundedAnswererPort,
    JudgePort,
    TriageClassifierPort,
)


class GuardrailedTriageClassifier:
    """`TriageClassifierPort` wrapper rejecting a direct-injection attempt in
    `ticket_text` (task 5.2) before redacting it (task 5.1) and delegating to the wrapped
    port. `metadata` carries no free text (`TicketMetadata`'s source/kind enums and
    `occurred_at` datetime) and is passed through unchanged.

    Task 5.3: before returning, `result.summary` and `result.reasoning` are each guarded
    INDEPENDENTLY (two separate `guard_output()` calls, never concatenated first --
    mirroring the per-field redaction principle already used on the way in). In
    `classify_stream`, the guard only applies to the terminal `DONE` event's `.result`;
    every other event kind passes through unchanged.
    """

    def __init__(
        self,
        wrapped: TriageClassifierPort,
        settings: Settings,
        *,
        system_prompt: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._max_chars = settings.injection_guard_max_chars
        self._min_leak_chars = settings.output_guard_min_leak_chars
        self._system_prompt = system_prompt

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        check_for_injection(ticket_text, self._max_chars)
        result = self._wrapped.classify(redact(ticket_text), metadata)
        guarded_summary = guard_output(
            result.summary, self._system_prompt, self._min_leak_chars
        )
        guarded_reasoning = guard_output(
            result.reasoning, self._system_prompt, self._min_leak_chars
        )
        if guarded_summary == result.summary and guarded_reasoning == result.reasoning:
            # Nothing to guard against -- return the wrapped port's own result object
            # unchanged rather than an equal-but-distinct copy, so a caller that checks
            # `result is ...` (as pre-5.3 tests already do) keeps working.
            return result
        return result.model_copy(
            update={"summary": guarded_summary, "reasoning": guarded_reasoning}
        )

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        check_for_injection(ticket_text, self._max_chars)
        for event in self._wrapped.classify_stream(redact(ticket_text), metadata):
            if event.kind is not TriageEventKind.DONE or event.result is None:
                yield event
                continue
            guarded_summary = guard_output(
                event.result.summary, self._system_prompt, self._min_leak_chars
            )
            guarded_reasoning = guard_output(
                event.result.reasoning, self._system_prompt, self._min_leak_chars
            )
            if (
                guarded_summary == event.result.summary
                and guarded_reasoning == event.result.reasoning
            ):
                yield event
                continue
            guarded_result = event.result.model_copy(
                update={"summary": guarded_summary, "reasoning": guarded_reasoning}
            )
            yield event.model_copy(update={"result": guarded_result})


class GuardrailedGroundedAnswerer:
    """`GroundedAnswererPort` wrapper rejecting a direct-injection attempt in `question`
    (task 5.2, not applied to `chunks` -- see module docstring's scoping note) before
    redacting `question` and each chunk's `.content` independently (task 5.1, Decision 4)
    and delegating to the wrapped port.

    Task 5.3: before returning, `result.answer` is guarded (`guard_output()`).
    """

    def __init__(
        self,
        wrapped: GroundedAnswererPort,
        settings: Settings,
        *,
        system_prompt: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._max_chars = settings.injection_guard_max_chars
        self._min_leak_chars = settings.output_guard_min_leak_chars
        self._system_prompt = system_prompt

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        check_for_injection(question, self._max_chars)
        redacted_chunks = [
            chunk.model_copy(update={"content": redact(chunk.content)})
            for chunk in chunks
        ]
        result = self._wrapped.answer(redact(question), redacted_chunks)
        guarded_answer = guard_output(
            result.answer, self._system_prompt, self._min_leak_chars
        )
        if guarded_answer == result.answer:
            return result
        return result.model_copy(update={"answer": guarded_answer})


class GuardrailedAgentLLM:
    """`AgentLLMPort` wrapper rejecting a direct-injection attempt in the newest message
    (task 5.2, `messages[-1].content`, matching `instrumented.py`/`budgeted_cached.py`'s
    own "newest message only" convention) before redacting each `AgentMessage.content`
    independently (task 5.1, Decision 4) and delegating to the wrapped port. `tools` is
    static, developer-authored tool metadata, not user input, and is passed through
    unchanged.

    Task 5.3: before returning, `result.final_answer` is guarded (`guard_output()`) only
    when it is not `None` -- a tool-call step (`result.tool_calls` set instead) has no
    free-text final answer to leak-check, matching `AgentStep`'s own invariant that
    exactly one of `tool_calls`/`final_answer` is ever set.
    """

    def __init__(
        self,
        wrapped: AgentLLMPort,
        settings: Settings,
        *,
        system_prompt: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._max_chars = settings.injection_guard_max_chars
        self._min_leak_chars = settings.output_guard_min_leak_chars
        self._system_prompt = system_prompt

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        newest_content = messages[-1].content if messages else ""
        check_for_injection(newest_content, self._max_chars)
        redacted_messages = [
            message.model_copy(update={"content": redact(message.content)})
            for message in messages
        ]
        result = self._wrapped.step(redacted_messages, tools)
        if result.final_answer is None:
            return result
        guarded_final_answer = guard_output(
            result.final_answer, self._system_prompt, self._min_leak_chars
        )
        if guarded_final_answer == result.final_answer:
            return result
        return result.model_copy(update={"final_answer": guarded_final_answer})


class GuardrailedJudge:
    """`JudgePort` wrapper rejecting a direct-injection attempt in `input_text` (task
    5.2, not applied to `rubric`/`reference_facts` -- see module docstring's scoping
    note) before redacting `input_text`, `output_text`, and each `reference_facts` entry
    independently (task 5.1, Decision 4) and delegating to the wrapped port. `rubric` is
    a fixed, developer-authored judging rubric and is passed through unchanged.

    Task 5.3: before returning, `result.reasoning` is guarded (`guard_output()`).
    """

    def __init__(
        self,
        wrapped: JudgePort,
        settings: Settings,
        *,
        system_prompt: str | None = None,
    ) -> None:
        self._wrapped = wrapped
        self._max_chars = settings.injection_guard_max_chars
        self._min_leak_chars = settings.output_guard_min_leak_chars
        self._system_prompt = system_prompt

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        check_for_injection(input_text, self._max_chars)
        redacted_reference_facts = [redact(fact) for fact in reference_facts]
        result = self._wrapped.judge(
            rubric, redact(input_text), redact(output_text), redacted_reference_facts
        )
        guarded_reasoning = guard_output(
            result.reasoning, self._system_prompt, self._min_leak_chars
        )
        if guarded_reasoning == result.reasoning:
            return result
        return result.model_copy(update={"reasoning": guarded_reasoning})
