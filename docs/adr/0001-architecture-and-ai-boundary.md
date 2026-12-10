# 0001. Architecture and AI boundary

## Status

Accepted

## Context

`bug-saas` is a FastAPI "AI Incident & Bug Triage" backend. As of Week 2,
the only implemented slice is ingest, store and read of bug reports in
PostgreSQL (`src/app/`). Weeks 3-4 add a concrete LLM/AI triage module and
new external dependencies: an LLM SDK and possibly vector search. Before
any vendor SDK lands, we need to settle how business logic depends on AI
capabilities, so adding or swapping a provider later is localized.

## Decision

Settle the existing layering as the project's hexagonal structure, using
the current, real folder names (not a rename): `api/` (HTTP, composition
root) -> `services/` (business logic, domain+application combined;
depends only on `ports.py`) -> `ports.py` (`Protocol` definitions) <-
`adapters/` + `db/` (infrastructure implementing the ports).

Add a `TriageClassifierPort` Protocol to `ports.py` now, before any
concrete LLM SDK dependency exists, so `services/` never imports a vendor
SDK directly. Its `classify` method takes two separate arguments —
untrusted ticket text and trusted, structured metadata — rather than one
combined object: a "quarantined classifier" that returns only a closed,
strictly-typed `TriageResult`, never free text, with no tool/network
access beyond calling the LLM/model itself.

## Consequences

- (+) Provider swaps (OpenAI, Anthropic, Ollama, local model) only touch a
  new adapter; `services/` is untouched.
- (+) The typed, two-argument signature makes it structurally awkward for
  a future adapter to blend untrusted text and trusted metadata into one
  prompt string without noticing.
- (+) Unit tests can fake `TriageClassifierPort` without a real LLM,
  network, or vendor SDK.
- (-) One more layer of indirection/DTOs to maintain before any real LLM
  call exists.
- (-) The exact shape of `TriageResult` is a guess until Week 3's real
  requirements are known and may need to change.
- (-) `classify` is synchronous; if Week 3 calls it from an async route, it
  will need an async port variant or a threadpool/worker, not an inline
  blocking call on the event loop.

## Rejected Alternatives

- A full target-architecture design doc instead of a short ADR — rejected;
  the project already has
  `openspec/changes/archive/2026-12-02-add-core-module/design.md` for
  that, and an ADR is shorter, meant to be re-read before touching the
  boundary.
- A single combined `TriageRequest` DTO holding both ticket text and
  metadata — rejected; it hides the trust-boundary distinction behind one
  object a careless future adapter could serialize whole into a prompt.
