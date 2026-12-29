# Design

## Context

See `proposal.md` - Why. The existing hexagonal layering (`api/` -> `services/` -> `ports.py` <-
`adapters/`/`db/`, per `docs/adr/0001-architecture-and-ai-boundary.md`) and `import-linter`'s
contract (`pyproject.toml`'s `[tool.importlinter]`) already forbid `app.services` from importing
`app.adapters`/`app.db`/`app.api`/FastAPI/SQLAlchemy, and forbid `app.ports` from importing
inward. This change adds nothing to that contract; it is the reason the whole change is possible
without touching `src/app/services/agent_runner.py` or `src/app/services/triage.py` at all —
every new behavior is a `Port` Protocol implementation composed at the `Depends(...)` factory
functions in `src/app/api/{triage,knowledge,agents}.py`, exactly where `get_classifier`/
`get_agent_llm`/`get_answerer` already choose between the Anthropic and Ollama adapters today.
`adapters/llm/retry.py`'s `call_with_transport_retry` already implements provider-agnostic
backoff with a retryable/non-retryable exception split; `Settings.llm_timeout_seconds` already
bounds every call. `src/app/services/agent_runner.py`'s `_untrusted_tool_content` and
`adapters/llm/grounded_answerer.py`'s `<retrieved_chunk trust="untrusted">` wrapping already
solve indirect prompt injection; the HITL gate on `ToolSpec.is_destructive` already solves
excessive agency (`docs/security/threat-model.md` LLM01/LLM06). None of that is rebuilt here.

## Goals / Non-Goals

**Goals:**
- Every new behavior (tracing, resilience, budget/cache, guardrails) is a decorator over an
  existing Port Protocol, composed only at the `api/` composition root.
- No existing endpoint's request/response JSON schema, status codes, or `services/` behavior
  changes as an observable side effect of this work (see `proposal.md` - Modified Capabilities:
  none).
- Every new piece of infrastructure (Redis cache, OTel exporter) is fail-safe by default: with no
  endpoint configured, tests and `make check` run exactly as they do today, with zero live
  dependency.

**Non-Goals:**
- A tenant/auth model. No authentication exists yet in this project; `tenant_id` is an opaque,
  caller-supplied or generated string carried through tracing/budget/cache keys, not a new
  identity system.
- A UI or query surface over stored traces/cost data.
- Rebuilding indirect-injection isolation or the HITL gate (see Context above).
- Persisting circuit-breaker or budget state across process restarts. In-process state is
  accepted for the same reason `api/agents.py`'s run store already is (design precedent from
  `agents-and-mcp`'s Decision 5): this project runs one worker process in its current deployment
  shape, and a reset breaker/budget on restart is a safe failure mode (CLOSED, zero spend), not an
  unsafe one.

## Decisions

**1. A fixed decorator order, composed once per port at each `Depends(...)` factory.**
`ResilientLLMAdapter(InstrumentedLLMAdapter(GuardrailedAdapter(primary)), fallback=...,
breaker=...)` — guardrails innermost (closest to the real provider call, so redaction happens on
exactly what is sent and exactly what comes back), tracing around that (so a span covers the
guardrail-adjusted call and its retries), resilience outermost (so a span exists even for a call
that never reaches the provider because the breaker is open, and so budget/cache checks — which
must happen *before* any expensive call — run before the traced/guarded call is even attempted).
Concretely the outermost layer is really two decorators in sequence,
`BudgetedCachedAdapter(ResilientLLMAdapter(InstrumentedLLMAdapter(GuardrailedAdapter(primary))))`:
budget/cache must short-circuit before a span is opened for a call that never happens. **Rejected
alternative:** one monolithic "production adapter" class doing all four concerns — rejected
because it would be untestable in isolation (the DoD requires testing retries, breaker, cache, and
guardrails independently against fakes) and would duplicate itself per port instead of wrapping a
`Protocol` generically.

**2. One thin class per Port Protocol per concern, sharing per-call logic via a small private
helper function within each module, not one generic decorator parameterized over the Port
Protocol it wraps.** Each concern (`Instrumented*`, `Resilient*`, `BudgetedCached*`,
`Guardrailed*`) gets four classes — one per `TriageClassifierPort`/`GroundedAnswererPort`/
`AgentLLMPort`/`JudgePort` — each reading identically to its own Port Protocol's method
signatures, with the logic that is actually shared (tracing span lifecycle, breaker/fallback
bookkeeping, budget cap checks, redaction) factored into one module-private function
(`_traced_call`, `_mark_fallback_used`, `_check_per_call_caps`, ...) that every one of that
module's four classes calls. This is what was actually built (`instrumented.py` task 2.2,
`resilient.py` task 3.3, both already merged) and is continued here (`budgeted_cached.py` task
4.1): mypy `--strict` and this project's "Request and response bodies are Pydantic v2 models,
not raw dicts" strong-typing convention make a `Callable[..., T]`-generic approach awkward
against four structurally different Protocol method signatures (different argument shapes,
`classify_stream`'s generator return vs the other three's plain return), and four thin classes
that each read as their own Port Protocol is more readable for the DoD's "test retries/breaker/
cache/guardrails independently" requirement than one generic class with per-port configuration
plumbing bolted on to recover that type information. **Rejected alternative:** per-port
duplication of *provider-specific* logic, mirroring how `AnthropicTriageClassifier`/
`AnthropicAgentLLM`/`AnthropicGroundedAnswerer` are already three separate provider adapter
classes — rejected here specifically because that duplication is *provider-specific logic that
differs*, whereas tracing/retry/budget/redaction logic is identical across ports; duplicating
identical logic four times with no shared helper at all is exactly the speculative-abstraction-
free principle is used against — which is why each module still factors its shared logic into
one private helper rather than copy-pasting it four times over.

**3. Tracing: OpenTelemetry SDK, console/in-memory exporter when no OTLP endpoint is
configured.** `OTEL_EXPORTER_OTLP_ENDPOINT` unset (the default, including in `make check`/CI/
tests) selects an in-memory span processor that never performs network I/O — so unit tests assert
against spans directly, no live collector, no non-determinism. The fail-safe requirement
(`llm-observability`'s "Telemetry export never fails or delays the response") is implemented by
running the real OTLP exporter in `BatchSpanProcessor`'s default background-thread, fire-and-
forget mode, and by wrapping every span-closing call in a try/except that logs and swallows
rather than propagates — the request's own return value is never gated on export succeeding.
**Rejected alternative:** a hand-rolled JSONL tracer (simpler, zero new dependency) — rejected per
the user's explicit choice (see `proposal.md` New runtime dependencies) in favor of a vendor-
neutral, CNCF-standard wire format a real observability backend (Jaeger, Tempo, Honeycomb, ...)
can ingest without a translation layer, which is the actual point of "production-ready."

**4. Redaction runs on structured fields, not a single flattened string.** The `GuardrailedAdapter`
scrubs each `AgentMessage`/ticket-text/chunk-content field it has access to independently
(mirroring how `TriageClassifierPort.classify` already keeps `ticket_text` and `metadata`
separate), rather than serializing the whole call payload to one string and regexing that —
preserves field boundaries so a redaction match in `description` can't accidentally consume part
of `stack_trace`, and matches this project's existing "ticket_text is untrusted, metadata is
trusted" split (`ports.py`'s `TriageClassifierPort.classify` docstring).

**5. The injection input guard is a heuristic allow-by-default classifier, not an LLM call.** A
second LLM call to detect prompt injection would double cost and latency on every single request
and introduce its own injectable surface; the guard is a bounded set of phrase/pattern heuristics
(instruction-override phrases, system-prompt-extraction phrases, command-invocation phrases)
plus the existing length limit, tuned against the DoD's required benign-case tests (`.gitignore`,
retry/backoff, "instructions" in its ordinary sense) to keep the false-positive rate at zero for
those cases. **Rejected alternative:** an LLM-based injection classifier — left as a documented
future upgrade path (see Open Questions), not built now, consistent with keeping this change
within one week's scope.

**6. Graceful degradation reuses the existing `GroundedAnswer` shape; it does not add a new
response field.** When both the primary and fallback grounded answerer fail after retrieval
already succeeded, the degraded result is `GroundedAnswer(answer=<honest "no answer could be
generated" text>, citations=[], insufficient_evidence=True)` — the exact shape
`empty_evidence_answer()` (`adapters/llm/grounded_answerer.py`) already produces for the "no
relevant chunk" case, with a different message text. The distinction between "truly no relevant
evidence" and "a provider failure produced an honest non-answer" lives in the trace
(`llm-observability`'s status field), not in a new HTTP-visible field. **This is the one place
this design deliberately avoids widening an existing capability's contract**; see `proposal.md`'s
Modified Capabilities note. **Rejected alternative:** adding a `degraded: bool` field to
`GroundedAnswer` — rejected because it would make `knowledge-retrieval` a Modified Capability for
a distinction only an operator needs, not a caller: a caller gets exactly the same honest signal
("I don't have a confident grounded answer") either way, which is what `insufficient_evidence`
already means at the API boundary.

**7. The Redis-backed cache is additive to Redis's existing Dramatiq-broker role, never shared
keyspace.** Cache keys are namespaced under a dedicated prefix (e.g. `llmcache:v1:...`) and use a
separate logical DB index or key prefix from Dramatiq's own queue keys, so a cache flush can never
touch in-flight queue messages and vice versa. `REDIS_URL` already exists as the Dramatiq broker
setting; the cache adapter reads the same `REDIS_URL` (one Redis instance, two namespaced uses),
per the user's explicit decision in the task brief. **Rejected alternative:** a second Redis
service in `docker-compose.yml` — rejected as unnecessary: the existing instance is healthchecked,
idle for this exact purpose, and namespacing is sufficient isolation for this project's scale.

**8. Budget/cache keys use an opaque `tenant_id`.** Read from an optional
`X-Tenant-Id`/`X-Session-Id` request header when present, else a per-request generated id (so
budget/cache still function with zero caller cooperation, just without cross-request budget
pooling for an uncooperative caller). **Rejected alternative:** waiting for a real auth system
before building budget scoping — rejected because budget caps are valuable (and testable) even
before multi-tenant auth exists; this is explicitly not a security boundary (a caller can evade
its own rolling limit by omitting the header), only a cost-control convenience, and is documented
as such.

**9. Settings additions follow the existing `Settings(BaseSettings)` pattern exactly**: new
fields with safe production-sane defaults (e.g. breaker threshold 5 consecutive failures, cooldown
30s; cache TTL 1h; `max_request_cost_usd` a conservative per-call ceiling), `TRACE_CONTENT_ENABLED:
bool = True` (metadata-only redaction already protects secrets even with content on; operators can
flip to metadata-only for stricter environments), `redis_url: str` (reusing the Dramatiq broker's
existing env var name/value in `docker-compose.yml` — one setting, two consumers), and
`otel_exporter_endpoint: str = ""` (empty means in-memory/no-op per Decision 3).

## Risks / Trade-offs

- [A heuristic injection guard can still be bypassed by a sufficiently creative direct-injection
  phrasing it wasn't tuned against] → Mitigated by layering: even a bypassed input guard still
  faces the output guard (leaked system prompt/secrets caught on the way out) and the unchanged
  HITL gate (no destructive action without approval regardless of what the model was tricked into
  requesting). Documented as a residual risk in `docs/security/threat-model.md`'s updated LLM01
  entry, not claimed as solved.
- [Redaction regexes can both over-match (false positive on benign technical content, e.g. a
  commit hash that looks like a token) and under-match (a secret format the patterns don't
  cover)] → Mitigated by the DoD's explicit benign-case test requirement and by keeping the
  regex set to well-known, high-confidence formats (`sk-`, `ghp_`, `Bearer `, PEM headers, email,
  phone, card-number checksummed patterns) rather than a broad catch-all that would over-redact
  ordinary text.
- [In-process circuit-breaker and budget state resets on restart or isn't shared across multiple
  worker processes] → Accepted, same trade-off and rationale as `api/agents.py`'s existing
  in-memory run store (Non-Goals above); a future change can move this to Redis-backed shared
  state if multi-process deployment becomes real.
- [Adding `redis`/`opentelemetry-*` as new runtime dependencies increases the dependency surface
  mypy/pytest pre-commit hooks must resolve] → Mitigated by both being official, actively
  maintained packages (redis-py is the official Redis client; `opentelemetry-sdk` and its OTLP
  exporter are CNCF-governed) — consistent with every other dependency already in
  `requirements.txt` (`anthropic`, `openai`, `mcp` are all official SDKs, not community wrappers).
- [Reusing `insufficient_evidence=True` for a provider-failure degraded response (Decision 6)
  slightly overloads that field's original "no relevant chunk found" meaning] → Mitigated by the
  field's existing requirement text only constraining the no-relevant-chunk case
  one-directionally ("WHEN retrieval finds no chunk... THEN insufficient_evidence true"); it does
  not claim the converse, so this is additive, not contradictory. The trace record carries the
  true distinction for anyone who needs it.

## Migration Plan

- No database migration: no new table or column. `requirements.txt` and
  `.pre-commit-config.yaml`'s `additional_dependencies` gain `redis`, `opentelemetry-sdk`,
  `opentelemetry-exporter-otlp-proto-http` (tracked as its own task, see `tasks.md`).
- Roll out per-port, matching `tasks.md`'s task grouping: observability first (lowest risk, purely
  additive), then resilience (changes failure-path behavior, needs the fallback cascade wired),
  then cost control (needs Redis actually reachable in every environment that wants caching —
  degrades to "always miss, always call provider" if Redis is unreachable, never a hard failure),
  then guardrails last (most behavior-changing — can reject input that previously succeeded).
- Rollback is per-decorator: because every concern is a composable wrapper at the `Depends(...)`
  factory, disabling any one of them (e.g. if the injection guard's false-positive rate turns out
  non-zero in practice) is a one-line change in `api/{triage,knowledge,agents}.py` removing that
  layer from the chain, not a revert of the whole change.
- `docker-compose.yml`'s `redis` service needs no change (already healthchecked, already a
  dependency of `app`); no new service is added.

## Open Questions

- Exact numeric defaults for circuit-breaker thresholds/cooldown, budget caps, and cache TTL are
  left to `tasks.md`'s implementation task to pick conservative, documented values and record them
  in `.env.example` — these are tunable operational parameters, not a decision that changes the
  spec, approach, or task breakdown.
- Whether the injection/output guard should later be upgraded to an LLM-based classifier (Decision
  5's rejected alternative) is deferred to a future change if the heuristic's real-world false-
  negative rate turns out to matter; it does not block this change's scope.
