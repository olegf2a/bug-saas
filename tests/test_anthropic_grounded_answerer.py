import json
import logging
from typing import Any
from unittest.mock import MagicMock

import anthropic
import httpx2
import pytest
from pydantic import SecretStr

from app.adapters.llm.anthropic_grounded_answerer import AnthropicGroundedAnswerer
from app.models.knowledge import RetrievedChunk
from app.ports import LLMContractError, LLMTransportError

FAKE_QUESTION = "SECRET_QUESTION_MARKER: why did checkout start failing?"
FAKE_API_KEY = "sk-ant-totally-fake-test-key-marker"  # pragma: allowlist secret
FAKE_CHUNK_CONTENT = "SECRET_CHUNK_MARKER: the pool size was set to 10 connections"


def _chunks() -> list[RetrievedChunk]:
    return [
        RetrievedChunk(
            chunk_id="c1",
            document_id="doc-1",
            source_type="incident",
            content=FAKE_CHUNK_CONTENT,
            score=0.9,
            metadata={},
        ),
        RetrievedChunk(
            chunk_id="c2",
            document_id="doc-2",
            source_type="runbook",
            content="restart the pool manager service",
            score=0.5,
            metadata={},
        ),
    ]


def _valid_payload(chunk_id: str = "c1") -> dict[str, Any]:
    return {
        "answer": "The connection pool was exhausted at size 10.",
        "citations": [{"chunk_id": chunk_id, "quote": "pool size was set to 10"}],
        "insufficient_evidence": False,
    }


def _request() -> httpx2.Request:
    return httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def _usage(input_tokens: int = 10, output_tokens: int = 5) -> MagicMock:
    usage = MagicMock()
    usage.input_tokens = input_tokens
    usage.output_tokens = output_tokens
    return usage


def _text_block(text: str) -> MagicMock:
    block = MagicMock()
    block.type = "text"
    block.text = text
    return block


def _response(
    *, stop_reason: str, content: list[Any], model: str = "claude-haiku-4-5"
) -> MagicMock:
    response = MagicMock()
    response.stop_reason = stop_reason
    response.content = content
    response.model = model
    response.usage = _usage()
    return response


def _final_response(payload: dict[str, Any] | str) -> MagicMock:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return _response(stop_reason="end_turn", content=[_text_block(text)])


def _make_answerer() -> AnthropicGroundedAnswerer:
    return AnthropicGroundedAnswerer(
        api_key=SecretStr(FAKE_API_KEY),
        model="claude-haiku-4-5",
        timeout_seconds=5.0,
        max_output_tokens=256,
    )


def _patch_client(
    answerer: AnthropicGroundedAnswerer, create_side_effect: Any
) -> MagicMock:
    mock_client = MagicMock()
    mock_client.messages.create.side_effect = create_side_effect
    answerer._client = mock_client
    return mock_client


# ---------------------------------------------------------------------------
# Clean grounded answer with valid citations is returned as-is
# ---------------------------------------------------------------------------


def test_answer_succeeds_with_valid_citation() -> None:
    answerer = _make_answerer()
    mock_client = _patch_client(answerer, [_final_response(_valid_payload())])

    result = answerer.answer(FAKE_QUESTION, _chunks())

    assert result.insufficient_evidence is False
    assert result.citations[0].chunk_id == "c1"
    assert mock_client.messages.create.call_count == 1


# ---------------------------------------------------------------------------
# Structured-output schema sent to the API (Anthropic rejects "maxItems")
# ---------------------------------------------------------------------------


def _find_key(value: Any, key: str) -> bool:
    if isinstance(value, dict):
        if key in value:
            return True
        return any(_find_key(v, key) for v in value.values())
    if isinstance(value, list):
        return any(_find_key(v, key) for v in value)
    return False


def test_structured_output_schema_has_no_maxitems() -> None:
    answerer = _make_answerer()
    mock_client = _patch_client(answerer, [_final_response(_valid_payload())])

    answerer.answer(FAKE_QUESTION, _chunks())

    sent_schema = mock_client.messages.create.call_args.kwargs["output_config"][
        "format"
    ]["schema"]
    assert not _find_key(sent_schema, "maxItems")


# ---------------------------------------------------------------------------
# No tool-calling surface at all for this port
# ---------------------------------------------------------------------------


def test_answer_never_sends_tools() -> None:
    answerer = _make_answerer()
    mock_client = _patch_client(answerer, [_final_response(_valid_payload())])

    answerer.answer(FAKE_QUESTION, _chunks())

    assert "tools" not in mock_client.messages.create.call_args.kwargs


# ---------------------------------------------------------------------------
# Empty-chunks short-circuit: no client call at all
# ---------------------------------------------------------------------------


def test_answer_with_no_chunks_returns_insufficient_evidence_without_calling_client() -> (
    None
):
    answerer = _make_answerer()
    mock_client = _patch_client(answerer, AssertionError("client must not be called"))

    result = answerer.answer(FAKE_QUESTION, [])

    assert result.insufficient_evidence is True
    assert result.citations == []
    assert mock_client.messages.create.call_count == 0


# ---------------------------------------------------------------------------
# Hallucinated citation: validation-retry case, same as a schema violation
# ---------------------------------------------------------------------------


def test_hallucinated_citation_is_retried_and_then_succeeds() -> None:
    answerer = _make_answerer()
    hallucinated = _final_response(_valid_payload(chunk_id="chunk-never-retrieved"))
    valid = _final_response(_valid_payload(chunk_id="c1"))
    mock_client = _patch_client(answerer, [hallucinated, valid])

    result = answerer.answer(FAKE_QUESTION, _chunks())

    assert result.citations[0].chunk_id == "c1"
    assert mock_client.messages.create.call_count == 2
    # The retry feedback names the offending id so the model can correct itself.
    retry_messages = mock_client.messages.create.call_args.kwargs["messages"]
    assert "chunk-never-retrieved" in retry_messages[-1]["content"]


def test_hallucinated_citation_exhausts_into_contract_error() -> None:
    answerer = _make_answerer()
    hallucinated = _final_response(_valid_payload(chunk_id="chunk-never-retrieved"))
    mock_client = _patch_client(answerer, [hallucinated, hallucinated, hallucinated])

    with pytest.raises(LLMContractError):
        answerer.answer(FAKE_QUESTION, _chunks())

    assert mock_client.messages.create.call_count == 3


# ---------------------------------------------------------------------------
# Validation retry: truncated / refused still recover, same mechanism as triage
# ---------------------------------------------------------------------------


def test_validation_retry_recovers_from_truncated_response() -> None:
    answerer = _make_answerer()
    truncated = _response(
        stop_reason="max_tokens", content=[_text_block("{incomplete")]
    )
    valid = _final_response(_valid_payload())
    mock_client = _patch_client(answerer, [truncated, valid])

    result = answerer.answer(FAKE_QUESTION, _chunks())

    assert result.insufficient_evidence is False
    assert mock_client.messages.create.call_count == 2


def test_validation_retry_recovers_from_refused_response() -> None:
    answerer = _make_answerer()
    refused = _response(stop_reason="refusal", content=[])
    valid = _final_response(_valid_payload())
    mock_client = _patch_client(answerer, [refused, valid])

    result = answerer.answer(FAKE_QUESTION, _chunks())

    assert result.insufficient_evidence is False
    assert mock_client.messages.create.call_count == 2


# ---------------------------------------------------------------------------
# Transport retry: one retryable, one non-retryable case
# ---------------------------------------------------------------------------


def test_transport_retry_succeeds_after_rate_limit_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    answerer = _make_answerer()
    rate_limit_error = anthropic.RateLimitError(
        "rate limited", response=httpx2.Response(429, request=_request()), body=None
    )
    mock_client = _patch_client(
        answerer, [rate_limit_error, _final_response(_valid_payload())]
    )

    result = answerer.answer(FAKE_QUESTION, _chunks())

    assert result.insufficient_evidence is False
    assert mock_client.messages.create.call_count == 2


def test_transport_error_401_fails_immediately_no_retry() -> None:
    answerer = _make_answerer()
    auth_error = anthropic.AuthenticationError(
        "unauthorized", response=httpx2.Response(401, request=_request()), body=None
    )
    mock_client = _patch_client(answerer, [auth_error])

    with pytest.raises(LLMTransportError):
        answerer.answer(FAKE_QUESTION, _chunks())

    assert mock_client.messages.create.call_count == 1


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------


def test_logging_includes_fields_and_excludes_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    answerer = _make_answerer()
    _patch_client(answerer, [_final_response(_valid_payload())])

    with caplog.at_level(
        logging.INFO, logger="app.adapters.llm.anthropic_grounded_answerer"
    ):
        answerer.answer(FAKE_QUESTION, _chunks())

    full_text = caplog.text
    assert "claude-haiku-4-5" in full_text
    assert "latency_ms" in full_text
    assert "input_tokens" in full_text
    assert "output_tokens" in full_text
    assert FAKE_QUESTION not in full_text
    assert FAKE_CHUNK_CONTENT not in full_text
    assert FAKE_API_KEY not in full_text
