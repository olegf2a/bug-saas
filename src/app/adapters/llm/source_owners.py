"""Static, hardcoded source-to-owner mapping.

This is a simplification standing in for a real service-ownership model (e.g. a
service catalog, an on-call directory, or a per-team routing table) that does not exist
anywhere in this system. There is no mechanism here to keep this mapping in sync with who
actually owns a source in reality; it exists only so the `get_source_owner` tool has
something plausible to return.
"""

from app.models.bug_report import Source

SOURCE_OWNERS: dict[Source, str] = {
    Source.SENTRY: "platform-reliability@example.com",
    Source.JIRA: "support-triage@example.com",
    Source.MANUAL: "on-call@example.com",
}
