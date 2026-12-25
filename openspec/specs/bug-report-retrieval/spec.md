# bug-report-retrieval Specification

## Purpose

Defines how clients read back a stored bug report and see its status.

## Requirements

### Requirement: Read a report by id
The system SHALL expose `GET /bug-reports/{id}` returning the stored report: all ingest fields plus `id` (UUID), `status` and `created_at`.

#### Scenario: Existing report
- **WHEN** a client requests the `id` returned by a successful POST
- **THEN** the system responds `200` with the report

#### Scenario: Unknown id
- **WHEN** a client requests an `id` that does not exist
- **THEN** the system responds `404`

#### Scenario: Malformed id
- **WHEN** a client requests an `id` that is not a UUID
- **THEN** the system responds `422`

### Requirement: Report is readable immediately after ingest
A report SHALL be readable by `GET /bug-reports/{id}` as soon as its POST returned `202` or `200`, with no waiting period and no `404` for a stored report.

#### Scenario: Read right after POST
- **WHEN** a client reads a report immediately after its POST returned `202`
- **THEN** the system responds `200` with `status` `queued`

### Requirement: Stored reports have the queued status
The report `status` SHALL be `queued` for a newly stored report, and SHALL remain `queued` until
an approved agent-triage proposal changes it to `triaged`. The system SHALL NOT set `status` to any
value outside `{queued, triaged}`, and SHALL NOT change it through any path other than that
approved proposal.

#### Scenario: Newly stored report
- **WHEN** a client reads a report that was just ingested
- **THEN** `status` is `queued`

#### Scenario: Status reflects an approved triage proposal
- **GIVEN** a stored report whose agent-triage proposal to change its status was approved
- **WHEN** a client reads that report
- **THEN** `status` is `triaged`

#### Scenario: Status is always one of the two known values
- **WHEN** a client reads any stored report, at any point in its lifecycle
- **THEN** its `status` is either `queued` or `triaged`, never any other value

### Requirement: Retrieval does not change data
`GET /bug-reports/{id}` SHALL be read-only and SHALL NOT trigger processing.

#### Scenario: Repeated reads
- **WHEN** a client reads the same report several times
- **THEN** the report and its status are unchanged by the reads
