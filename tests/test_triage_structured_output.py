"""Scripted-outcome behavior of `FakeTriageClassifier`: success, validation-retry,
and exhaustion — mirroring the observable contract the real LLM adapters provide
(see `openspec/changes/llm-api-integration/design.md`, Decision 11)."""

from datetime import UTC, datetime

import pytest

from app.adapters.llm.retry import MAX_VALIDATION_ATTEMPTS
from app.models.bug_report import Kind, Source
from app.models.triage import Severity, TicketMetadata, TriageCategory, TriageResult
from app.ports import LLMContractError
from tests.fakes import FakeTriageClassifier


def _metadata() -> TicketMetadata:
    return TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.BUG,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _valid_result() -> TriageResult:
    return TriageResult(
        severity=Severity.HIGH,
        category=TriageCategory.BUG,
        summary="Login fails for all users",
        suggested_actions=["Check auth service logs"],
        confidence=0.9,
        reasoning="Stack trace points at the auth middleware.",
    )


def test_successful_classification_with_one_scripted_outcome() -> None:
    valid = _valid_result()
    classifier = FakeTriageClassifier(outcomes=[valid])

    result = classifier.classify("the login button is broken", _metadata())

    assert result == valid
    assert classifier.attempts == 1


def test_invalid_then_valid_outcome_retries_and_returns_the_valid_result() -> None:
    valid = _valid_result()
    classifier = FakeTriageClassifier(outcomes=["invalid", valid])

    result = classifier.classify("the login button is broken", _metadata())

    assert result == valid
    assert classifier.attempts == 2


def test_exhausting_invalid_outcomes_raises_llm_contract_error() -> None:
    classifier = FakeTriageClassifier(
        outcomes=["invalid"] * (MAX_VALIDATION_ATTEMPTS + 2)
    )

    with pytest.raises(LLMContractError):
        classifier.classify("the login button is broken", _metadata())

    assert classifier.attempts == MAX_VALIDATION_ATTEMPTS
