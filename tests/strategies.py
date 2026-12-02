"""Hypothesis strategies for bug reports."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from hypothesis import strategies as st

from app.models.bug_report import BugReportCreate, Kind, Source

# Awkward text that real reports contain: quotes, markup, emoji, combining marks, newlines,
# unusual spaces and separators.
SPECIAL_TEXT = [
    "'single' \"double\" `back`",
    "<script>alert(1)</script>",
    "'; DROP TABLE bug_reports; --",
    "emoji \U0001f600\U0001f525 \U0001f468‍\U0001f469‍\U0001f467",
    "é ä ç combining",
    "line1\nline2\r\nline3\ttab",
    "nbsp zero\u200bwidth ls ps　ideographic",
    "\u202eRTL override\u202c",
    "\ufeffBOM",
    "\\ backslash \\u0000 not a NUL",
    "   ",
    "\x7f\x1f\x01 controls",
]

_MAX_TITLE = 200
_MAX_DESCRIPTION = 20000
_MAX_SEVERITY = 50
_MAX_STACK = 50000
_MAX_EXTERNAL_ID = 255
# Sizes are kept far below the model limits so the properties stay fast; the limits
# themselves are covered by the bounds properties.
_SOFT_DESCRIPTION = 1000
_SOFT_STACK = 2000


def text(
    *, min_size: int = 0, max_size: int = 50, allow_nul: bool = False
) -> st.SearchStrategy[str]:
    """Arbitrary Unicode text (no lone surrogates: they cannot be encoded as UTF-8).

    NUL (U+0000) is excluded unless `allow_nul` is set.
    """
    exclude = () if allow_nul else ("\x00",)
    chars = st.characters(exclude_categories=["Cs"], exclude_characters=exclude)
    free = st.text(chars, min_size=min_size, max_size=max_size)
    # free text glued to special snippets, cut to max_size
    mixed = st.builds(
        lambda parts: "".join(parts)[:max_size],
        st.lists(st.one_of(free, st.sampled_from(SPECIAL_TEXT)), max_size=4),
    ).filter(lambda s: len(s) >= min_size)
    if allow_nul:
        # make sure NUL shows up often enough to be found within 200 examples
        nul = st.builds(
            lambda a, b: f"{a}\x00{b}",
            st.text(chars, max_size=5),
            st.text(chars, max_size=5),
        ).filter(lambda s: min_size <= len(s) <= max_size)
        return st.one_of(free, mixed, nul)
    return st.one_of(free, mixed)


def aware_datetimes() -> st.SearchStrategy[datetime]:
    """Any aware datetime, including odd UTC offsets (e.g. +05:45, -12:34, +23:59)."""
    offsets = st.integers(min_value=-23 * 60 - 59, max_value=23 * 60 + 59).map(
        lambda minutes: timezone(timedelta(minutes=minutes))
    )
    return st.datetimes(
        min_value=datetime(1, 1, 3),
        max_value=datetime(9999, 12, 29),
        timezones=st.one_of(st.just(UTC), offsets),
    )


def report_payload(*, allow_nul: bool = False) -> st.SearchStrategy[dict[str, Any]]:
    """A raw JSON request body (not validated: with `allow_nul` it may be invalid).

    `external_id`, `severity` and `stack_trace` are optional; NUL (U+0000) can appear in
    any of the five text fields when `allow_nul` is set.
    """
    return st.fixed_dictionaries(
        {
            "kind": st.sampled_from(Kind).map(lambda k: k.value),
            "source": st.sampled_from(Source).map(lambda s: s.value),
            "title": text(min_size=1, max_size=60, allow_nul=allow_nul),
            "description": text(max_size=_SOFT_DESCRIPTION, allow_nul=allow_nul),
            "occurred_at": aware_datetimes().map(lambda d: d.isoformat()),
            "severity": st.none() | text(max_size=_MAX_SEVERITY, allow_nul=allow_nul),
            "stack_trace": st.none() | text(max_size=_SOFT_STACK, allow_nul=allow_nul),
            "external_id": st.none()
            | text(min_size=1, max_size=40, allow_nul=allow_nul),
        }
    )


def has_nul(payload: dict[str, Any]) -> bool:
    """True when any text field of the payload contains NUL."""
    return any(isinstance(v, str) and "\x00" in v for v in payload.values())


def bug_report_create(
    *, external_id: bool | None = None
) -> st.SearchStrategy[BugReportCreate]:
    """Valid `BugReportCreate` (never contains NUL: the model rejects it).

    `external_id`: True forces one, False forces None, None leaves it optional.
    """
    ext: st.SearchStrategy[str | None]
    ext_text = text(min_size=1, max_size=40)
    if external_id is True:
        ext = ext_text
    elif external_id is False:
        ext = st.none()
    else:
        ext = st.none() | ext_text
    return st.builds(
        BugReportCreate,
        kind=st.sampled_from(Kind),
        source=st.sampled_from(Source),
        title=text(min_size=1, max_size=60),
        description=text(max_size=_SOFT_DESCRIPTION),
        occurred_at=aware_datetimes(),
        severity=st.none() | text(max_size=_MAX_SEVERITY),
        stack_trace=st.none() | text(max_size=_SOFT_STACK),
        external_id=ext,
    )


def input_fields(report: BugReportCreate) -> dict[str, Any]:
    """The fields a client sends (what a read-back must reproduce)."""
    return report.model_dump()
