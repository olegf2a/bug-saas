"""Task 4.4: verify the static system/tool-instruction prefix built by the classifier and
grounded-answerer adapters is byte-identical across calls with different dynamic content
(metadata, ticket text, question, retrieved chunks) -- a prerequisite for provider-side
prompt caching, which only reuses prefix tokens that are byte-for-byte identical across
calls.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.adapters.llm.anthropic_classifier import STATIC_INSTRUCTION as ANTHROPIC_STATIC
from app.adapters.llm.anthropic_classifier import (
    _build_initial_messages as anthropic_build_initial_messages,
)
from app.adapters.llm.grounded_answerer import _INSTRUCTION as GROUNDED_INSTRUCTION
from app.adapters.llm.grounded_answerer import build_messages
from app.adapters.llm.ollama_classifier import STATIC_INSTRUCTION as OLLAMA_STATIC
from app.adapters.llm.ollama_classifier import (
    _build_initial_messages as ollama_build_initial_messages,
)
from app.models.bug_report import Kind, Source
from app.models.knowledge import RetrievedChunk
from app.models.triage import TicketMetadata


def test_anthropic_classifier_static_prefix_is_byte_identical_across_calls() -> None:
    metadata_a = TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.ALERT,
        occurred_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    metadata_b = TicketMetadata(
        source=Source.JIRA, kind=Kind.BUG, occurred_at=datetime(2025, 6, 15, tzinfo=UTC)
    )

    messages_a = anthropic_build_initial_messages("ticket text one", metadata_a)
    messages_b = anthropic_build_initial_messages(
        "a completely different ticket", metadata_b
    )

    content_a = messages_a[0]["content"]
    content_b = messages_b[0]["content"]
    assert content_a.startswith(ANTHROPIC_STATIC)
    assert content_b.startswith(ANTHROPIC_STATIC)

    # Sanity check: the static constant itself must carry none of the dynamic values used
    # in either call above.
    for dynamic_value in (
        "sentry",
        "alert",
        "jira",
        "bug",
        "2024-01-01",
        "2025-06-15",
        "ticket text one",
        "a completely different ticket",
    ):
        assert dynamic_value not in ANTHROPIC_STATIC


def test_ollama_classifier_static_prefix_is_byte_identical_across_calls() -> None:
    metadata_a = TicketMetadata(
        source=Source.SENTRY,
        kind=Kind.ALERT,
        occurred_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    metadata_b = TicketMetadata(
        source=Source.JIRA, kind=Kind.BUG, occurred_at=datetime(2025, 6, 15, tzinfo=UTC)
    )

    messages_a = ollama_build_initial_messages("ticket text one", metadata_a)
    messages_b = ollama_build_initial_messages(
        "a completely different ticket", metadata_b
    )

    content_a = messages_a[0]["content"]
    content_b = messages_b[0]["content"]
    assert content_a.startswith(OLLAMA_STATIC)
    assert content_b.startswith(OLLAMA_STATIC)

    for dynamic_value in (
        "sentry",
        "alert",
        "jira",
        "bug",
        "2024-01-01",
        "2025-06-15",
        "ticket text one",
        "a completely different ticket",
    ):
        assert dynamic_value not in OLLAMA_STATIC


def test_grounded_answerer_static_prefix_is_byte_identical_across_calls() -> None:
    chunks_a = [
        RetrievedChunk(
            chunk_id="chunk-1",
            document_id="doc-1",
            source_type="runbook",
            content="first chunk content",
            score=0.9,
            metadata={},
        )
    ]
    chunks_b = [
        RetrievedChunk(
            chunk_id="chunk-2",
            document_id="doc-2",
            source_type="faq",
            content="second, unrelated chunk content",
            score=0.5,
            metadata={},
        )
    ]

    messages_a = build_messages("What is the first question?", chunks_a)
    messages_b = build_messages("What is a totally different question?", chunks_b)

    content_a = messages_a[0]["content"]
    content_b = messages_b[0]["content"]
    assert content_a.startswith(GROUNDED_INSTRUCTION)
    assert content_b.startswith(GROUNDED_INSTRUCTION)
