"""Structural chunking for runbooks and recursive chunking for incidents.

Both functions are pure string/list logic over `BugReportRead`/`ChunkRecord` (the Pydantic
models in `app.models`): no `app.ports`, SQLAlchemy or psycopg import, so they are unit-tested
without a database — see `openspec/changes/hybrid-rag/design.md`, Decision 4.

`chunk_runbook` splits on markdown heading lines (`#`, `##`, `###`) and prefixes every chunk
with a contextual header built from the heading breadcrumb seen so far, the same idea
`adapters/llm/tools.py` uses for truncation and `adapters/llm/retry.py` uses for backoff: one
small, pure helper module per concern, reused by whichever adapter needs it (here,
`PgKnowledgeIndexRepository`'s indexing pipeline, via `services/indexing.py`'s `index_all` and
the chunker closure in `scripts/index_knowledge.py`).

`chunk_incident` reuses `services/triage.py`'s `_ticket_text` concatenation (title, then
description, then stack trace if present, each separated by a single newline) so the text a
human or the triage classifier sees and the text that gets indexed never silently diverge, then
recursively splits it on paragraph/sentence boundaries into ~1600-2400 character windows with
~15% overlap.
"""

from __future__ import annotations

import re
from hashlib import sha256

from app.models.bug_report import BugReportRead
from app.models.knowledge import ChunkRecord

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.*)$")

# Recursive incident splitter: character counts, not tokens (see Decision 4's rejected
# alternative on `tiktoken`) — these are size *targets*, not hard limits.
_MIN_CHUNK_CHARS = 1600
_MAX_CHUNK_CHARS = 2400
_OVERLAP_RATIO = 0.15
_PARAGRAPH_BREAK = "\n\n"
_SENTENCE_BREAK = ". "


def _content_hash(content: str) -> str:
    return sha256(content.encode("utf-8")).hexdigest()


def _runbook_sections(markdown: str) -> list[tuple[str, str]]:
    """Split `markdown` into `(breadcrumb, body)` pairs, one per heading seen (plus a leading
    pair for any preamble before the first heading). `breadcrumb` is the " > "-joined chain of
    heading text from level 1 down to the current heading's level, e.g. a `#` title followed by
    a `##` section yields breadcrumb `"Title > Section"` for that section's body.
    """
    stack: dict[int, str] = {}
    sections: list[tuple[str, str]] = []
    breadcrumb = ""
    body_lines: list[str] = []

    for line in markdown.splitlines():
        match = _HEADING_RE.match(line)
        if match is None:
            body_lines.append(line)
            continue

        sections.append((breadcrumb, "\n".join(body_lines)))
        level = len(match.group(1))
        heading_text = match.group(2).strip()
        for deeper_level in [lvl for lvl in stack if lvl >= level]:
            del stack[deeper_level]
        stack[level] = heading_text
        breadcrumb = " > ".join(stack[lvl] for lvl in sorted(stack))
        body_lines = []

    sections.append((breadcrumb, "\n".join(body_lines)))
    return sections


def chunk_runbook(title: str, markdown: str) -> list[ChunkRecord]:
    """Split `markdown` on `^#{1,3}\\s` heading lines into one `ChunkRecord` per section body.

    Each chunk's `content` is prefixed with a contextual header naming `title` and the section's
    heading breadcrumb, e.g. `"[Runbook: {title} | Section: {breadcrumb}]\\n\\n{body}"`. A
    section with an empty body (e.g. a `#` title line immediately followed by another heading)
    contributes no chunk — it only updates the breadcrumb for sections that follow. A document
    with no heading at all is still returned as exactly one chunk, whose header names only
    `title` (no `Section:` part).
    """
    chunks: list[ChunkRecord] = []
    for breadcrumb, body in _runbook_sections(markdown):
        stripped_body = body.strip()
        if not stripped_body:
            continue

        if breadcrumb:
            header = f"[Runbook: {title} | Section: {breadcrumb}]\n\n"
        else:
            header = f"[Runbook: {title}]\n\n"
        content = header + stripped_body

        chunks.append(
            ChunkRecord(
                chunk_index=len(chunks),
                content=content,
                content_hash=_content_hash(content),
                metadata={"heading": breadcrumb},
            )
        )
    return chunks


def _find_split_point(text: str, start: int) -> int:
    """Return where to end a window starting at `start`: the end of the text if what remains
    already fits, else the last paragraph break within `[start + MIN, start + MAX]`, else the
    last sentence break in that range, else a hard cut at `start + MAX`.
    """
    if len(text) - start <= _MAX_CHUNK_CHARS:
        return len(text)

    window_start = start + _MIN_CHUNK_CHARS
    window_end = start + _MAX_CHUNK_CHARS

    paragraph_break = text.rfind(_PARAGRAPH_BREAK, window_start, window_end)
    if paragraph_break != -1:
        return paragraph_break + len(_PARAGRAPH_BREAK)

    sentence_break = text.rfind(_SENTENCE_BREAK, window_start, window_end)
    if sentence_break != -1:
        return sentence_break + len(_SENTENCE_BREAK)

    return window_end


def _split_with_overlap(text: str) -> list[str]:
    """Recursively window `text` into ~`_MIN_CHUNK_CHARS`-`_MAX_CHUNK_CHARS` pieces, each
    consecutive pair overlapping by ~`_OVERLAP_RATIO` of the earlier piece's length: the tail of
    piece N reappears verbatim at the head of piece N+1.
    """
    if len(text) <= _MAX_CHUNK_CHARS:
        return [text]

    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = _find_split_point(text, start)
        pieces.append(text[start:end])
        if end >= len(text):
            break
        overlap = int(len(pieces[-1]) * _OVERLAP_RATIO)
        next_start = end - overlap
        start = next_start if next_start > start else end
    return pieces


def chunk_incident(report: BugReportRead) -> list[ChunkRecord]:
    """Recursively split the incident's text (title, description, stack trace — the same
    concatenation `services/triage.py:_ticket_text` builds for the triage classifier) into
    overlapping chunks, each prefixed with `"[Incident {id} | source={source} | kind={kind}]"`.
    """
    text = f"{report.title}\n{report.description}"
    if report.stack_trace:
        text += f"\n{report.stack_trace}"

    header = f"[Incident {report.id} | source={report.source.value} | kind={report.kind.value}]\n\n"
    chunks: list[ChunkRecord] = []
    for piece in _split_with_overlap(text):
        content = header + piece
        chunks.append(
            ChunkRecord(
                chunk_index=len(chunks),
                content=content,
                content_hash=_content_hash(content),
                metadata={"report_id": str(report.id)},
            )
        )
    return chunks
