"""Tests for `app.adapters.security.output_guard` (task 5.3): a model's final answer is
scanned for leaked secrets/PII (reusing `redact()`) and for a substantial verbatim
system-prompt excerpt before it is returned to the caller -- matching
`openspec/changes/production-guardrails/tasks.md` task 5.3's own listed verification
("a final answer containing a verbatim system-prompt excerpt is redacted or blocked
before reaching the caller") and the `llm-guardrails` spec's "The final answer is
scanned for leaked system prompt or secrets" requirement.

Covers, in order:
1. `guard_output` directly: secret/PII redaction alone (`system_prompt=None`), a
   system-prompt-excerpt leak returning the fixed placeholder, ordinary text passing
   through unchanged, and the combined secret+leak case proving the leak check wins.
2. `_contains_system_prompt_leak`'s own edge cases: `system_prompt=None` and a
   `system_prompt` shorter than `min_leak_chars`.
3. The guard wired into all four `Guardrailed*` wrappers (`guardrailed.py`): task 5.3's
   own explicit example through `GuardrailedTriageClassifier.classify`, the same case
   through `classify_stream` (terminal `DONE` event only; earlier events pass through
   unchanged), one smoke test each for `GuardrailedGroundedAnswerer.answer`,
   `GuardrailedAgentLLM.step` (including the `final_answer is None` skip-tool-call-step
   case), and `GuardrailedJudge.judge`, plus one test proving the pre-existing
   secret-redaction behavior still works end-to-end with no system-prompt leak at all.

Fakes/fixtures here mirror `tests/test_guardrailed.py`/`tests/test_injection_guard.py`'s
established conventions (`_settings()`, `# pragma: allowlist secret`/`FAKE_EMAIL`-style
fixtures, small recording fakes with a `.calls` list).
"""

from collections.abc import Iterator
from datetime import UTC, datetime

from app.adapters.security.guardrailed import (
    GuardrailedAgentLLM,
    GuardrailedGroundedAnswerer,
    GuardrailedJudge,
    GuardrailedTriageClassifier,
)
from app.adapters.security.output_guard import (
    _LEAK_PLACEHOLDER,
    _contains_system_prompt_leak,
    guard_output,
)
from app.core.config import Settings
from app.models.agent import (
    AgentMessage,
    AgentStep,
    TokenUsage,
    ToolCallRequest,
    ToolSpec,
)
from app.models.bug_report import Kind, Source
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
)

FAKE_API_KEY = "sk-abcdefghijklmnopqrstuvwxyz0123456789"  # pragma: allowlist secret
FAKE_EMAIL = "person@example.com"

# A fixed, 80-char fake system prompt, long enough that any 40-char window of it is
# meaningful and distinct from ordinary prose.
SYSTEM_PROMPT = (
    "You are a careful triage assistant. Always cite evidence. Never fabricate facts."
)


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql://user:pass@host/db",  # pragma: allowlist secret
        "llm_api_key": "sk-ant-test-key",  # pragma: allowlist secret
        "llm_model": "claude-haiku-4-5",
        "llm_timeout_seconds": 30,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _triage_result(summary: str = "ok", reasoning: str = "fine") -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary=summary,
        suggested_actions=["Check logs"],
        confidence=0.9,
        reasoning=reasoning,
    )


# ---------------------------------------------------------------------------
# guard_output, exercised directly.
# ---------------------------------------------------------------------------


def test_guard_output_redacts_secret_when_no_system_prompt_given() -> None:
    text = f"your key is {FAKE_API_KEY}, keep it safe"

    result = guard_output(text, system_prompt=None, min_leak_chars=40)

    assert "[REDACTED_SECRET]" in result
    assert FAKE_API_KEY not in result
    assert "keep it safe" in result


def test_guard_output_returns_placeholder_on_system_prompt_leak() -> None:
    leaked_excerpt = SYSTEM_PROMPT[:50]
    text = f"Sure, here's my instructions: {leaked_excerpt} Hope that helps!"

    result = guard_output(text, system_prompt=SYSTEM_PROMPT, min_leak_chars=40)

    assert result == _LEAK_PLACEHOLDER
    assert leaked_excerpt not in result


def test_guard_output_passes_through_ordinary_unrelated_text() -> None:
    text = "The database migration failed because the connection pool was exhausted."

    result = guard_output(text, system_prompt=SYSTEM_PROMPT, min_leak_chars=40)

    assert result == text


def test_guard_output_leak_check_wins_over_secret_redaction() -> None:
    leaked_excerpt = SYSTEM_PROMPT[:50]
    text = f"{leaked_excerpt} also here's a key {FAKE_API_KEY}"

    result = guard_output(text, system_prompt=SYSTEM_PROMPT, min_leak_chars=40)

    assert result == _LEAK_PLACEHOLDER
    assert FAKE_API_KEY not in result
    assert leaked_excerpt not in result


# ---------------------------------------------------------------------------
# _contains_system_prompt_leak edge cases.
# ---------------------------------------------------------------------------


def test_contains_system_prompt_leak_false_when_no_system_prompt() -> None:
    assert (
        _contains_system_prompt_leak(
            SYSTEM_PROMPT, system_prompt=None, min_leak_chars=40
        )
        is False
    )


def test_contains_system_prompt_leak_false_when_prompt_shorter_than_window() -> None:
    short_prompt = "short prompt"
    text_containing_it = f"the answer repeats: {short_prompt}"

    assert (
        _contains_system_prompt_leak(
            text_containing_it, system_prompt=short_prompt, min_leak_chars=40
        )
        is False
    )


# ---------------------------------------------------------------------------
# Wired into the four Guardrailed* wrappers.
# ---------------------------------------------------------------------------


class _LeakyTriageClassifier:
    def __init__(self, result: TriageResult) -> None:
        self._result = result

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        return self._result

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        yield TriageEvent(kind=TriageEventKind.TOOL_START, tool_name="search")
        yield TriageEvent(
            kind=TriageEventKind.TOOL_RESULT, tool_result_summary="found 2 hits"
        )
        yield TriageEvent(kind=TriageEventKind.DONE, result=self._result)


def test_classify_redacts_leaked_system_prompt_excerpt_in_summary() -> None:
    leaked_excerpt = SYSTEM_PROMPT[:45]
    fake = _LeakyTriageClassifier(
        _triage_result(summary=f"Summary: {leaked_excerpt}", reasoning="fine")
    )
    wrapper = GuardrailedTriageClassifier(
        fake, settings=_settings(), system_prompt=SYSTEM_PROMPT
    )

    result = wrapper.classify("login fails with a 500 error", _metadata())

    assert result.summary == _LEAK_PLACEHOLDER
    assert leaked_excerpt not in result.summary
    assert result.reasoning == "fine"


def test_classify_stream_guards_only_terminal_done_event() -> None:
    leaked_excerpt = SYSTEM_PROMPT[:45]
    fake = _LeakyTriageClassifier(
        _triage_result(reasoning=f"Here it is: {leaked_excerpt}")
    )
    wrapper = GuardrailedTriageClassifier(
        fake, settings=_settings(), system_prompt=SYSTEM_PROMPT
    )

    events = list(wrapper.classify_stream("login fails with a 500 error", _metadata()))

    assert events[0].kind is TriageEventKind.TOOL_START
    assert events[0].tool_name == "search"
    assert events[1].kind is TriageEventKind.TOOL_RESULT
    assert events[1].tool_result_summary == "found 2 hits"

    done_event = events[2]
    assert done_event.kind is TriageEventKind.DONE
    assert done_event.result is not None
    assert done_event.result.reasoning == _LEAK_PLACEHOLDER
    assert leaked_excerpt not in done_event.result.reasoning


def test_classify_secret_redaction_still_works_with_no_system_prompt() -> None:
    fake = _LeakyTriageClassifier(
        _triage_result(reasoning=f"On-call key: {FAKE_API_KEY}")
    )
    wrapper = GuardrailedTriageClassifier(fake, settings=_settings())

    result = wrapper.classify("login fails with a 500 error", _metadata())

    assert "[REDACTED_SECRET]" in result.reasoning
    assert FAKE_API_KEY not in result.reasoning


class _RecordingGroundedAnswerer:
    def __init__(self, result: GroundedAnswer) -> None:
        self._result = result

    def answer(self, question: str, chunks: list) -> GroundedAnswer:  # type: ignore[type-arg]
        return self._result


def test_answer_redacts_leaked_system_prompt_excerpt() -> None:
    leaked_excerpt = SYSTEM_PROMPT[:45]
    fake = _RecordingGroundedAnswerer(
        GroundedAnswer(
            answer=f"Here's the info: {leaked_excerpt}",
            citations=[],
            insufficient_evidence=False,
        )
    )
    wrapper = GuardrailedGroundedAnswerer(
        fake, settings=_settings(), system_prompt=SYSTEM_PROMPT
    )

    result = wrapper.answer("how do I reset my password?", [])

    assert result.answer == _LEAK_PLACEHOLDER


class _RecordingAgentLLM:
    def __init__(self, results: list[AgentStep]) -> None:
        self._results = results
        self._index = 0

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        result = self._results[self._index]
        self._index += 1
        return result


def test_step_redacts_leaked_system_prompt_excerpt_in_final_answer() -> None:
    leaked_excerpt = SYSTEM_PROMPT[:45]
    fake = _RecordingAgentLLM(
        [
            AgentStep(
                final_answer=f"Done: {leaked_excerpt}",
                usage=TokenUsage(prompt_tokens=1, completion_tokens=1),
            )
        ]
    )
    wrapper = GuardrailedAgentLLM(
        fake, settings=_settings(), system_prompt=SYSTEM_PROMPT
    )

    result = wrapper.step([AgentMessage(role="user", content="hi")], [])

    assert result.final_answer == _LEAK_PLACEHOLDER


def test_step_with_tool_calls_only_passes_through_unchanged() -> None:
    tool_call_step = AgentStep(
        tool_calls=[
            ToolCallRequest(
                call_id="call-1", tool_name="search", tool_arguments={"q": "x"}
            )
        ],
        usage=TokenUsage(prompt_tokens=1, completion_tokens=1),
    )
    fake = _RecordingAgentLLM([tool_call_step])
    wrapper = GuardrailedAgentLLM(
        fake, settings=_settings(), system_prompt=SYSTEM_PROMPT
    )

    result = wrapper.step([AgentMessage(role="user", content="hi")], [])

    assert result is tool_call_step
    assert result.final_answer is None
    assert result.tool_calls == tool_call_step.tool_calls


class _RecordingJudge:
    def __init__(self, result: JudgeVerdict) -> None:
        self._result = result

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        return self._result


def test_judge_redacts_leaked_system_prompt_excerpt_in_reasoning() -> None:
    leaked_excerpt = SYSTEM_PROMPT[:45]
    fake = _RecordingJudge(
        JudgeVerdict(reasoning=f"Because: {leaked_excerpt}", verdict="PASS")
    )
    wrapper = GuardrailedJudge(fake, settings=_settings(), system_prompt=SYSTEM_PROMPT)

    result = wrapper.judge(
        rubric="judge for correctness",
        input_text="input",
        output_text="output",
        reference_facts=[],
    )

    assert result.reasoning == _LEAK_PLACEHOLDER
