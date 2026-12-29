# Spec Delta

## Purpose

Lets this system bound what any single call or any user/session/CI run can spend before the
expensive call is even made, and avoid paying twice for an identical deterministic call, while
keeping provider-side prompt caching effective by never scrambling the static part of a prompt
with per-request dynamic data.

## ADDED Requirements

### Requirement: A single call cannot exceed its configured cost or token caps
The system SHALL reject a call through an LLM-shaped port before making the underlying provider
request when that call's estimated cost exceeds `max_request_cost_usd`, or its input token count
exceeds `max_input_tokens`, or its requested output token count exceeds `max_output_tokens`. The
rejection SHALL be a typed `BudgetExceededError`, raised before the provider is called.

#### Scenario: A call estimated over the per-request cost cap is rejected before the provider call
- **WHEN** a request's estimated cost exceeds the configured `max_request_cost_usd`
- **THEN** the system raises `BudgetExceededError` and the underlying provider is never called

#### Scenario: A call under every cap proceeds normally
- **WHEN** a request's estimated cost and token counts are all within their configured caps
- **THEN** the call proceeds to the provider as normal, with no budget error raised

### Requirement: A rolling budget bounds spend across a user, session, or CI run
The system SHALL track cumulative cost against a configured rolling limit scoped to a user,
session, or CI run identifier, and SHALL raise `BudgetExceededError` before making a call that
would push that scope's cumulative spend over its limit.

#### Scenario: A scope has already exhausted its rolling budget
- **WHEN** a user/session/CI-run scope's already-recorded spend plus a new call's estimated cost
  would exceed that scope's configured rolling limit
- **THEN** the system raises `BudgetExceededError` before the call, even though the call alone
  would be within the per-request cap

### Requirement: An identical deterministic call is served from cache
For a call made at temperature 0 (or otherwise declared deterministic), the system SHALL cache
the result keyed by the normalized prompt, model, prompt version, context, and tenant, and SHALL
return the cached result for a repeat of that exact key without calling the underlying provider
again. Every lookup against this cache, hit or miss, SHALL be counted and that count SHALL be
visible in the request's trace.

#### Scenario: A repeated identical deterministic call is served from cache
- **WHEN** a second request is made with the same prompt, model, prompt version, context, and
  tenant as a prior deterministic call whose result is still cached
- **THEN** the cached result is returned and the underlying provider is not called again

#### Scenario: A cache hit is counted and visible in the trace
- **WHEN** a request is served from the cache
- **THEN** the request's trace records a cache hit, distinguishable from a cache miss that went
  to the provider

### Requirement: A non-deterministic call is never served from the deterministic cache
The system SHALL NOT serve a cached result for a call that is not declared deterministic (for
example, one made at a non-zero temperature).

#### Scenario: A non-deterministic call always reaches the provider
- **WHEN** a call is made at a non-zero temperature
- **THEN** the system does not look it up in or store it into the deterministic cache, and the
  provider is called every time

### Requirement: Static prompt content precedes dynamic content in every call
For every call through an LLM-shaped port, the system SHALL place the static system prompt and
any tool descriptions as the first elements of the message sequence sent to the provider, with no
per-request dynamic value (such as a timestamp or request id) inside that static prefix. Dynamic
content (retrieved chunks, conversation history) SHALL be placed after the static prefix.

#### Scenario: Two requests with identical static content produce an identical prefix
- **WHEN** two different requests use the same system prompt and tool descriptions but different
  retrieved chunks or conversation history
- **THEN** the message sequence sent to the provider for both requests has byte-for-byte
  identical content in its static prefix, differing only in the trailing dynamic portion
