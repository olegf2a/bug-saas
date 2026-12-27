"""Secret/PII redaction: a pure function scrubbing one string at a time.

No DB or SDK dependency beyond the stdlib (`re`), so `tests/test_redaction.py` exercises it
directly, matching `adapters/retrieval/rrf.py`'s shape — see
`openspec/changes/production-guardrails/design.md`, Decision 4: redaction runs on *structured
fields independently*, not one flattened payload string, so a match in one field can never
consume part of a neighboring field. This module therefore only redacts a single string; a later
task's `GuardrailedAdapter` calls `redact()` once per field it has access to (ticket_text,
`AgentMessage` content, a retrieved chunk's content, a log line, a trace span's content, ...)
rather than this module owning any notion of "the whole request".

Secrets (API keys/tokens, `Bearer ...` auth headers, PEM private-key blocks) are matched by a
single combined pattern so a token that happens to also look like another secret format is
redacted exactly once. Card numbers use a Luhn checksum as a confidence filter (Decision 4's
sibling risk note in `design.md`): a bare 13-19 digit run is only redacted if it also passes
Luhn, which keeps an ordinary long numeric id (e.g. a database primary key, a stack-trace
address) from being over-redacted just because it happens to be the right length.
"""

from __future__ import annotations

import re

# API keys/tokens, Bearer auth headers, and PEM private-key blocks: matched in one alternation
# so an overlapping candidate (e.g. a Bearer token that is itself an `sk-...` key) is redacted
# exactly once rather than being matched twice by separate patterns.
_SECRET_PATTERN = re.compile(
    r"sk-[A-Za-z0-9_-]{20,}"  # OpenAI-style API key
    r"|gh[pousr]_[A-Za-z0-9]{20,}"  # GitHub-style token (ghp_/gho_/ghu_/ghs_/ghr_)
    r"|[Bb]earer\s+[A-Za-z0-9\-._~+/]+=*"  # HTTP "Bearer <token>" auth header
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",  # PEM key block
    re.DOTALL,
)

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

# US-shaped phone number: optional "+1"/"1" country code, optional parens around the area code,
# then 3-3-4 digit groups separated by space/dot/dash. Deliberately narrower than the card
# pattern below (10-11 total digits vs. 13-19) so the two never contend for the same digits.
_PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)"
)

# Card-number candidate: 13-19 digits total, optionally grouped with single spaces or dashes
# between digits (so "4111 1111 1111 1111" and "4111-1111-1111-1111" both match, but a longer
# or shorter digit run never does, since the surrounding lookaround requires the run to start
# and end exactly at this digit count).
_CARD_CANDIDATE_PATTERN = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")


def _luhn_valid(digits: str) -> bool:
    """True if `digits` (a string of decimal digits, no separators) passes the Luhn checksum
    used by every major card network, used here only as a false-positive filter, not as proof
    a number is a real, issued card.
    """
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def _redact_card_candidate(match: re.Match[str]) -> str:
    candidate = match.group(0)
    digits = candidate.replace(" ", "").replace("-", "")
    if _luhn_valid(digits):
        return "[REDACTED_CARD]"
    return candidate


def redact(text: str) -> str:
    """Scrub secrets and PII out of `text`, replacing each match with its own placeholder:
    `[REDACTED_SECRET]` for API keys/tokens/Bearer headers/PEM private-key blocks,
    `[REDACTED_EMAIL]` for email addresses, `[REDACTED_CARD]` for a Luhn-valid 13-19 digit card
    number, `[REDACTED_PHONE]` for a phone number. Text with no match is returned unchanged.
    Independent matches are each redacted on their own; this function has no notion of record
    structure, so callers with multiple fields call it once per field (see module docstring).
    """
    text = _SECRET_PATTERN.sub("[REDACTED_SECRET]", text)
    text = _EMAIL_PATTERN.sub("[REDACTED_EMAIL]", text)
    text = _CARD_CANDIDATE_PATTERN.sub(_redact_card_candidate, text)
    text = _PHONE_PATTERN.sub("[REDACTED_PHONE]", text)
    return text
