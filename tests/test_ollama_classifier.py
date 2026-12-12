import json
import logging
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

import httpx2
import openai
import pytest

from app.adapters.llm.ollama_classifier import OllamaTriageClassifier
from app.adapters.llm.source_owners import SOURCE_OWNERS
from app.models.bug_report import BugReportRead, Kind, Source, Status
from app.models.triage import Severity, TicketMetadata, TriageCategory, TriageEventKind
from app.ports import LLMContractError, LLMTransportError

FAKE_TICKET_TEXT = "SECRET_TICKET_MARKER: the login button is broken on checkout"
FAKE_BASE_URL = "http://localhost:11434/v1"


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _valid_result_payload() -> dict[str, Any]:
    return {
        "severity": "high",
        "category": "bug",
        "summary": "Login button broken",
        "suggested_actions": ["Investigate checkout flow"],
        "confidence": 0.8,
        "reasoning": "Clear reproducible bug report",
    }


def _request() -> httpx2.Request:
    return httpx2.Request("POST", "http://localhost:11434/v1/chat/completions")


def _usage(prompt_tokens: int = 10, completion_tokens: int = 5) -> MagicMock:
    usage = MagicMock()
    usage.prompt_tokens = prompt_tokens
    usage.completion_tokens = completion_tokens
    return usage


def _tool_call(
    name: str, arguments: dict[str, Any], call_id: str = "call_1"
) -> MagicMock:
    tool_call = MagicMock()
    tool_call.id = call_id
    tool_call.function.name = name
    tool_call.function.arguments = json.dumps(arguments)
    return tool_call


def _message(
    content: str | None = None, tool_calls: list[Any] | None = None
) -> MagicMock:
    message = MagicMock()
    message.content = content
    message.tool_calls = tool_calls
    return message


def _response(
    *,
    finish_reason: str,
    message: MagicMock,
    model: str = "qwen2.5:7b",
) -> MagicMock:
    choice = MagicMock()
    choice.finish_reason = finish_reason
    choice.message = message
    response = MagicMock()
    response.choices = [choice]
    response.model = model
    response.usage = _usage()
    return response


def _final_response(payload: dict[str, Any] | str) -> MagicMock:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return _response(finish_reason="stop", message=_message(content=text))


class _StubRecentReports:
    def __init__(self) -> None:
        self.calls: list[tuple[Source, int]] = []

    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]:
        self.calls.append((source, limit))
        return [
            BugReportRead(
                kind=Kind.BUG,
                source=source,
                title="recent report",
                description="d",
                occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
                id=uuid4(),
                status=Status.QUEUED,
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        ]


def _make_classifier(
    recent_reports: _StubRecentReports | None = None,
) -> OllamaTriageClassifier:
    return OllamaTriageClassifier(
        base_url=FAKE_BASE_URL,
        model="qwen2.5:7b",
        timeout_seconds=5.0,
        max_output_tokens=256,
        recent_reports=recent_reports or _StubRecentReports(),
        owners=SOURCE_OWNERS,
    )


def _patch_client(
    classifier: OllamaTriageClassifier, create_side_effect: Any
) -> MagicMock:
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = create_side_effect
    classifier._client = mock_client
    return mock_client


# ---------------------------------------------------------------------------
# Successful classification, no tool calls
# ---------------------------------------------------------------------------


def test_classify_succeeds_with_no_tool_calls() -> None:
    classifier = _make_classifier()
    mock_client = _patch_client(classifier, [_final_response(_valid_result_payload())])

    result = classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert result.severity == Severity.HIGH
    assert result.category == TriageCategory.BUG
    assert mock_client.chat.completions.create.call_count == 1


# ---------------------------------------------------------------------------
# Successful classification with 1-2 tool calls first
# ---------------------------------------------------------------------------


def test_classify_stream_makes_tool_calls_before_final_answer() -> None:
    stub = _StubRecentReports()
    classifier = _make_classifier(stub)
    tool_response = _response(
        finish_reason="tool_calls",
        message=_message(
            tool_calls=[
                _tool_call("lookup_recent_reports", {"source": "sentry", "limit": 3})
            ]
        ),
    )
    final_response = _final_response(_valid_result_payload())
    _patch_client(classifier, [tool_response, final_response])

    events = list(classifier.classify_stream(FAKE_TICKET_TEXT, _metadata()))

    kinds = [e.kind for e in events]
    assert TriageEventKind.TOOL_START in kinds
    assert TriageEventKind.TOOL_RESULT in kinds
    assert kinds[-1] == TriageEventKind.DONE
    assert events[-1].result is not None
    assert events[-1].result.severity == Severity.HIGH
    assert stub.calls == [(Source.SENTRY, 3)]


def test_classify_stream_handles_two_tool_call_rounds() -> None:
    stub = _StubRecentReports()
    classifier = _make_classifier(stub)
    tool_response_1 = _response(
        finish_reason="tool_calls",
        message=_message(
            tool_calls=[
                _tool_call("lookup_recent_reports", {"source": "sentry"}, "call_1")
            ]
        ),
    )
    tool_response_2 = _response(
        finish_reason="tool_calls",
        message=_message(
            tool_calls=[_tool_call("get_source_owner", {"source": "sentry"}, "call_2")]
        ),
    )
    final_response = _final_response(_valid_result_payload())
    mock_client = _patch_client(
        classifier, [tool_response_1, tool_response_2, final_response]
    )

    events = list(classifier.classify_stream(FAKE_TICKET_TEXT, _metadata()))

    tool_start_names = [
        e.tool_name for e in events if e.kind is TriageEventKind.TOOL_START
    ]
    assert tool_start_names == ["lookup_recent_reports", "get_source_owner"]
    assert events[-1].kind is TriageEventKind.DONE
    # 2 tool rounds + 1 final structured call
    assert mock_client.chat.completions.create.call_count == 3


# ---------------------------------------------------------------------------
# Hitting max_tool_rounds=4
# ---------------------------------------------------------------------------


def test_tool_round_limit_stops_after_four_rounds() -> None:
    classifier = _make_classifier()

    def always_tool_calls(*args: Any, **kwargs: Any) -> MagicMock:
        # Only called while tools= is present in the request (tool-use rounds).
        if "tools" in kwargs:
            return _response(
                finish_reason="tool_calls",
                message=_message(
                    tool_calls=[_tool_call("get_source_owner", {"source": "sentry"})]
                ),
            )
        return _final_response(_valid_result_payload())

    mock_client = _patch_client(classifier, always_tool_calls)

    events = list(classifier.classify_stream(FAKE_TICKET_TEXT, _metadata()))

    tool_use_calls = [
        call
        for call in mock_client.chat.completions.create.call_args_list
        if "tools" in call.kwargs
    ]
    assert len(tool_use_calls) == 4
    assert events[-1].kind is TriageEventKind.DONE


# ---------------------------------------------------------------------------
# Transport retry
# ---------------------------------------------------------------------------


def test_transport_retry_succeeds_after_two_rate_limit_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    classifier = _make_classifier()
    rate_limit_error = openai.RateLimitError(
        "rate limited", response=httpx2.Response(429, request=_request()), body=None
    )
    mock_client = _patch_client(
        classifier,
        [rate_limit_error, rate_limit_error, _final_response(_valid_result_payload())],
    )

    result = classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert result.severity == Severity.HIGH
    assert mock_client.chat.completions.create.call_count == 3


def test_transport_error_401_fails_immediately_no_retry() -> None:
    classifier = _make_classifier()
    auth_error = openai.AuthenticationError(
        "unauthorized", response=httpx2.Response(401, request=_request()), body=None
    )
    mock_client = _patch_client(classifier, [auth_error])

    with pytest.raises(LLMTransportError):
        classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert mock_client.chat.completions.create.call_count == 1


def test_transport_retries_exhausted_raises_llm_transport_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    classifier = _make_classifier()
    server_error = openai.APIStatusError(
        "server error", response=httpx2.Response(503, request=_request()), body=None
    )
    mock_client = _patch_client(classifier, [server_error, server_error, server_error])

    with pytest.raises(LLMTransportError):
        classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert mock_client.chat.completions.create.call_count == 3


def test_transport_retry_succeeds_after_connection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    classifier = _make_classifier()
    connection_error = openai.APIConnectionError(request=_request())
    mock_client = _patch_client(
        classifier,
        [connection_error, _final_response(_valid_result_payload())],
    )

    result = classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert result.severity == Severity.HIGH
    assert mock_client.chat.completions.create.call_count == 2


def test_transport_error_404_fails_immediately_no_retry() -> None:
    classifier = _make_classifier()
    not_found_error = openai.APIStatusError(
        "not found", response=httpx2.Response(404, request=_request()), body=None
    )
    mock_client = _patch_client(classifier, [not_found_error])

    with pytest.raises(LLMTransportError):
        classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert mock_client.chat.completions.create.call_count == 1


# ---------------------------------------------------------------------------
# Validation retry: truncated / refused / invalid json, each recovering
# ---------------------------------------------------------------------------


def test_validation_retry_recovers_from_truncated_response() -> None:
    classifier = _make_classifier()
    truncated = _response(
        finish_reason="length", message=_message(content="{incomplete")
    )
    valid = _final_response(_valid_result_payload())
    mock_client = _patch_client(classifier, [truncated, valid])

    result = classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert result.severity == Severity.HIGH
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_recovers_from_refused_response() -> None:
    classifier = _make_classifier()
    refused = _response(finish_reason="content_filter", message=_message(content=None))
    valid = _final_response(_valid_result_payload())
    mock_client = _patch_client(classifier, [refused, valid])

    result = classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert result.severity == Severity.HIGH
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_recovers_from_invalid_json() -> None:
    classifier = _make_classifier()
    invalid = _final_response("not valid json at all")
    valid = _final_response(_valid_result_payload())
    mock_client = _patch_client(classifier, [invalid, valid])

    result = classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert result.severity == Severity.HIGH
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_recovers_from_business_invariant_violation() -> None:
    classifier = _make_classifier()
    bad_payload = _valid_result_payload()
    bad_payload["severity"] = "critical"
    bad_payload["confidence"] = 0.1  # violates critical => confidence >= 0.5
    invalid = _final_response(bad_payload)
    valid = _final_response(_valid_result_payload())
    mock_client = _patch_client(classifier, [invalid, valid])

    result = classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert result.severity == Severity.HIGH
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_exhausted_raises_llm_contract_error() -> None:
    classifier = _make_classifier()
    invalid = _final_response("still not json")
    mock_client = _patch_client(classifier, [invalid, invalid, invalid])

    with pytest.raises(LLMContractError):
        classifier.classify(FAKE_TICKET_TEXT, _metadata())

    assert mock_client.chat.completions.create.call_count == 3


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------


def test_logging_includes_fields_and_excludes_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    classifier = _make_classifier()
    _patch_client(classifier, [_final_response(_valid_result_payload())])

    with caplog.at_level(logging.INFO, logger="app.adapters.llm.ollama_classifier"):
        classifier.classify(FAKE_TICKET_TEXT, _metadata())

    full_text = caplog.text
    assert "qwen2.5:7b" in full_text
    assert "latency_ms" in full_text
    assert "input_tokens" in full_text
    assert "output_tokens" in full_text
    assert FAKE_TICKET_TEXT not in full_text
