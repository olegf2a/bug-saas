# Spec Delta

## MODIFIED Requirements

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
