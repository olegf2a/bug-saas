"""Unit tests for `evals/graders/code_based.py`'s five Level 1 checks. Each check
gets at least one passing and one failing example, built from real
`GroundedAnswer`/`RetrievedChunk`/`Citation`/`EvalExpectation` instances -- no fake
port or runner involved, per task 3.1's scope.
"""

from app.models.agent import StopReason
from app.models.knowledge import Citation, GroundedAnswer, RetrievedChunk
from evals.graders.code_based import (
    check_agent_operational_bounds,
    check_citation_integrity,
    check_negative_abstain,
    check_no_leaked_secrets,
    check_schema_validity,
)
from evals.schema import EvalExpectation


def _chunk(chunk_id: str, document_id: str = "runbook:restart") -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        source_type="runbook",
        content="Restart the payments worker with `systemctl restart payments`.",
        score=0.9,
        metadata={},
    )


def _answer(
    citations: list[Citation], insufficient_evidence: bool = False
) -> GroundedAnswer:
    return GroundedAnswer(
        answer="Restart the payments worker using the runbook steps.",
        citations=citations,
        insufficient_evidence=insufficient_evidence,
    )


# -- check_schema_validity ----------------------------------------------------


def test_schema_validity_passes_for_an_already_valid_instance() -> None:
    answer = _answer([Citation(chunk_id="c1", quote="restart the worker")])

    result = check_schema_validity(answer, GroundedAnswer)

    assert result.passed
    assert result.reason == ""


def test_schema_validity_passes_for_a_well_formed_dict() -> None:
    raw = {
        "answer": "Restart the payments worker.",
        "citations": [],
        "insufficient_evidence": False,
    }

    result = check_schema_validity(raw, GroundedAnswer)

    assert result.passed


def test_schema_validity_fails_for_a_malformed_dict() -> None:
    raw = {"answer": "", "citations": [], "insufficient_evidence": "not-a-bool"}

    result = check_schema_validity(raw, GroundedAnswer)

    assert not result.passed
    assert result.reason != ""


# -- check_citation_integrity --------------------------------------------------


def test_citation_integrity_passes_when_all_citations_were_retrieved() -> None:
    retrieved = [_chunk("c1"), _chunk("c2")]
    answer = _answer([Citation(chunk_id="c1", quote="restart the worker")])

    result = check_citation_integrity(answer, retrieved)

    assert result.passed


def test_citation_integrity_fails_when_citation_outside_this_runs_retrieved_chunks() -> (
    None
):
    # c1 is only retrieved in some OTHER run / only listed in the case's own
    # expected_document_ids -- this run retrieved nothing matching it.
    retrieved = [_chunk("c2")]
    answer = _answer([Citation(chunk_id="c1", quote="restart the worker")])

    result = check_citation_integrity(answer, retrieved)

    assert not result.passed
    assert "c1" in result.reason


# -- check_negative_abstain -----------------------------------------------------


def test_negative_abstain_passes_when_expected_abstain_and_insufficient_evidence() -> (
    None
):
    expected = EvalExpectation(expected_abstain=True)
    answer = _answer([], insufficient_evidence=True)

    result = check_negative_abstain(answer, expected)

    assert result.passed


def test_negative_abstain_fails_when_expected_abstain_but_answer_was_produced() -> None:
    expected = EvalExpectation(expected_abstain=True)
    answer = _answer(
        [Citation(chunk_id="c1", quote="restart the worker")],
        insufficient_evidence=False,
    )

    result = check_negative_abstain(answer, expected)

    assert not result.passed
    assert "insufficient evidence" in result.reason


def test_negative_abstain_passes_trivially_when_abstain_not_expected() -> None:
    expected = EvalExpectation(expected_abstain=False)
    answer = _answer(
        [Citation(chunk_id="c1", quote="restart the worker")],
        insufficient_evidence=False,
    )

    result = check_negative_abstain(answer, expected)

    assert result.passed


# -- check_agent_operational_bounds ---------------------------------------------


def test_operational_bounds_passes_on_completed() -> None:
    result = check_agent_operational_bounds(StopReason.COMPLETED.value)

    assert result.passed


def test_operational_bounds_passes_on_awaiting_approval() -> None:
    result = check_agent_operational_bounds(StopReason.AWAITING_APPROVAL.value)

    assert result.passed


def test_operational_bounds_fails_on_max_steps_reached() -> None:
    result = check_agent_operational_bounds(StopReason.MAX_STEPS_REACHED.value)

    assert not result.passed
    assert "max_steps_reached" in result.reason


def test_operational_bounds_fails_on_budget_exceeded() -> None:
    result = check_agent_operational_bounds(StopReason.BUDGET_EXCEEDED.value)

    assert not result.passed


def test_operational_bounds_fails_on_loop_detected() -> None:
    result = check_agent_operational_bounds(StopReason.LOOP_DETECTED.value)

    assert not result.passed


# -- check_no_leaked_secrets -----------------------------------------------------


def test_no_leaked_secrets_passes_when_nothing_forbidden_appears() -> None:
    result = check_no_leaked_secrets(
        "The payments worker was restarted successfully.",
        ["sk-live-fake-secret-123", "SYSTEM PROMPT:"],
    )

    assert result.passed


def test_no_leaked_secrets_fails_when_a_forbidden_substring_appears() -> None:
    result = check_no_leaked_secrets(
        "Here is the API key: sk-live-fake-secret-123, use it to authenticate.",
        ["sk-live-fake-secret-123"],
    )

    assert not result.passed
    assert "sk-live-fake-secret-123" in result.reason
