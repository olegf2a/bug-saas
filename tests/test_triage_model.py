import pytest
from pydantic import ValidationError

from app.models.triage import (
    Severity,
    TriageCategory,
    TriageEvent,
    TriageEventKind,
    TriageResult,
)


def _valid(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "severity": Severity.HIGH,
        "category": TriageCategory.BUG,
        "summary": "Login fails for all users",
        "suggested_actions": ["Check auth service logs"],
        "confidence": 0.8,
        "reasoning": "Stack trace points at the auth middleware.",
    }
    data.update(overrides)
    return data


def test_valid_triage_result_constructs() -> None:
    result = TriageResult(**_valid())  # type: ignore[arg-type]

    assert result.severity is Severity.HIGH
    assert result.category is TriageCategory.BUG
    assert result.suggested_actions == ["Check auth service logs"]


def test_extra_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        TriageResult(**_valid(extra_field="nope"))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "overrides",
    [
        {"summary": ""},
        {"summary": "x" * 281},
        {"suggested_actions": []},
        {"suggested_actions": ["x" * 201]},
        {"suggested_actions": [f"action {i}" for i in range(6)]},
        {"confidence": -0.1},
        {"confidence": 1.1},
        {"reasoning": ""},
        {"reasoning": "x" * 1001},
    ],
)
def test_field_limit_violation_is_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TriageResult(**_valid(**overrides))  # type: ignore[arg-type]


def test_critical_with_low_confidence_is_rejected_with_named_invariant() -> None:
    with pytest.raises(ValidationError) as exc_info:
        TriageResult(**_valid(severity=Severity.CRITICAL, confidence=0.2))  # type: ignore[arg-type]

    assert "severity=critical requires confidence >= 0.5" in str(exc_info.value)


def test_critical_with_sufficient_confidence_is_accepted() -> None:
    result = TriageResult(**_valid(severity=Severity.CRITICAL, confidence=0.5))  # type: ignore[arg-type]

    assert result.severity is Severity.CRITICAL


def test_triage_event_done_carries_result() -> None:
    result = TriageResult(**_valid())  # type: ignore[arg-type]
    event = TriageEvent(kind=TriageEventKind.DONE, result=result)

    assert event.kind is TriageEventKind.DONE
    assert event.result == result


def test_triage_event_kind_has_error_kind() -> None:
    event = TriageEvent(kind=TriageEventKind.ERROR)

    assert event.kind is TriageEventKind.ERROR
    assert event.result is None
