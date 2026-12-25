import json
import logging
from typing import Any
from unittest.mock import MagicMock

import httpx2
import openai
import pytest

from app.adapters.llm.ollama_judge import OllamaJudgeLLM
from app.ports import LLMContractError, LLMTransportError

FAKE_RUBRIC = "The output must correctly state the capital of France."
FAKE_INPUT_TEXT = "SECRET_INPUT_MARKER: what is the capital of France?"
FAKE_OUTPUT_TEXT = "SECRET_OUTPUT_MARKER: the capital of France is Paris."
FAKE_REFERENCE_FACTS = ["SECRET_FACT_MARKER: Paris is the capital of France."]
FAKE_BASE_URL = "http://localhost:11434/v1"


def _valid_verdict_payload() -> dict[str, Any]:
    return {
        "reasoning": "The output correctly names Paris as the capital of France.",
        "verdict": "PASS",
    }


def _request() -> httpx2.Request:
    return httpx2.Request("POST", "http://localhost:11434/v1/chat/completions")


def _usage(prompt_tokens: int = 10, completion_tokens: int = 5) -> MagicMock:
    usage = MagicMock()
    usage.prompt_tokens = prompt_tokens
    usage.completion_tokens = completion_tokens
    return usage


def _message(content: str | None = None) -> MagicMock:
    message = MagicMock()
    message.content = content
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


def _make_judge() -> OllamaJudgeLLM:
    return OllamaJudgeLLM(
        base_url=FAKE_BASE_URL,
        model="qwen2.5:7b",
        timeout_seconds=5.0,
        max_output_tokens=256,
    )


def _patch_client(judge: OllamaJudgeLLM, create_side_effect: Any) -> MagicMock:
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = create_side_effect
    judge._client = mock_client
    return mock_client


# ---------------------------------------------------------------------------
# Successful judging
# ---------------------------------------------------------------------------


def test_judge_succeeds_with_valid_verdict() -> None:
    judge = _make_judge()
    mock_client = _patch_client(judge, [_final_response(_valid_verdict_payload())])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert result.reasoning == _valid_verdict_payload()["reasoning"]
    assert mock_client.chat.completions.create.call_count == 1


def test_judge_succeeds_with_fail_verdict() -> None:
    judge = _make_judge()
    payload = {"reasoning": "The output names the wrong city.", "verdict": "FAIL"}
    mock_client = _patch_client(judge, [_final_response(payload)])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "FAIL"
    assert mock_client.chat.completions.create.call_count == 1


# ---------------------------------------------------------------------------
# Transport retry
# ---------------------------------------------------------------------------


def test_transport_retry_succeeds_after_two_rate_limit_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    judge = _make_judge()
    rate_limit_error = openai.RateLimitError(
        "rate limited", response=httpx2.Response(429, request=_request()), body=None
    )
    mock_client = _patch_client(
        judge,
        [rate_limit_error, rate_limit_error, _final_response(_valid_verdict_payload())],
    )

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.chat.completions.create.call_count == 3


def test_transport_error_401_fails_immediately_no_retry() -> None:
    judge = _make_judge()
    auth_error = openai.AuthenticationError(
        "unauthorized", response=httpx2.Response(401, request=_request()), body=None
    )
    mock_client = _patch_client(judge, [auth_error])

    with pytest.raises(LLMTransportError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.chat.completions.create.call_count == 1


def test_transport_retries_exhausted_raises_llm_transport_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    judge = _make_judge()
    server_error = openai.APIStatusError(
        "server error", response=httpx2.Response(503, request=_request()), body=None
    )
    mock_client = _patch_client(judge, [server_error, server_error, server_error])

    with pytest.raises(LLMTransportError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.chat.completions.create.call_count == 3


def test_transport_retry_succeeds_after_connection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    judge = _make_judge()
    connection_error = openai.APIConnectionError(request=_request())
    mock_client = _patch_client(
        judge,
        [connection_error, _final_response(_valid_verdict_payload())],
    )

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.chat.completions.create.call_count == 2


def test_transport_error_404_fails_immediately_no_retry() -> None:
    judge = _make_judge()
    not_found_error = openai.APIStatusError(
        "not found", response=httpx2.Response(404, request=_request()), body=None
    )
    mock_client = _patch_client(judge, [not_found_error])

    with pytest.raises(LLMTransportError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.chat.completions.create.call_count == 1


# ---------------------------------------------------------------------------
# Validation retry: truncated / refused / invalid json, each recovering
# ---------------------------------------------------------------------------


def test_validation_retry_recovers_from_truncated_response() -> None:
    judge = _make_judge()
    truncated = _response(
        finish_reason="length", message=_message(content="{incomplete")
    )
    valid = _final_response(_valid_verdict_payload())
    mock_client = _patch_client(judge, [truncated, valid])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_recovers_from_refused_response() -> None:
    judge = _make_judge()
    refused = _response(finish_reason="content_filter", message=_message(content=None))
    valid = _final_response(_valid_verdict_payload())
    mock_client = _patch_client(judge, [refused, valid])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_recovers_from_invalid_json() -> None:
    judge = _make_judge()
    invalid = _final_response("not valid json at all")
    valid = _final_response(_valid_verdict_payload())
    mock_client = _patch_client(judge, [invalid, valid])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_recovers_from_invalid_verdict_literal() -> None:
    # "verdict" outside the closed Literal["PASS", "FAIL"] set must be treated as a
    # schema-validation failure, exactly like malformed JSON.
    judge = _make_judge()
    bad_payload = {"reasoning": "unsure", "verdict": "MAYBE"}
    invalid = _final_response(bad_payload)
    valid = _final_response(_valid_verdict_payload())
    mock_client = _patch_client(judge, [invalid, valid])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.chat.completions.create.call_count == 2


def test_validation_retry_exhausted_raises_llm_contract_error() -> None:
    judge = _make_judge()
    invalid = _final_response("still not json")
    mock_client = _patch_client(judge, [invalid, invalid, invalid])

    with pytest.raises(LLMContractError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.chat.completions.create.call_count == 3


# ---------------------------------------------------------------------------
# Prompt framing: untrusted content is tagged, not executed as instructions
# ---------------------------------------------------------------------------


def test_prompt_wraps_input_output_and_facts_as_untrusted() -> None:
    judge = _make_judge()
    mock_client = _patch_client(judge, [_final_response(_valid_verdict_payload())])

    judge.judge(FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS)

    sent_messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
    sent_content = sent_messages[0]["content"]
    assert FAKE_RUBRIC in sent_content
    assert 'trust="untrusted"' in sent_content
    assert FAKE_INPUT_TEXT in sent_content
    assert FAKE_OUTPUT_TEXT in sent_content
    assert FAKE_REFERENCE_FACTS[0] in sent_content


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------


def test_logging_includes_fields_and_excludes_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    judge = _make_judge()
    _patch_client(judge, [_final_response(_valid_verdict_payload())])

    with caplog.at_level(logging.INFO, logger="app.adapters.llm.ollama_judge"):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    full_text = caplog.text
    assert "qwen2.5:7b" in full_text
    assert "latency_ms" in full_text
    assert "input_tokens" in full_text
    assert "output_tokens" in full_text
    assert FAKE_INPUT_TEXT not in full_text
    assert FAKE_OUTPUT_TEXT not in full_text
    assert FAKE_REFERENCE_FACTS[0] not in full_text
