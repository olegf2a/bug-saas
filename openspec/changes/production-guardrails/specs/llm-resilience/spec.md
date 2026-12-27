# Spec Delta

## Purpose

Lets a call through an LLM-shaped or tool-executor port survive a slow or flaky provider without
hanging the caller, without retrying mistakes that will never succeed, and without a single
unhealthy provider taking the whole system down with it — falling back to a secondary provider or
an honest degraded result instead.

## ADDED Requirements

### Requirement: Every call is bounded by a hard timeout
A call through `TriageClassifierPort`, `GroundedAnswererPort`, `AgentLLMPort`, `JudgePort`, or
`ToolExecutorPort` SHALL be bounded by a configured timeout. The system SHALL NOT let such a call
run unbounded.

#### Scenario: The provider never responds
- **WHEN** the underlying provider call exceeds the configured timeout without returning
- **THEN** the call is abandoned at the timeout boundary and treated as a retryable transient
  failure, not left pending indefinitely

### Requirement: Only transient failures are retried
The system SHALL retry a failed call, with exponential backoff and jitter between attempts, only
when the failure is transient: a rate limit, a 502/503/504, a timeout, or a connection failure.
The system SHALL NOT retry a call that failed with a non-transient error such as a 400, 401, or
403, or a request-validation failure.

#### Scenario: A rate-limit response is retried
- **WHEN** a call fails with a 429 response
- **THEN** the system retries it, up to the configured attempt limit, with increasing backoff
  between attempts

#### Scenario: An authentication failure is not retried
- **WHEN** a call fails with a 401 or 403 response
- **THEN** the system does not retry it and surfaces the failure immediately

### Requirement: A circuit breaker protects a failing provider from further load
The system SHALL track consecutive failures (or a failure-rate threshold) per provider and open a
circuit breaker once that threshold is reached. While open, the system SHALL skip the primary
provider entirely and route to its configured fallback without attempting the primary call.
After a cooldown period, the breaker SHALL allow exactly one probe call through
(half-open); a successful probe SHALL close the breaker, and a failed probe SHALL reopen it.

#### Scenario: Repeated failures open the breaker
- **WHEN** the primary provider fails a configured number of consecutive calls
- **THEN** the breaker opens, and the next call is routed to the fallback provider without an
  attempt against the primary

#### Scenario: A successful probe after cooldown closes the breaker
- **WHEN** the breaker has been open for its cooldown period and the next call to the primary
  succeeds
- **THEN** the breaker closes and subsequent calls go to the primary again

#### Scenario: A failed probe after cooldown reopens the breaker
- **WHEN** the breaker has been open for its cooldown period and the next call to the primary
  fails
- **THEN** the breaker reopens and the following call is again routed to the fallback without
  attempting the primary

### Requirement: A fallback provider is used when the primary is unavailable
The system SHALL fall back to a configured secondary provider when the primary provider's call
fails after exhausting its retries or when the breaker is open for the primary.

#### Scenario: The primary is open and a request arrives
- **WHEN** the circuit breaker for the primary provider is open and a new request needs that
  port's capability
- **THEN** the fallback provider answers the request instead, and the result records that a
  fallback was used

### Requirement: Total failure degrades gracefully instead of raising to the caller
When both the primary and the fallback provider fail for a request, the system SHALL NOT return
an unhandled exception or raw traceback to the caller. For a retrieval-backed answer where
retrieval itself already succeeded, the system SHALL instead respond within the port's existing
result shape with an honest statement that no answer could be generated (never a fabricated
one) and no citations, rather than surface the underlying provider failure to the caller.

#### Scenario: Both providers fail on a knowledge query after retrieval succeeded
- **WHEN** both the primary and fallback grounded answerer fail for `POST /knowledge/query`
  after retrieval has already returned chunks
- **THEN** the response is still a `200` carrying an answer that honestly states no answer could
  be generated and an empty citations list, rather than a `500` or an unhandled exception

#### Scenario: A degraded response is distinguishable from a true no-evidence response
- **WHEN** a knowledge-query response resulted from total provider failure rather than retrieval
  finding no relevant chunk
- **THEN** that distinction is recorded in the request's trace/observability record (per
  `llm-observability`), so an operator can tell a degraded-provider response apart from a
  genuine no-evidence response without the caller-visible response schema needing a new field
