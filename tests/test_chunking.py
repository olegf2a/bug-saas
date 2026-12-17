from datetime import UTC, datetime
from uuid import uuid4

from app.adapters.retrieval.chunking import chunk_incident, chunk_runbook
from app.models.bug_report import BugReportRead, Kind, Source, Status

NAIVE_SLICE_SIZE = 500

RUNBOOK_MD = """## Diagnosis
Check the connection pool metrics first.

## Mitigation
Restart the affected pool.

## Prevention
Add alerting on pool saturation.
"""


def _report(description: str, stack_trace: str | None = None) -> BugReportRead:
    return BugReportRead(
        kind=Kind.BUG,
        source=Source.SENTRY,
        title="Checkout 500s",
        description=description,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        stack_trace=stack_trace,
        id=uuid4(),
        status=Status.QUEUED,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _max_overlap(tail_of: str, head_of: str) -> int:
    """The largest `length` such that `tail_of`'s last `length` chars equal `head_of`'s first
    `length` chars — a black-box way to measure the actual overlap between two chunk bodies
    without depending on `chunk_incident`'s internal overlap arithmetic.
    """
    for length in range(min(len(tail_of), len(head_of)), 0, -1):
        if tail_of[-length:] == head_of[:length]:
            return length
    return 0


# -- chunk_runbook -------------------------------------------------------------------------


def test_three_headed_sections_yield_three_chunks_with_own_breadcrumb_each() -> None:
    chunks = chunk_runbook("Postgres Pool Exhaustion", RUNBOOK_MD)

    assert len(chunks) == 3
    headings = ["Diagnosis", "Mitigation", "Prevention"]
    for index, (chunk, heading) in enumerate(zip(chunks, headings, strict=True)):
        assert chunk.chunk_index == index
        assert chunk.metadata["heading"] == heading
        assert chunk.content.startswith(
            f"[Runbook: Postgres Pool Exhaustion | Section: {heading}]"
        )
        # a chunk's header names its own section, never a sibling's
        for other in headings:
            if other != heading:
                assert f"Section: {other}]" not in chunk.content


def test_runbook_with_no_heading_is_a_single_chunk_titled_only() -> None:
    chunks = chunk_runbook(
        "Standalone Note", "Just a plain paragraph, no headings at all."
    )

    assert len(chunks) == 1
    assert chunks[0].content.startswith("[Runbook: Standalone Note]")
    assert "Section:" not in chunks[0].content.splitlines()[0]


def test_naive_slicing_separates_heading_from_body_but_structural_chunking_does_not() -> (
    None
):
    # Enough filler before the second heading that a naive `text[i:i+500]` slice boundary
    # falls between the heading line and the sentence that belongs to its section.
    overview_filler = "Connection pool metrics are described below in detail. " * 8
    heading_line = "Connection Pool Limits"
    section_padding = "Additional context about this section's scope and audience. " * 2
    key_sentence = "Restart the pool if idle_timeout is exceeded."
    markdown = (
        f"## Overview\n{overview_filler}\n\n"
        f"## {heading_line}\n{section_padding}\n\n{key_sentence}\n"
    )

    naive_slices = [
        markdown[i : i + NAIVE_SLICE_SIZE]
        for i in range(0, len(markdown), NAIVE_SLICE_SIZE)
    ]
    heading_slices = {i for i, s in enumerate(naive_slices) if heading_line in s}
    sentence_slices = {i for i, s in enumerate(naive_slices) if key_sentence in s}
    assert heading_slices, "fixture must place the heading inside some naive slice"
    assert sentence_slices, "fixture must place the sentence inside some naive slice"
    assert heading_slices.isdisjoint(sentence_slices), (
        "fixture should land the heading and its own body sentence in different naive slices"
    )

    chunks = chunk_runbook("Pool Runbook", markdown)
    limits_chunk = next(c for c in chunks if c.metadata["heading"] == heading_line)
    assert heading_line in limits_chunk.content
    assert key_sentence in limits_chunk.content


def test_chunk_runbook_content_hash_covers_full_prefixed_content() -> None:
    import hashlib

    chunks = chunk_runbook("Postgres Pool Exhaustion", RUNBOOK_MD)

    for chunk in chunks:
        assert (
            chunk.content_hash
            == hashlib.sha256(chunk.content.encode("utf-8")).hexdigest()
        )


# -- chunk_incident -------------------------------------------------------------------------


def test_long_incident_is_split_with_overlap_and_bounded_chunk_size() -> None:
    # Each paragraph is unique (carries its own index) so the black-box overlap measurement
    # below cannot be fooled by a merely-repetitive fixture matching at the wrong offset.
    paragraphs = [
        f"Paragraph {n} describes failure scenario {n} in the checkout service, including "
        f"request id case-{n:04d}, the retry count observed for that attempt, and the "
        f"specific downstream dependency that timed out during incident segment {n}. "
        for n in range(20)
    ]
    description = "\n\n".join(paragraphs)
    report = _report(description)

    chunks = chunk_incident(report)

    assert len(chunks) > 1
    header = f"[Incident {report.id} | source=sentry | kind=bug]\n\n"
    for index, chunk in enumerate(chunks):
        assert chunk.chunk_index == index
        assert chunk.content.startswith(header)
        body = chunk.content[len(header) :]
        assert len(body) <= 2400
        assert chunk.metadata["report_id"] == str(report.id)

    for i in range(len(chunks) - 1):
        body_n = chunks[i].content[len(header) :]
        body_next = chunks[i + 1].content[len(header) :]
        overlap = _max_overlap(body_n, body_next)
        assert overlap > 0, "consecutive chunks must overlap"
        # ~15% overlap target: allow a generous band either side of the target ratio.
        assert 0.05 * len(body_n) <= overlap <= 0.3 * len(body_n)


def test_chunk_incident_uses_same_text_construction_as_triage_ticket_text() -> None:
    report = _report(description="something broke", stack_trace="Traceback: boom")

    chunks = chunk_incident(report)

    assert len(chunks) == 1
    body = chunks[0].content.split("\n\n", 1)[1]
    assert body == "Checkout 500s\nsomething broke\nTraceback: boom"


def test_chunk_incident_without_stack_trace_omits_it() -> None:
    report = _report(description="something broke")

    chunks = chunk_incident(report)

    body = chunks[0].content.split("\n\n", 1)[1]
    assert body == "Checkout 500s\nsomething broke"
