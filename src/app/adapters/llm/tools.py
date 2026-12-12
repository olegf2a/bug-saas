"""Shared tool mechanics for LLM adapters: argument schemas and a single dispatcher.

`ToolDispatcher.invoke` is the one place that validates tool-call arguments, calls the
underlying port, and formats/truncates results. Both the Anthropic and Ollama adapters (and
any test fake standing in for them) call the same `invoke`, so the allowlist, argument
validation, and truncation behavior is defined once rather than duplicated per provider.
"""

from pydantic import BaseModel, Field, ValidationError

from app.models.bug_report import BugReportRead, Source
from app.ports import RecentReportsPort

MAX_TOOL_RESULT_CHARS = 2000


class LookupRecentReportsArgs(BaseModel):
    source: Source
    limit: int = Field(ge=1, le=10, default=5)


class GetSourceOwnerArgs(BaseModel):
    source: Source


def _format_reports(reports: list[BugReportRead]) -> str:
    if not reports:
        return "no recent reports found"
    return "\n".join(f"{r.id} [{r.status.value}] {r.title}" for r in reports)


def _truncate(text: str) -> str:
    return text[:MAX_TOOL_RESULT_CHARS]


class ToolDispatcher:
    """Validates and dispatches the two allowlisted LLM tool calls.

    Unknown tool names and invalid arguments are reported back as plain error strings
    (never raised) so a driving adapter loop can feed them back to the model. A
    `StorageUnavailable` raised by the underlying `RecentReportsPort` is a real storage
    failure, not a tool-usage mistake, and propagates unchanged.
    """

    def __init__(
        self, recent_reports: RecentReportsPort, owners: dict[Source, str]
    ) -> None:
        self._recent_reports = recent_reports
        self._owners = owners

    def invoke(self, name: str, raw_args: dict[str, object]) -> str:
        if name == "lookup_recent_reports":
            return self._lookup_recent_reports(raw_args)
        if name == "get_source_owner":
            return self._get_source_owner(raw_args)
        return f"error: unknown tool '{name}'"

    def _lookup_recent_reports(self, raw_args: dict[str, object]) -> str:
        try:
            args = LookupRecentReportsArgs.model_validate(raw_args)
        except ValidationError as exc:
            return f"error: invalid arguments: {exc}"
        reports = self._recent_reports.list_recent(args.source, args.limit)
        return _truncate(_format_reports(reports))

    def _get_source_owner(self, raw_args: dict[str, object]) -> str:
        try:
            args = GetSourceOwnerArgs.model_validate(raw_args)
        except ValidationError as exc:
            return f"error: invalid arguments: {exc}"
        return _truncate(self._owners[args.source])
