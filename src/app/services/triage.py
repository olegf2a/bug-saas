from collections.abc import Iterator
from uuid import UUID

from app.models.bug_report import BugReportRead
from app.models.triage import TicketMetadata, TriageEvent, TriageResult
from app.ports import ReportRepository, TriageClassifierPort


def _ticket_text(report: BugReportRead) -> str:
    text = f"{report.title}\n{report.description}"
    if report.stack_trace:
        text += f"\n{report.stack_trace}"
    return text


def _ticket_metadata(report: BugReportRead) -> TicketMetadata:
    return TicketMetadata(
        source=report.source, kind=report.kind, occurred_at=report.occurred_at
    )


def run_triage(
    repo: ReportRepository, classifier: TriageClassifierPort, report_id: UUID
) -> TriageResult | None:
    """Classify the stored report, or return None if it does not exist.

    404-as-`None` pattern, mirroring `retrieval.py`'s `get_report`. Does not
    catch `LLMContractError`/`LLMTransportError`: they propagate to the caller
    (a later task's API layer maps them to 502).
    """
    report = repo.get(report_id)
    if report is None:
        return None
    return classifier.classify(_ticket_text(report), _ticket_metadata(report))


def run_triage_stream(
    repo: ReportRepository, classifier: TriageClassifierPort, report_id: UUID
) -> Iterator[TriageEvent] | None:
    """Return a stream of `TriageEvent`s for the report, or None if it does not exist.

    This function is deliberately NOT a generator itself. If it were (i.e. if its
    body used `yield`), calling it would always return a generator object, even for
    a missing report: a generator function's body doesn't run at all until the
    caller starts iterating it (first `next()`), so an `if run_triage_stream(...) is
    None` check at the call site would never see `None` — the 404 would only
    surface as an exception/empty iteration once consumption started, which is the
    wrong shape for "404 vs stream of events".

    Instead, the `repo.get`/404 check runs eagerly, right here, the moment this
    function is called — same timing as `run_triage`. Once the report is confirmed
    to exist, the actual streaming work is delegated to `_stream_events`, an inner
    generator function; its body only starts running once the caller iterates the
    returned object, which is fine because by then existence is already settled.
    """
    report = repo.get(report_id)
    if report is None:
        return None
    return _stream_events(classifier, _ticket_text(report), _ticket_metadata(report))


def _stream_events(
    classifier: TriageClassifierPort, ticket_text: str, metadata: TicketMetadata
) -> Iterator[TriageEvent]:
    yield from classifier.classify_stream(ticket_text, metadata)
