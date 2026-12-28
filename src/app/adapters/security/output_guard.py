"""Output guard: scans a model's final-answer text for leaked secrets/PII and for a
leaked system prompt before it is returned to the caller -- `openspec/changes/
production-guardrails/tasks.md` task 5.3, the `llm-guardrails` spec's "The final answer
is scanned for leaked system prompt or secrets" requirement.

Mirrors `redaction.py`/`injection_guard.py`'s shape (a pure function, no class, no
settings dependency inside the module itself -- the caller supplies
`min_leak_chars`), for the same reason: this is a small, self-contained primitive
`guardrailed.py` (task 5.3's own wiring step) consumes on the return path, not a thing
that needs its own settings-reading.

This is the outbound-return-path mirror of task 5.1's before-LLM-call redaction: the
same `redact()` utility from `redaction.py` is reused here, unchanged, just applied to
what a model *returns* instead of what is about to be *sent*. Secrets/PII are always
surgically redacted via `redact()`'s existing placeholder substitution -- the rest of
the text is untouched, exactly like the inbound case.

A detected system-prompt leak is handled differently, and deliberately NOT surgically
redacted the way a secret is: the entire returned text is replaced with one fixed, safe
placeholder, because (1) partial redaction at an arbitrary position inside free text
risks producing mangled, confusing output -- a system prompt excerpt rarely sits at a
clean token/sentence boundary the way an email address or API key does, so cutting it
out in place is far more likely to leave a broken sentence than a readable one; and (2)
a system-prompt leak is a stronger signal than an incidental PII value -- it means the
model's own guardrail-relevant instructions are being exposed, which deserves a harder,
unambiguous response rather than an attempt to patch the text and hope the result still
reads sensibly.

`system_prompt=None` means this port has no fixed, adapter-built system prompt known to
the caller (see `guardrailed.py`'s module docstring for exactly which ports realistically
ever pass a real one) -- the leak check is then simply skipped; redaction still always
runs regardless of `system_prompt`.
"""

from __future__ import annotations

from app.adapters.security.redaction import redact

# Characters: the fixed-size sliding window slid across `system_prompt` while checking
# for a leak. See `_contains_system_prompt_leak`'s own docstring for why a window this
# size, rather than a full longest-common-substring comparison, is the right tool here.
_MIN_LEAK_WINDOW = 40

# Replaces the ENTIRE returned text -- never a surgical substitution -- when a
# system-prompt leak is detected (see module docstring). Comfortably within every
# output field's own Pydantic `max_length` (all >= 280: `TriageResult.summary`/
# `.reasoning`, `GroundedAnswer.answer`, `AgentStep.final_answer` (unbounded),
# `JudgeVerdict.reasoning`).
_LEAK_PLACEHOLDER = "[response withheld: potential system-prompt leak detected]"


def _contains_system_prompt_leak(
    output_text: str, system_prompt: str | None, min_leak_chars: int
) -> bool:
    """True if `output_text` contains ANY `min_leak_chars`-character contiguous,
    case-insensitive slice of `system_prompt`, verbatim.

    This is a sliding-window substring check -- generate every `min_leak_chars`-length
    window of `system_prompt` and test membership in `output_text` with the `in`
    operator -- not a full longest-common-substring DP table. A real LCS algorithm would
    be overkill for strings this short (a system prompt is at most a few hundred
    characters; outputs are at most a couple thousand), and this sliding-window approach
    is simpler to read, audit, and test: there is no dynamic-programming table to reason
    about, just "does this exact window of characters show up anywhere in the output."

    `min_leak_chars` is the configured threshold for what counts as "substantial" -- not
    necessarily the whole prompt, but a long enough contiguous excerpt that it can't be
    coincidence (an ordinary word or short phrase repeating by chance is far more likely
    than a 40+ character run matching verbatim).

    Returns `False` immediately if `system_prompt` is `None` or shorter than
    `min_leak_chars` -- there is nothing meaningful to slide a window across.
    """
    if system_prompt is None or len(system_prompt) < min_leak_chars:
        return False
    haystack = output_text.lower()
    normalized_prompt = system_prompt.lower()
    for start in range(len(normalized_prompt) - min_leak_chars + 1):
        window = normalized_prompt[start : start + min_leak_chars]
        if window in haystack:
            return True
    return False


def guard_output(text: str, system_prompt: str | None, min_leak_chars: int) -> str:
    """Scan a model's final-answer `text` before it reaches the caller.

    Secrets/PII are scrubbed first by reusing `redact()` from `redaction.py` -- the same
    utility used outbound in task 5.1, now applied on the return path -- surgically
    substituting each match's placeholder while leaving the rest of the text untouched.

    The redacted text is then checked for a substantial verbatim excerpt of
    `system_prompt` (see `_contains_system_prompt_leak`). If one is found, the entire
    result is replaced with a fixed, safe placeholder (see module docstring for why this
    is wholesale rather than surgical). Otherwise the redacted text is returned as-is.

    `system_prompt=None` skips the leak check entirely; redaction still always runs.
    """
    redacted = redact(text)
    if _contains_system_prompt_leak(redacted, system_prompt, min_leak_chars):
        return _LEAK_PLACEHOLDER
    return redacted
