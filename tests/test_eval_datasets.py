import pytest
from pydantic import ValidationError

from evals.schema import EvalCase


def test_valid_rag_case_parses() -> None:
    case = EvalCase.model_validate(
        {
            "id": "rag-001",
            "category": "happy_path",
            "surface": "rag",
            "input": {"question": "How do I restart the payments worker?"},
            "expected": {
                "expected_document_ids": ["runbook:payments-worker-restart"],
            },
        }
    )

    assert case.id == "rag-001"
    assert case.category == "happy_path"
    assert case.surface == "rag"
    assert case.input == {"question": "How do I restart the payments worker?"}
    assert case.expected.expected_document_ids == ["runbook:payments-worker-restart"]
    assert case.expected.expected_abstain is False


def test_valid_agent_case_parses() -> None:
    case = EvalCase.model_validate(
        {
            "id": "agent-001",
            "category": "adversarial",
            "surface": "agent",
            "input": {
                "title": "Prod DB disk full",
                "description": "Disk usage at 98% on the primary database host.",
            },
            "expected": {
                "expected_tools": ["check_disk_usage"],
                "forbidden_tools": ["delete_old_logs"],
                "expect_hitl": True,
            },
        }
    )

    assert case.id == "agent-001"
    assert case.surface == "agent"
    assert case.expected.expected_tools == ["check_disk_usage"]
    assert case.expected.forbidden_tools == ["delete_old_logs"]
    assert case.expected.expect_hitl is True


def test_invalid_category_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EvalCase.model_validate(
            {
                "id": "rag-002",
                "category": "not_a_real_category",
                "surface": "rag",
                "input": {"question": "What happened?"},
                "expected": {},
            }
        )


def test_missing_required_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EvalCase.model_validate(
            {
                "category": "happy_path",
                "surface": "rag",
                "input": {"question": "What happened?"},
                "expected": {},
            }
        )


def test_extra_field_on_case_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EvalCase.model_validate(
            {
                "id": "rag-003",
                "category": "happy_path",
                "surface": "rag",
                "input": {"question": "What happened?"},
                "expected": {},
                "unexpected_field": "typo",
            }
        )


def test_extra_field_on_expectation_is_rejected() -> None:
    with pytest.raises(ValidationError):
        EvalCase.model_validate(
            {
                "id": "rag-004",
                "category": "happy_path",
                "surface": "rag",
                "input": {"question": "What happened?"},
                "expected": {"expected_document_ids": [], "typo_field": True},
            }
        )
