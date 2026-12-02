# Spec Delta

## Purpose

Defines how clients read back a stored bug report and see where it is in processing, including
grouping information.

## ADDED Requirements

### Requirement: Read a report by id
The system SHALL expose `GET /bug-reports/{id}` returning the stored report: all ingest fields,
`id`, `status`, `fingerprint`, `created_at`, `duplicate_of` (null for a canonical report), and, for a
canonical report, `occurrences`. The `id` SHALL be a UUID.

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
A report SHALL be readable by `GET /bug-reports/{id}` as soon as its POST returned `202` or `200`,
with no waiting period and no `404` while it is still being processed.

#### Scenario: Read right after POST
- **WHEN** a client reads a report immediately after its POST returned `202`
- **THEN** the system responds `200` with `status` `queued`

### Requirement: Status reflects processing state
The report `status` SHALL be one of `queued`, `processed` or `failed`. A report that failed
processing SHALL expose an `error_code` and SHALL NOT expose report content or internal error text
in it.

#### Scenario: Failed report
- **GIVEN** a report whose processing exhausted its retries
- **WHEN** a client reads it
- **THEN** `status` is `failed` and `error_code` is set

#### Scenario: Processed report
- **GIVEN** a report that finished processing
- **WHEN** a client reads it
- **THEN** `status` is `processed` and `error_code` is null

### Requirement: Retrieval does not change data
`GET /bug-reports/{id}` SHALL be read-only and SHALL NOT trigger processing.

#### Scenario: Repeated reads
- **WHEN** a client reads the same report several times
- **THEN** the report and its status are unchanged by the reads
