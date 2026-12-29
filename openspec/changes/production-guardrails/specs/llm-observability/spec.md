# Spec Delta

## Purpose

Lets every call this system makes through an LLM-shaped port, and every retrieval or tool call
that surrounds it, be recorded as a span with enough cost, token, and outcome detail to debug and
bill for in production, without ever slowing down or breaking the response the caller is waiting
on, and without ever leaking secrets or personal data into the record.

## ADDED Requirements

### Requirement: A request produces a root span with cost and status
Every call through `TriageClassifierPort`, `GroundedAnswererPort`, `AgentLLMPort`, or
`JudgePort` SHALL produce exactly one root span carrying a `trace_id`, a `session_id` (or
`tenant_id` where applicable), an application version, the total latency in milliseconds, the
total cost in USD, and a final status. The root span SHALL be closed exactly once per request,
whether the call succeeds, fails, or falls back.

#### Scenario: Successful call closes its root span with status and cost
- **WHEN** a request completes a classification, grounded-answer, agent-step, or judge call
  successfully
- **THEN** the root span records a non-error status, a total latency, and a total cost greater
  than or equal to zero

#### Scenario: A failed call still closes its root span
- **WHEN** the underlying call raises `LLMTransportError` or `LLMContractError` after exhausting
  its own retries
- **THEN** the root span is still closed, with an error status and whatever latency/cost had
  already accrued, rather than being left open or silently dropped

### Requirement: Child spans record retrieval, generation, and tool-call detail
A root span for a retrieval-backed or tool-using request SHALL carry child spans: a
`retrieval`-kind span with the requested `top_k` and the number of hits returned, a
`generation`-kind span with the model name, input/output/cached token counts, cost, finish
reason, and whether a fallback model answered instead of the primary, and a `tool-call`-kind span
per tool invocation with the tool name, outcome status, and latency.

#### Scenario: A knowledge-query request records a retrieval child span and a generation child span
- **WHEN** `POST /knowledge/query` retrieves chunks and then calls the grounded answerer
- **THEN** the root span has one retrieval child span with the requested `top_k` and the actual
  hit count, and one generation child span with the model name and token counts

#### Scenario: An agent step that calls a tool records a tool-call child span
- **WHEN** an agent-triage run executes a tool call as part of a step
- **THEN** that step's generation child span is accompanied by a tool-call child span naming the
  tool, its outcome status, and its latency

### Requirement: Telemetry export never fails or delays the response
The system SHALL NOT allow a slow, unreachable, or erroring telemetry backend to raise an
exception out of the request path or to add perceptible delay to the caller's response.

#### Scenario: The telemetry exporter is unreachable
- **WHEN** the configured telemetry backend cannot be reached at all during a request
- **THEN** the request's own response (success, error, or degraded) is still returned to the
  caller with no exception raised on account of the export failure, and no added delay waiting on
  the exporter

### Requirement: Trace and log content is redacted and can be limited to metadata only
Anything written to a trace or a log SHALL have secrets and personal data redacted per the
redaction rules of `llm-guardrails`' before-log scrubbing requirement before it is recorded. A
configuration flag SHALL allow disabling the recording of raw prompt/response content on spans
entirely, leaving only metadata (tokens, cost, latency, status, model, ids).

#### Scenario: Raw content logging is disabled
- **WHEN** the content-logging configuration flag is turned off
- **THEN** no span or log entry for that request contains the raw prompt or response text, while
  token counts, cost, latency, and status are still recorded

#### Scenario: A secret appears in content that would otherwise be traced
- **WHEN** content-logging is enabled and the traced content contains a value matching a
  secret or PII pattern
- **THEN** the value is replaced with its redacted placeholder before the span or log is written,
  never with the original value

### Requirement: The response carries its own trace id
Every HTTP response from an endpoint that makes an LLM-shaped port call SHALL include an
`X-Trace-Id` header whose value identifies that request's root span.

#### Scenario: A triage request's response carries its trace id
- **WHEN** a client calls `POST /bug-reports/{report_id}/triage`
- **THEN** the response includes an `X-Trace-Id` header, and that value identifies the root span
  recorded for that request
