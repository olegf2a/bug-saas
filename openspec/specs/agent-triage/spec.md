# agent-triage Specification

## Purpose

Defines how a stored report gets a bounded, human-in-the-loop-gated multi-step investigation
instead of a single classification call, including every way the run can stop and who is allowed
to change the report's status as a result.

## Requirements

### Requirement: Agent-triage endpoint starts a bounded investigation
The system SHALL expose `POST /bug-reports/{report_id}/agent-triage` for a stored report. On
success it SHALL respond `200` with a run identifier, a stop reason, and the ordered history of
steps taken. The system SHALL respond `404` when no report with that id exists.

#### Scenario: Started for an existing report
- **GIVEN** a stored report
- **WHEN** a client posts to its agent-triage endpoint
- **THEN** the system responds `200` with a run identifier, a stop reason, and a step history

#### Scenario: Started for a missing report
- **WHEN** a client posts to the agent-triage endpoint of an id that does not exist
- **THEN** the system responds `404`

### Requirement: A run always ends in one of a fixed set of stop reasons
The system SHALL end every run with exactly one of: completed, the step limit reached, the token
budget exceeded, a repeated-call loop detected, or awaiting human approval. The system SHALL NOT
end a run with an unhandled error visible to the client.

#### Scenario: Step limit reached
- **GIVEN** an investigation that keeps finding reasons to take another step
- **WHEN** it reaches the fixed step limit
- **THEN** the run stops with that stop reason and the response still carries the steps taken so
  far, rather than failing the request

### Requirement: An exhausted token budget still yields a best-effort answer
When a run's token budget is exhausted before it would otherwise stop, the system SHALL make one
final step with no tool access to summarize the facts gathered so far, rather than discarding them.

#### Scenario: Budget exhausted mid-investigation
- **GIVEN** a run that has gathered at least one search result before its token budget is exhausted
- **WHEN** the budget limit is reached
- **THEN** the run stops with the budget-exceeded stop reason and its response still contains a
  summary built from the facts already gathered

### Requirement: A repeated identical tool call stops the run
The system SHALL detect when the same tool is called with the same arguments repeatedly without
new information resulting, and SHALL stop the run with a dedicated stop reason instead of repeating
that call indefinitely.

#### Scenario: Same failing call repeated
- **GIVEN** a tool call that fails and is then retried with identical arguments
- **WHEN** that exact call is attempted again a third time
- **THEN** the run stops with the loop-detected stop reason before a fourth attempt is made

### Requirement: A destructive tool call requires explicit human approval
The system SHALL NOT execute a tool marked as changing external state as part of a run. When such a
call is about to happen, the system SHALL stop the run with an awaiting-approval stop reason,
identifying the pending call, and SHALL NOT have performed it.

#### Scenario: Investigation reaches a proposed status change
- **GIVEN** a run that has gathered enough evidence to propose a status change for the report
- **WHEN** it is about to make that change
- **THEN** the run stops with the awaiting-approval stop reason, the pending change is named in the
  response, and the report's stored status is unchanged

### Requirement: Approval resumes a run exactly once
The system SHALL expose `POST /bug-reports/{report_id}/agent-triage/{run_id}/approve` accepting
whether the pending call is approved. Approving it SHALL perform that call and then resume the run.
Declining it SHALL resume the run without performing it. The system SHALL respond `404` for an
unknown run and SHALL respond `409`, without repeating any effect, for a run that is not currently
awaiting approval.

#### Scenario: Approval performs the pending change
- **GIVEN** a run stopped awaiting approval for a status change
- **WHEN** a client approves it
- **THEN** the report's stored status reflects the change and the run resumes

#### Scenario: Decline skips the pending change
- **GIVEN** a run stopped awaiting approval for a status change
- **WHEN** a client declines it
- **THEN** the report's stored status is unchanged and the run resumes without that change

#### Scenario: Approving twice does not double-apply
- **GIVEN** a run whose pending change was already approved and performed
- **WHEN** a client calls approve again for the same run
- **THEN** the system responds `409` and the change is not performed a second time

### Requirement: Only an approved proposal changes a report's status
The system SHALL NOT change a report's stored status through any path other than an approved
agent-triage proposal for that report.

#### Scenario: Status unchanged outside of an approved proposal
- **GIVEN** a stored report that has never had an approved agent-triage proposal
- **WHEN** any amount of time passes, including runs of its agent-triage endpoint that do not reach
  approval
- **THEN** the report's status remains unchanged from what it was before any run started

### Requirement: An unrecognized or invalid tool call is rejected without failing the run
The system SHALL reject, without executing it, any tool call that names a tool it does not provide
or whose arguments do not match that tool's expected shape, and SHALL NOT fail the run because of
it; it SHALL continue the run having recorded the attempt as rejected.

#### Scenario: Invalid arguments rejected mid-run
- **GIVEN** a run that attempts a tool call with an argument value outside that tool's accepted
  range
- **WHEN** that attempt occurs
- **THEN** the call is not executed, the run records it as rejected, and the run continues or ends
  per the stop-reason requirements above, never with an unhandled error

### Requirement: Report content and credentials are never logged
The system SHALL NOT write a report's `title`, `description` or `stack_trace`, or the credential
used to reach the language model, to application logs during a run, including on a path that ends
in any stop reason.

#### Scenario: No report content or credential in logs
- **WHEN** a run completes or stops for any reason
- **THEN** application logs contain identifying and timing information about the run but none of
  the report's text fields and no credential value
