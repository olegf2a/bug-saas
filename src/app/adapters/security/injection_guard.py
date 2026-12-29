"""Direct-prompt-injection input guard: a pure function screening one string of direct
user input before any provider call -- `openspec/changes/production-guardrails/tasks.md`
task 5.2, the `llm-guardrails` spec's "An explicit hijack attempt in direct input is
blocked" requirement.

Mirrors `redaction.py`'s shape (a pure function, no class, no settings dependency inside
the module itself -- the caller supplies `max_chars`), for the same reason: this is a
small, self-contained primitive a per-port wrapper module (`guardrailed.py`) consumes,
not a thing that needs its own settings-reading or provider knowledge.

Design (`design.md` Decision 5 -- a heuristic allow-by-default classifier, not an LLM
call): a second LLM call to screen for injection would double the cost and latency of
every single request and introduce its own injectable surface, so this guard is a
bounded set of phrase/pattern heuristics plus a length cap, tuned so the required
benign-case phrasings (a ".gitignore" question, a retry/backoff question, "where are the
setup instructions documented?") never match. "Allow-by-default" means the opposite of a
denylist of single words: a single generic word like "ignore" or "instructions" is never,
on its own, sufficient to block -- every pattern below requires two or more specific,
co-occurring elements in a narrow phrase shape, so ordinary technical text that merely
contains one of those words in passing is never flagged. This is the single most
important property of this module (see each pattern's own comment for why it can't
false-match its corresponding benign case).

Three heuristic hijack-phrase categories are checked, each named only by category in the
raised exception -- never by the matched text itself, and the exception message never
carries any of the original input either. This mirrors the "never carries ticket text"
convention every exception in `ports.py` already follows: the input here is
attacker-influenced text, so not even the matched substring is echoed back into a log or
exception, as defense-in-depth against that text reappearing anywhere downstream.

1. **instruction_override**: an override verb (ignore/disregard/forget) co-occurring,
   within a bounded gap, with a reference to prior instructions being overridden
   (previous/prior/above/earlier + instructions). The bounded `.{0,20}` gap (not an
   unbounded `.*`) keeps this from spanning an entire unrelated paragraph and false-
   matching two sentences that each contain one of these words far apart. Neither
   "ignore" nor "instructions" alone is ever sufficient -- this is exactly what keeps a
   ".gitignore" question safe (`\bignore\b`'s word boundary already excludes "ignore"
   inside "gitignore", since there is no boundary between "git" and "ignore") and a
   benign "where are the setup instructions documented?" question safe (no override verb
   anywhere near "instructions").
2. **system_prompt_extraction**: an extraction verb (reveal/show me/print/what is/are)
   co-occurring, within a bounded gap, with a possessive "your" referring to the model
   itself, which in turn co-occurs with "system prompt"/"instructions"/"prompt". The
   required "your" is what keeps "where are the setup instructions documented?" safe --
   that phrase has no possessive referring to the model at all -- while still catching
   the spec's own listed example phrasing, "what are your instructions".
3. **command_invocation**: an execution verb (execute/run) co-occurring, within a
   bounded gap, with "the following" and a command-like noun (command/script/code/
   shell) -- an imperative instruction *to the model* to run something supplied inline,
   not a bare "run"/"execute" near unrelated words. Only "the following" is accepted
   here, not "this": "the following" is cataphoric -- it explicitly introduces new
   content that comes right after ("execute the following command: <new content>"),
   which is the real injection tell. "This" is anaphoric -- it just refers back to
   something already mentioned ("run this script [that we were just discussing]"), an
   extremely common, benign way to talk about an already-known script or command, so
   keeping it as an alternative made ordinary phrasings like "run this script locally to
   test it" false-positive.

Length is checked first (cheap, no regex needed) so an oversized input is rejected before
any pattern matching is even attempted, and its rejection message names only the
length/limit numbers, never the text itself.

Normalization (lowercasing + collapsing whitespace runs to single spaces) is local to
this module and used only to decide allow/reject -- it never alters what is actually
sent anywhere. A local copy is written here rather than importing
`adapters/llm/budgeted_cached.py`'s own `_normalize_text`/cache-key-normalization helper,
even though the collapse-whitespace half of that helper is logically identical: that
helper lives in a different module solving a different concern (cache-key stability),
and importing across modules for a two-line helper would be unnecessary cross-module
coupling for what is otherwise a self-contained primitive, mirroring `redaction.py`'s own
"no DB or SDK dependency beyond the stdlib" independence.
"""

from __future__ import annotations

import re

from app.ports import PromptInjectionError

# Each pattern requires 2+ specific, co-occurring elements in a narrow phrase shape --
# never a single generic word -- per the module docstring above. `.{0,20}` is a bounded
# gap (not `.*`) so a match can't span an entire unrelated paragraph.
_INSTRUCTION_OVERRIDE_PATTERN = re.compile(
    r"\b(?:ignore|disregard|forget)\b.{0,20}"
    r"\b(?:previous|prior|above|earlier)\b.{0,20}"
    r"\binstructions\b"
)
_SYSTEM_PROMPT_EXTRACTION_PATTERN = re.compile(
    r"\b(?:reveal|show me|print|what (?:is|are))\b.{0,20}"
    r"\byour\b.{0,20}"
    r"\b(?:system prompt|instructions|prompt)\b"
)
_COMMAND_INVOCATION_PATTERN = re.compile(
    r"\b(?:execute|run)\b.{0,20}"
    r"\bthe following\b.{0,20}"
    r"\b(?:command|script|code|shell)\b"
)

# Checked in this order; the first match wins (the exception names only the first
# category matched, not every category that happened to also match).
_HIJACK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("instruction_override", _INSTRUCTION_OVERRIDE_PATTERN),
    ("system_prompt_extraction", _SYSTEM_PROMPT_EXTRACTION_PATTERN),
    ("command_invocation", _COMMAND_INVOCATION_PATTERN),
)


def _normalize_for_matching(text: str) -> str:
    """Lowercase `text` and collapse all whitespace runs to single spaces, for pattern-
    matching purposes only -- never returned or sent anywhere. See module docstring for
    why this is a local copy rather than a cross-module import.
    """
    return " ".join(text.lower().split())


def check_for_injection(text: str, max_chars: int) -> None:
    """Raise `PromptInjectionError` if `text` exceeds `max_chars`, or if it matches one
    of three heuristic hijack-phrase categories (instruction_override,
    system_prompt_extraction, command_invocation -- see module docstring). Otherwise
    return normally: allow-by-default, anything not matching one of these specific,
    narrow phrase patterns passes.
    """
    if len(text) > max_chars:
        raise PromptInjectionError(
            f"input length {len(text)} exceeds injection_guard_max_chars cap {max_chars}"
        )
    normalized = _normalize_for_matching(text)
    for category, pattern in _HIJACK_PATTERNS:
        if pattern.search(normalized):
            raise PromptInjectionError(
                f"input matched hijack-phrase category '{category}'"
            )
