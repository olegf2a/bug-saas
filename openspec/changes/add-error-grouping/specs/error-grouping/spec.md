# Spec Delta

## Purpose

Defines how repeated occurrences of the same error are recognised deterministically, without AI,
so that only one representative report per error continues to expensive downstream triage.

## ADDED Requirements

### Requirement: Every report has a deterministic fingerprint
The system SHALL compute a `fingerprint` for every stored report from its `kind`, `source`, normalized
`title` and the first three frames of `stack_trace` (when present). The same input SHALL always
yield the same fingerprint. Normalization SHALL remove values that vary per event: numbers,
UUIDs, memory addresses and timestamps.

#### Scenario: Varying values do not change the fingerprint
- **WHEN** two reports differ only in a request id, a timestamp, or a numeric value in the title
- **THEN** both reports have the same fingerprint

#### Scenario: Different errors differ
- **WHEN** two reports have different error types or different top stack frames
- **THEN** their fingerprints differ

#### Scenario: Report without a stack trace
- **WHEN** a report has no `stack_trace`
- **THEN** its fingerprint is computed from `kind`, `source` and the normalized `title` only

### Requirement: First report of a group is canonical
Within a group window of 24 hours, the first report with a given fingerprint SHALL be the canonical
report of its group. Every later report with the same fingerprint inside the window SHALL be marked
as a duplicate of the canonical report. Exactly one canonical report SHALL exist per fingerprint
and window, even when reports arrive concurrently.

#### Scenario: Burst of identical errors
- **WHEN** 1,000 reports with the same fingerprint are ingested within the window
- **THEN** exactly one is canonical and 999 reference it as their duplicate

#### Scenario: Concurrent arrival
- **WHEN** two reports with the same fingerprint are processed at the same time
- **THEN** exactly one becomes canonical and the other becomes its duplicate

#### Scenario: New window starts a new group
- **GIVEN** a canonical report older than 24 hours
- **WHEN** a report with the same fingerprint arrives
- **THEN** the new report becomes the canonical report of a new group

### Requirement: Duplicates are kept but not triaged
The system SHALL retain every duplicate report and its content. Duplicates SHALL NOT proceed to
triage; only canonical reports SHALL. The number of occurrences of a group SHALL be the canonical
report plus its duplicates.

#### Scenario: Occurrence count
- **GIVEN** a canonical report with 4 duplicates
- **WHEN** the canonical report is read
- **THEN** it shows `occurrences` equal to 5

#### Scenario: Duplicate is not triaged
- **WHEN** a report is marked as a duplicate
- **THEN** no triage work is created for it

### Requirement: Grouping uses no AI
The system SHALL NOT use an LLM or any model to decide exact-duplicate grouping. Grouping SHALL be
reproducible: re-running it over the same reports SHALL give the same result.

#### Scenario: Reproducible result
- **WHEN** grouping is run twice over the same set of stored reports
- **THEN** both runs assign the same canonical report to each group
