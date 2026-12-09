## ADDED Requirements

### Requirement: Text fields reject NUL characters
The system SHALL reject, with `422`, a report in which `title`, `description`, `severity`,
`stack_trace` or `external_id` contains a NUL character (U+0000). The system SHALL NOT strip the
character, and SHALL NOT answer `500` for such input. A rejected report SHALL NOT be stored.

#### Scenario: NUL in title
- **WHEN** a client posts a report whose `title` contains a NUL character
- **THEN** the system responds `422` and stores nothing

#### Scenario: NUL in an optional field
- **WHEN** a client posts a report whose `stack_trace` contains a NUL character
- **THEN** the system responds `422` and stores nothing

#### Scenario: Validation error does not echo input
- **WHEN** the system rejects a report for a NUL character
- **THEN** the `422` body does not contain the submitted text
