# Spec Delta

## Purpose

Defines how the service accepts bug reports and alerts from monitoring and ticketing systems:
the request contract, validation limits, idempotency and what is stored before the caller gets a
response.

## ADDED Requirements

### Requirement: Ingest endpoint accepts a bug report
The system SHALL expose `POST /bug-reports` accepting a JSON `BugReport` with these fields:
`kind` (`bug` or `alert`), `source` (one of `sentry`, `jira`, `manual`), `title`, `description`,
`occurred_at` (timestamp with timezone), and the optional `severity`, `stack_trace` and `external_id`.
The server SHALL generate the report `id` (UUID); clients MUST NOT supply it.

#### Scenario: Valid report is accepted
- **WHEN** a client posts a valid report that was not seen before
- **THEN** the system responds `202` with the new `id` and `status` `queued`

#### Scenario: Client-supplied id is rejected
- **WHEN** a client posts a body containing an `id` field
- **THEN** the system responds `422`

### Requirement: Report is durable before the response
The system SHALL store the report durably before answering `202`. A `202` response SHALL NOT be sent
for a report that is not yet stored.

#### Scenario: Stored before response
- **WHEN** the system answers `202` for a report
- **THEN** reading that `id` returns the report even if the service restarts immediately afterwards

### Requirement: Input limits are enforced by rejection
The system SHALL reject, with `422`, any report where `title` is empty or longer than 200
characters, `description` is longer than 20,000 characters, `stack_trace` is longer than 50,000
characters, or `source` is not in the allowed set. The system SHALL reject, with `413`, any request
body larger than 256 KB. The system SHALL NOT truncate or silently alter oversized fields.

#### Scenario: Oversized title rejected
- **WHEN** a client posts a report with a 201-character title
- **THEN** the system responds `422` and stores nothing

#### Scenario: Oversized body rejected
- **WHEN** a client posts a body larger than 256 KB
- **THEN** the system responds `413` and stores nothing

#### Scenario: Unknown source rejected
- **WHEN** a client posts `source` set to a value outside the allowed set
- **THEN** the system responds `422`

### Requirement: External id has a bounded length
When `external_id` is present, the system SHALL reject it with `422` if it is empty or longer than 255 characters. An empty `external_id` SHALL NOT be treated as a deduplication key.

#### Scenario: Empty external id rejected
- **WHEN** a client posts `external_id` set to an empty string
- **THEN** the system responds `422` and stores nothing

#### Scenario: Oversized external id rejected
- **WHEN** a client posts an `external_id` of 256 characters
- **THEN** the system responds `422` and stores nothing

#### Scenario: Longest allowed external id accepted
- **WHEN** a client posts an `external_id` of exactly 255 characters
- **THEN** the system accepts the report

### Requirement: Ingest is idempotent per external id
The system SHALL treat `(source, external_id)` as unique. When a report arrives with an existing
`(source, external_id)`, the system SHALL create nothing and SHALL respond `200` with the existing
report `id`. A report without `external_id` SHALL NOT be deduplicated by this rule.

#### Scenario: Repeated delivery of the same ticket
- **GIVEN** a stored report with `source=jira` and `external_id=BUG-7`
- **WHEN** a client posts another report with `source=jira` and `external_id=BUG-7`
- **THEN** the system responds `200` with the original `id` and no new report exists

#### Scenario: Same external id from a different source
- **GIVEN** a stored report with `source=jira` and `external_id=BUG-7`
- **WHEN** a client posts `source=sentry` and `external_id=BUG-7`
- **THEN** the system creates a new report and responds `202`

#### Scenario: No external id
- **WHEN** a client posts two otherwise identical reports without `external_id`
- **THEN** both are stored as separate reports

### Requirement: Storage failure is reported, not hidden
The system SHALL respond `503` when it cannot store a report. It SHALL NOT answer `202` for a
report that was not stored.

#### Scenario: Database unavailable
- **WHEN** the system database is unreachable during a POST
- **THEN** the system responds `503` and the caller may retry

### Requirement: Queue failure does not lose a stored report
If a report is stored but cannot be queued for processing, the system SHALL still answer `202` and
keep the report in `queued` status so that it is picked up later (see `report-processing`).

#### Scenario: Queue unavailable at ingest
- **GIVEN** the report is stored but the queue is unreachable
- **WHEN** the POST completes
- **THEN** the system responds `202` and the report remains `queued`

### Requirement: Ingest does no slow or AI work
The ingest request SHALL NOT call an LLM or any external service other than its own storage and
queue. The system SHALL NOT log raw report content (`title`, `description`, `stack_trace`) and
SHALL NOT send report content to an LLM in this change.

#### Scenario: No content in logs
- **WHEN** a report is ingested
- **THEN** application logs contain the report `id` and metadata but none of its text fields
