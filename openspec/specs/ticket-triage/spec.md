# ticket-triage Specification

## Purpose

Defines how a stored bug report is classified into a structured triage result by a language model,
synchronously and as a stream of progress events, and the guardrails on the tool calls a
classification run may make along the way.

## Requirements

### Requirement: Synchronous triage endpoint returns a structured result
The system SHALL expose `POST /bug-reports/{report_id}/triage` for a stored report. On success it
SHALL respond `200` with a JSON body containing `severity`, `category`, `summary`,
`suggested_actions`, `confidence` and `reasoning`. The system SHALL respond `404` when no report
with that id exists.

#### Scenario: Triage of an existing report
- **GIVEN** a stored report
- **WHEN** a client posts to its triage endpoint
- **THEN** the system responds `200` with all six result fields present

#### Scenario: Triage of a missing report
- **WHEN** a client posts to the triage endpoint of an id that does not exist
- **THEN** the system responds `404`

### Requirement: Structured result fields are constrained
The system SHALL constrain `severity` and `category` to closed sets of named values. The system
SHALL constrain `summary` to a non-empty string no longer than 280 characters, `suggested_actions`
to a list of 1 to 5 non-empty strings each no longer than 200 characters, `confidence` to a number
between 0 and 1 inclusive, and `reasoning` to a non-empty string no longer than 1000 characters. The
system SHALL NOT return a result missing any of the six fields.

#### Scenario: Result respects every field limit
- **WHEN** a triage result is returned
- **THEN** `summary`, each entry of `suggested_actions`, and `reasoning` are within their length
  limits, `suggested_actions` has between 1 and 5 entries, and `confidence` is between 0 and 1

### Requirement: Critical severity requires minimum confidence
The system SHALL NOT return a triage result whose `severity` is the highest severity level with a
`confidence` below 0.5.

#### Scenario: Low-confidence critical result is not returned as-is
- **GIVEN** a classification attempt that would report the highest severity level with confidence
  below 0.5
- **WHEN** the system produces the final triage result for that attempt
- **THEN** the returned result does not have the highest severity level paired with confidence below
  0.5

### Requirement: Classification failure is reported, not hidden
The system SHALL respond `502` when it cannot produce a valid triage result for a report, after a
bounded number of attempts. The system SHALL NOT respond `200` with a result that violates the field
limits or the confidence invariant above.

#### Scenario: Classification cannot be completed
- **GIVEN** a report whose classification attempts are all invalid or all declined
- **WHEN** a client requests triage for it
- **THEN** the system responds `502` and stores nothing new about the report

### Requirement: Streaming triage endpoint emits ordered progress events
The system SHALL expose `GET /bug-reports/{report_id}/triage/stream` returning
`Content-Type: text/event-stream` for a stored report, and `404` before streaming starts when no
report with that id exists. While streaming, the system SHALL emit zero or more tool-call events
(each a start followed by its matching result) for any read-only lookup performed during
classification, followed by the final result event carrying the same six-field result described
above.

#### Scenario: Streamed triage with no tool calls
- **GIVEN** a stored report whose classification needs no lookups
- **WHEN** a client opens the streaming triage endpoint for it
- **THEN** the stream ends with one final event carrying a complete triage result

#### Scenario: Streamed triage with a tool call
- **GIVEN** a stored report whose classification performs one lookup
- **WHEN** a client opens the streaming triage endpoint for it
- **THEN** the stream contains a tool-call-started event followed by a matching tool-call-result
  event, both before the final result event

#### Scenario: Streamed triage that cannot complete
- **GIVEN** a report whose classification cannot produce a valid result
- **WHEN** a client opens the streaming triage endpoint for it
- **THEN** the stream ends with a failure event instead of a result event, and does not close
  silently

### Requirement: Tool calls during classification are restricted to an allowlist
The system SHALL only execute a lookup that is one of its explicitly registered read-only lookups.
When classification attempts a lookup that is not registered, the system SHALL NOT execute it and
SHALL NOT fail the triage request because of it; it SHALL continue classification having recorded
the attempt as rejected.

#### Scenario: Unregistered lookup is rejected without crashing
- **GIVEN** a classification attempt that names a lookup the system does not provide
- **WHEN** that attempt occurs during a triage request
- **THEN** the triage request still completes (successfully or with the failure behavior above, but
  not with an unhandled error) and the unregistered lookup is never executed

### Requirement: Tool call arguments are validated before execution
The system SHALL reject, without executing the lookup, any tool call whose arguments do not match
that lookup's expected shape (including a `source` value outside the system's known set of sources).

#### Scenario: Invalid lookup argument is rejected
- **GIVEN** a classification attempt that calls a registered lookup with a `source` value the system
  does not recognize
- **WHEN** that attempt occurs during a triage request
- **THEN** the lookup is not executed and the triage request continues or fails per the requirements
  above, never with an unhandled error

### Requirement: Tool-calling rounds and output size are bounded
The system SHALL stop issuing further lookups once a fixed round limit is reached within a single
triage request, even if classification keeps requesting more. The system SHALL truncate the content
of any lookup result before it is considered further, to a fixed maximum size.

#### Scenario: Round limit is enforced
- **GIVEN** a classification attempt that keeps requesting further lookups indefinitely
- **WHEN** a triage request runs against it
- **THEN** the system stops issuing lookups at the fixed round limit and still produces a final
  result or failure event, rather than looping indefinitely

### Requirement: Report content and credentials are never logged
The system SHALL NOT write a report's `title`, `description` or `stack_trace` to application logs
during triage. The system SHALL NOT write the credential used to reach the language model to
application logs under any circumstance, including an error path.

#### Scenario: No report content or credential in logs
- **WHEN** a report is triaged, successfully or not
- **THEN** application logs contain identifying and timing information about the attempt but none of
  the report's text fields and no credential value
