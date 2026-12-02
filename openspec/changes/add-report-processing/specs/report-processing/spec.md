# Spec Delta

## Purpose

Defines the asynchronous pipeline that processes stored reports after ingest: grouping, a
placeholder triage step, safe retries, the failure state and recovery of reports that were never queued.

## ADDED Requirements

### Requirement: Stored reports are processed asynchronously
After ingest, each report SHALL be processed outside the request that created it. Processing SHALL
first assign the report's group (see `error-grouping`), then move a canonical report to `processed`.
A duplicate report SHALL be marked `processed` without further work.

#### Scenario: Canonical report processed
- **GIVEN** a queued canonical report
- **WHEN** processing completes
- **THEN** its `status` is `processed`

#### Scenario: Duplicate report processed
- **GIVEN** a queued report that is a duplicate of an existing canonical report
- **WHEN** processing completes
- **THEN** its `status` is `processed` and `duplicate_of` references the canonical report

### Requirement: Processing is idempotent
Processing a report more than once SHALL give the same result as processing it once. A repeated or
retried run SHALL NOT create duplicate rows, change a canonical assignment, or change the status of a
report already `processed`.

#### Scenario: Message delivered twice
- **WHEN** the same report is processed twice
- **THEN** the report has one stored row, one group assignment and `status` `processed`

#### Scenario: Retry after a crash
- **GIVEN** processing failed after part of its work was saved
- **WHEN** the work is retried
- **THEN** the report ends in the same state as an uninterrupted run

### Requirement: Failures are retried, then recorded
When processing fails, the system SHALL retry it a bounded number of times. When retries are
exhausted, the system SHALL set the report `status` to `failed` with an `error_code` and SHALL keep
the stored report.

#### Scenario: Transient failure
- **WHEN** processing fails once and succeeds on retry
- **THEN** the report ends as `processed`

#### Scenario: Retries exhausted
- **WHEN** processing keeps failing until retries are exhausted
- **THEN** the report is `failed` with an `error_code` and is not deleted

### Requirement: Unqueued reports are recovered
The system SHALL periodically find reports that remain `queued` longer than a configured age and
queue them again. Recovery SHALL be safe to run repeatedly and concurrently with normal processing.

#### Scenario: Report stored but never queued
- **GIVEN** a report left `queued` because the queue was unavailable at ingest
- **WHEN** the recovery run executes after the configured age
- **THEN** the report is queued and then processed

#### Scenario: Recovery of an already processed report
- **WHEN** recovery runs for a report that has since become `processed`
- **THEN** it does nothing to that report

### Requirement: Processing carries no report content in its messages
Messages that start processing SHALL identify a report by `id` only. The system SHALL NOT place
report text in queue messages or in logs, and SHALL NOT send report content to an LLM in this change.

#### Scenario: Message content
- **WHEN** a report is queued
- **THEN** the message contains the report `id` and no text fields

### Requirement: Queue failure does not lose a stored report
If a report is stored but cannot be queued for processing, the system SHALL still answer `202` and
keep the report in `queued` status so that it is picked up later.

#### Scenario: Queue unavailable at ingest
- **GIVEN** the report is stored but the queue is unreachable
- **WHEN** the POST completes
- **THEN** the system responds `202` and the report remains `queued`
