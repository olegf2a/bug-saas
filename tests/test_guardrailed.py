"""Tests for `app.adapters.security.guardrailed` (task 5.1): a report containing an API
key/email reaches the wrapped port with the secret/PII value replaced by its redaction
placeholder, never with the original value -- matching
`openspec/changes/production-guardrails/tasks.md` task 5.1's own listed verification
("a report containing an API key/email reaches the provider ... redacted, never with the
original value") and the `llm-guardrails` spec's "Secrets and PII are redacted before
any cloud LLM call" requirement.

Each field redaction is exercised once per the field's own shape:
`GuardrailedTriageClassifier` gets the full `classify`/`classify_stream` pair (an API
key in `ticket_text`); `GuardrailedGroundedAnswerer` gets the per-field independence
check (two DIFFERENT secrets in `question` and one chunk's `content`, proving neither
leaks into the other's redacted output). `GuardrailedAgentLLM.step`/
`GuardrailedJudge.judge` each get one smoke test, per this session's "don't duplicate
every case across all four ports" convention -- the redaction call site is identical
code across all four wrappers.
A final test proves `tools`/`metadata`/`rubric` (developer-authored, non-user-content
arguments) pass through completely unchanged.
"""

from collections.abc import Iterator
from datetime import UTC, datetime

from app.adapters.security.guardrailed import (
    GuardrailedAgentLLM,
    GuardrailedGroundedAnswerer,
    GuardrailedJudge,
    GuardrailedTriageClassifier,
)
from app.core.config import Settings
from app.models.agent import AgentMessage, AgentStep, TokenUsage, ToolSpec
from app.models.bug_report import Kind, Source
from app.models.judge import JudgeVerdict
from app.models.knowledge import GroundedAnswer, RetrievedChunk
from app.models.triage import (
    Severity,
    TicketMetadata,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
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


# Fake secrets/PII, deliberately shaped so each is matched by exactly one of
# `redact()`'s patterns -- see `tests/test_redaction.py`'s own precedent on fixture
# naming and the `# pragma: allowlist secret` convention so detect-secrets doesn't flag
# these literals.
FAKE_API_KEY = "sk-abcdefghijklmnopqrstuvwxyz0123456789"  # pragma: allowlist secret
FAKE_API_KEY_2 = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"  # pragma: allowlist secret
FAKE_EMAIL = "person@example.com"


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _triage_result() -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary="scripted result",
        suggested_actions=["Check logs"],
        confidence=0.9,
        reasoning="Scripted for a guardrail test.",
    )


def _chunk(chunk_id: str, content: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id="doc-1",
        source_type="runbook",
        content=content,
        score=0.9,
        metadata={},
    )


# ---------------------------------------------------------------------------
# Small recording fakes -- capture exactly what each wrapped port was called with, so
# tests can assert on the redacted values the wrapper actually passed through. Mirrors
# `tests/test_resilient.py`/`tests/test_budgeted_cached.py`'s own "write the smallest
# fake needed" doubles.
# ---------------------------------------------------------------------------


class _RecordingTriageClassifier:
    def __init__(self, result: TriageResult) -> None:
        self._result = result
        self.calls: list[tuple[str, TicketMetadata]] = []

    def classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult:
        self.calls.append((ticket_text, metadata))
        return self._result

    def classify_stream(
        self, ticket_text: str, metadata: TicketMetadata
    ) -> Iterator[TriageEvent]:
        self.calls.append((ticket_text, metadata))
        yield TriageEvent(kind=TriageEventKind.DONE, result=self._result)


class _RecordingGroundedAnswerer:
    def __init__(self, result: GroundedAnswer) -> None:
        self._result = result
        self.calls: list[tuple[str, list[RetrievedChunk]]] = []

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer:
        self.calls.append((question, chunks))
        return self._result


class _RecordingAgentLLM:
    def __init__(self, result: AgentStep) -> None:
        self._result = result
        self.calls: list[tuple[list[AgentMessage], list[ToolSpec]]] = []

    def step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep:
        self.calls.append((messages, tools))
        return self._result


class _RecordingJudge:
    def __init__(self, result: JudgeVerdict) -> None:
        self._result = result
        self.calls: list[tuple[str, str, str, list[str]]] = []

    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        self.calls.append((rubric, input_text, output_text, list(reference_facts)))
        return self._result


# ---------------------------------------------------------------------------
# GuardrailedTriageClassifier
# ---------------------------------------------------------------------------


def test_classify_redacts_api_key_in_ticket_text() -> None:
    fake = _RecordingTriageClassifier(_triage_result())
    wrapper = GuardrailedTriageClassifier(fake, settings=_settings())
    ticket_text = f"login fails with key {FAKE_API_KEY} in the header"

    result = wrapper.classify(ticket_text, _metadata())

    received_text, received_metadata = fake.calls[0]
    assert "[REDACTED_SECRET]" in received_text
    assert FAKE_API_KEY not in received_text
    assert received_metadata == _metadata()
    assert result is fake._result


def test_classify_stream_redacts_api_key_in_ticket_text() -> None:
    fake = _RecordingTriageClassifier(_triage_result())
    wrapper = GuardrailedTriageClassifier(fake, settings=_settings())
    ticket_text = f"login fails with key {FAKE_API_KEY} in the header"

    events = list(wrapper.classify_stream(ticket_text, _metadata()))

    received_text, _ = fake.calls[0]
    assert "[REDACTED_SECRET]" in received_text
    assert FAKE_API_KEY not in received_text
    assert events[0].result is fake._result


# ---------------------------------------------------------------------------
# GuardrailedGroundedAnswerer: question + per-chunk independence.
# ---------------------------------------------------------------------------


def test_answer_redacts_question_and_each_chunk_content_independently() -> None:
    fake = _RecordingGroundedAnswerer(
        GroundedAnswer(answer="ok", citations=[], insufficient_evidence=False)
    )
    wrapper = GuardrailedGroundedAnswerer(fake, settings=_settings())
    question = f"can you help {FAKE_EMAIL}?"
    chunk_a = _chunk("chunk-a", f"contact key: {FAKE_API_KEY}")
    chunk_b = _chunk("chunk-b", f"contact token: {FAKE_API_KEY_2}")

    wrapper.answer(question, [chunk_a, chunk_b])

    received_question, received_chunks = fake.calls[0]
    assert "[REDACTED_EMAIL]" in received_question
    assert FAKE_EMAIL not in received_question

    received_a, received_b = received_chunks
    assert "[REDACTED_SECRET]" in received_a.content
    assert FAKE_API_KEY not in received_a.content
    assert FAKE_API_KEY_2 not in received_a.content

    assert "[REDACTED_SECRET]" in received_b.content
    assert FAKE_API_KEY_2 not in received_b.content
    assert FAKE_API_KEY not in received_b.content

    # Identity/other fields untouched -- only `content` was copied with an update.
    assert received_a.chunk_id == "chunk-a"
    assert received_b.chunk_id == "chunk-b"


# ---------------------------------------------------------------------------
# GuardrailedAgentLLM / GuardrailedJudge: one smoke test each.
# ---------------------------------------------------------------------------


def test_step_redacts_message_content() -> None:
    fake = _RecordingAgentLLM(
        AgentStep(
            final_answer="ok",
            usage=TokenUsage(prompt_tokens=1, completion_tokens=1),
        )
    )
    wrapper = GuardrailedAgentLLM(fake, settings=_settings())
    messages = [
        AgentMessage(role="user", content=f"my key is {FAKE_API_KEY}, please help")
    ]
    tools: list[ToolSpec] = []

    wrapper.step(messages, tools)

    received_messages, _ = fake.calls[0]
    assert "[REDACTED_SECRET]" in received_messages[0].content
    assert FAKE_API_KEY not in received_messages[0].content


def test_judge_redacts_input_output_and_reference_facts_independently() -> None:
    fake = _RecordingJudge(JudgeVerdict(reasoning="ok", verdict="PASS"))
    wrapper = GuardrailedJudge(fake, settings=_settings())

    wrapper.judge(
        rubric="judge for correctness",
        input_text=f"the user's email is {FAKE_EMAIL}",
        output_text=f"leaked key {FAKE_API_KEY}",
        reference_facts=[f"token on file: {FAKE_API_KEY_2}"],
    )

    received_rubric, received_input, received_output, received_facts = fake.calls[0]
    assert received_rubric == "judge for correctness"

    assert "[REDACTED_EMAIL]" in received_input
    assert FAKE_EMAIL not in received_input

    assert "[REDACTED_SECRET]" in received_output
    assert FAKE_API_KEY not in received_output

    assert "[REDACTED_SECRET]" in received_facts[0]
    assert FAKE_API_KEY_2 not in received_facts[0]


# ---------------------------------------------------------------------------
# Developer-authored, non-user-content arguments pass through unchanged.
# ---------------------------------------------------------------------------


def test_static_developer_authored_arguments_pass_through_unchanged() -> None:
    metadata = _metadata()
    triage_fake = _RecordingTriageClassifier(_triage_result())
    GuardrailedTriageClassifier(triage_fake, settings=_settings()).classify(
        "hello", metadata
    )
    _, received_metadata = triage_fake.calls[0]
    assert received_metadata is metadata

    tools = [
        ToolSpec(
            name="search",
            description="search the knowledge base",
            parameters={},
            is_destructive=False,
        )
    ]
    agent_fake = _RecordingAgentLLM(
        AgentStep(
            final_answer="ok",
            usage=TokenUsage(prompt_tokens=1, completion_tokens=1),
        )
    )
    GuardrailedAgentLLM(agent_fake, settings=_settings()).step(
        [AgentMessage(role="user", content="hi")], tools
    )
    _, received_tools = agent_fake.calls[0]
    assert received_tools is tools

    judge_fake = _RecordingJudge(JudgeVerdict(reasoning="ok", verdict="PASS"))
    GuardrailedJudge(judge_fake, settings=_settings()).judge(
        "fixed rubric text", "in", "out", []
    )
    received_rubric, _, _, _ = judge_fake.calls[0]
    assert received_rubric == "fixed rubric text"
