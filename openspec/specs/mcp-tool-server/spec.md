# mcp-tool-server Specification

## Purpose

Defines the custom MCP server's own contract, independent of any specific caller: which tools and
resource it exposes, how their results and errors are shaped, and the bounds it enforces on its
own inputs and outputs.

## Requirements

### Requirement: Listing tools describes each one's shape and effect
The system SHALL respond to a tool-listing request with a fixed set of tools including at least
`search_incidents`, `get_runbook_steps` and `propose_ticket_update`, each with a name, an argument
schema, and an annotation stating whether it only reads data or changes stored data.

#### Scenario: Tool list is inspectable before any call
- **WHEN** a caller lists the server's tools
- **THEN** the response names `search_incidents`, `get_runbook_steps` and `propose_ticket_update`,
  and each one's annotation correctly identifies whether it changes stored data

### Requirement: Read-only tools never change stored data
`search_incidents` and `get_runbook_steps` SHALL NOT create, modify or delete any stored report,
index entry, or other persisted data, regardless of how many times or with what arguments they are
called.

#### Scenario: Repeated read-only calls leave data unchanged
- **GIVEN** any stored data the server can read
- **WHEN** `search_incidents` or `get_runbook_steps` is called any number of times with any valid
  arguments
- **THEN** the stored data is identical to before those calls

### Requirement: Tool results are bounded in size
Every tool result SHALL contain no more than a fixed maximum number of items, and no single
returned text field SHALL exceed a fixed maximum length; content beyond that length SHALL be cut
with an explicit marker stating that it was truncated.

#### Scenario: A query matching many results is capped
- **GIVEN** a query whose unbounded result would exceed the fixed maximum number of items
- **WHEN** `search_incidents` or `get_runbook_steps` is called with it
- **THEN** the returned result contains no more than that maximum, not the full match count

#### Scenario: Long content is truncated with a marker
- **GIVEN** a matching item whose text exceeds the fixed maximum length
- **WHEN** it is returned in a tool result
- **THEN** its text is cut to that length and ends with an explicit truncation marker

### Requirement: Invalid or out-of-range arguments are rejected with an actionable error
The system SHALL reject, without performing any lookup, a tool call whose arguments do not match
the tool's schema or whose result-size argument is outside its allowed range. The rejection SHALL
state what a valid call looks like, not only an error code.

#### Scenario: Out-of-range limit rejected
- **GIVEN** a call to `search_incidents` or `get_runbook_steps` whose requested result count
  exceeds the tool's allowed maximum
- **WHEN** that call is made
- **THEN** the server performs no lookup and returns an error naming the allowed range

#### Scenario: Malformed report id rejected
- **GIVEN** a call to `propose_ticket_update` whose report id is not a validly formed identifier
- **WHEN** that call is made
- **THEN** the server performs no lookup or change and returns an error naming the expected id
  format

### Requirement: The mutating tool changes only the one report it names
`propose_ticket_update` SHALL change only the status of the single report identified by its
argument, to exactly the requested value, and SHALL NOT affect any other report or field. A report
id that does not exist SHALL be rejected with an actionable error, not a server error.

#### Scenario: Update applies to the named report only
- **GIVEN** two stored reports
- **WHEN** `propose_ticket_update` is called naming one of them
- **THEN** only that report's status reflects the call; the other report is unchanged

#### Scenario: Unknown report id rejected
- **GIVEN** a call to `propose_ticket_update` naming a report id that does not exist
- **WHEN** that call is made
- **THEN** no status is changed and the server returns an actionable error instead of a server
  error

### Requirement: A resource exposes aggregate counts without report content
The system SHALL expose a resource returning aggregate counts (stored reports by status, indexed
knowledge-chunk counts) and SHALL NOT include any individual report's title, description, stack
trace, or other content in that resource.

#### Scenario: Resource reflects current counts without content
- **WHEN** a caller reads the health-summary resource
- **THEN** the response contains counts by status and index size, and no stored report's title,
  description or stack trace appears anywhere in it

### Requirement: Errors never carry credentials or raw internal detail
No error message returned by any tool or resource SHALL contain a credential, a database
connection string, or a raw stack trace.

#### Scenario: Underlying failure is sanitized before it reaches the caller
- **GIVEN** a tool call that fails because of an underlying storage or transport error
- **WHEN** the server returns that failure to the caller
- **THEN** the returned error contains no credential, connection string, or raw stack trace

### Requirement: Diagnostic output never appears inside a protocol response
The system SHALL send its own diagnostic and log output only to its log output, never interleaved
into the content of a tool result, resource read, or other protocol response.

#### Scenario: A tool call that logs internally still returns only its result
- **GIVEN** a tool call that produces internal diagnostic output while handling the request
- **WHEN** the caller reads that call's response
- **THEN** the response contains only the tool's result content, with no diagnostic line mixed into
  it
