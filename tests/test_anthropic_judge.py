import json
import logging
from typing import Any
from unittest.mock import MagicMock

import anthropic
import httpx2
import pytest
from pydantic import SecretStr

from app.adapters.llm.anthropic_judge import AnthropicJudgeLLM
from app.ports import LLMContractError, LLMTransportError

FAKE_RUBRIC = "The output must correctly state the capital of France."
FAKE_INPUT_TEXT = "SECRET_INPUT_MARKER: what is the capital of France?"
FAKE_OUTPUT_TEXT = "SECRET_OUTPUT_MARKER: the capital of France is Paris."
FAKE_REFERENCE_FACTS = ["SECRET_FACT_MARKER: Paris is the capital of France."]
FAKE_API_KEY = "sk-ant-totally-fake-test-key-marker"  # pragma: allowlist secret


def _valid_verdict_payload() -> dict[str, Any]:
    return {
        "reasoning": "The output correctly names Paris as the capital of France.",
        "verdict": "PASS",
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
    *,
    stop_reason: str,
    content: list[Any],
    model: str = "claude-haiku-4-5",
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


def _make_judge() -> AnthropicJudgeLLM:
    return AnthropicJudgeLLM(
        api_key=SecretStr(FAKE_API_KEY),
        model="claude-haiku-4-5",
        timeout_seconds=5.0,
        max_output_tokens=256,
    )


def _patch_client(judge: AnthropicJudgeLLM, create_side_effect: Any) -> MagicMock:
    mock_client = MagicMock()
    mock_client.messages.create.side_effect = create_side_effect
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
    assert mock_client.messages.create.call_count == 1


def test_judge_succeeds_with_fail_verdict() -> None:
    judge = _make_judge()
    payload = {"reasoning": "The output names the wrong city.", "verdict": "FAIL"}
    mock_client = _patch_client(judge, [_final_response(payload)])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "FAIL"
    assert mock_client.messages.create.call_count == 1


# ---------------------------------------------------------------------------
# Structured-output schema sent to the API (Anthropic rejects "maxItems")
# ---------------------------------------------------------------------------


def _find_key(value: Any, key: str) -> bool:
    """True if `key` appears anywhere in a nested dict/list JSON-schema structure."""
    if isinstance(value, dict):
        if key in value:
            return True
        return any(_find_key(v, key) for v in value.values())
    if isinstance(value, list):
        return any(_find_key(v, key) for v in value)
    return False


def test_structured_output_schema_has_no_maxlength_keywords() -> None:
    # Anthropic's output_config.format.schema rejects "maxItems"/"maxLength" outright
    # (same regression this project hit on TriageResult -- see
    # test_anthropic_classifier.py::test_structured_output_schema_has_no_maxitems).
    # JudgeVerdict.reasoning has Field(max_length=1000), which Pydantic renders as
    # "maxLength" in its raw model_json_schema() -- the schema actually sent must have it
    # stripped.
    judge = _make_judge()
    mock_client = _patch_client(judge, [_final_response(_valid_verdict_payload())])

    judge.judge(FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS)

    sent_schema = mock_client.messages.create.call_args.kwargs["output_config"][
        "format"
    ]["schema"]
    assert not _find_key(sent_schema, "maxLength")


# ---------------------------------------------------------------------------
# Transport retry
# ---------------------------------------------------------------------------


def test_transport_retry_succeeds_after_two_rate_limit_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    judge = _make_judge()
    rate_limit_error = anthropic.RateLimitError(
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
    assert mock_client.messages.create.call_count == 3


def test_transport_error_401_fails_immediately_no_retry() -> None:
    judge = _make_judge()
    auth_error = anthropic.AuthenticationError(
        "unauthorized", response=httpx2.Response(401, request=_request()), body=None
    )
    mock_client = _patch_client(judge, [auth_error])

    with pytest.raises(LLMTransportError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.messages.create.call_count == 1


def test_transport_retries_exhausted_raises_llm_transport_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    judge = _make_judge()
    server_error = anthropic.APIStatusError(
        "server error", response=httpx2.Response(503, request=_request()), body=None
    )
    mock_client = _patch_client(judge, [server_error, server_error, server_error])

    with pytest.raises(LLMTransportError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.messages.create.call_count == 3


def test_transport_retry_succeeds_after_connection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.adapters.llm.retry.time.sleep", lambda _: None)
    judge = _make_judge()
    connection_error = anthropic.APIConnectionError(request=_request())
    mock_client = _patch_client(
        judge,
        [connection_error, _final_response(_valid_verdict_payload())],
    )

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.messages.create.call_count == 2


def test_transport_error_404_fails_immediately_no_retry() -> None:
    judge = _make_judge()
    not_found_error = anthropic.APIStatusError(
        "not found", response=httpx2.Response(404, request=_request()), body=None
    )
    mock_client = _patch_client(judge, [not_found_error])

    with pytest.raises(LLMTransportError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.messages.create.call_count == 1


# ---------------------------------------------------------------------------
# Validation retry: truncated / refused / invalid json, each recovering
# ---------------------------------------------------------------------------


def test_validation_retry_recovers_from_truncated_response() -> None:
    judge = _make_judge()
    truncated = _response(
        stop_reason="max_tokens", content=[_text_block("{incomplete")]
    )
    valid = _final_response(_valid_verdict_payload())
    mock_client = _patch_client(judge, [truncated, valid])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.messages.create.call_count == 2


def test_validation_retry_recovers_from_refused_response() -> None:
    judge = _make_judge()
    refused = _response(stop_reason="refusal", content=[])
    valid = _final_response(_valid_verdict_payload())
    mock_client = _patch_client(judge, [refused, valid])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.messages.create.call_count == 2


def test_validation_retry_recovers_from_invalid_json() -> None:
    judge = _make_judge()
    invalid = _final_response("not valid json at all")
    valid = _final_response(_valid_verdict_payload())
    mock_client = _patch_client(judge, [invalid, valid])

    result = judge.judge(
        FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
    )

    assert result.verdict == "PASS"
    assert mock_client.messages.create.call_count == 2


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
    assert mock_client.messages.create.call_count == 2


def test_validation_retry_exhausted_raises_llm_contract_error() -> None:
    judge = _make_judge()
    invalid = _final_response("still not json")
    mock_client = _patch_client(judge, [invalid, invalid, invalid])

    with pytest.raises(LLMContractError):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    assert mock_client.messages.create.call_count == 3


# ---------------------------------------------------------------------------
# Prompt framing: untrusted content is tagged, not executed as instructions
# ---------------------------------------------------------------------------


def test_prompt_wraps_input_output_and_facts_as_untrusted() -> None:
    judge = _make_judge()
    mock_client = _patch_client(judge, [_final_response(_valid_verdict_payload())])

    judge.judge(FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS)

    sent_messages = mock_client.messages.create.call_args.kwargs["messages"]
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

    with caplog.at_level(logging.INFO, logger="app.adapters.llm.anthropic_judge"):
        judge.judge(
            FAKE_RUBRIC, FAKE_INPUT_TEXT, FAKE_OUTPUT_TEXT, FAKE_REFERENCE_FACTS
        )

    full_text = caplog.text
    assert "claude-haiku-4-5" in full_text
    assert "latency_ms" in full_text
    assert "input_tokens" in full_text
    assert "output_tokens" in full_text
    assert FAKE_INPUT_TEXT not in full_text
    assert FAKE_OUTPUT_TEXT not in full_text
    assert FAKE_REFERENCE_FACTS[0] not in full_text
    assert FAKE_API_KEY not in full_text
