# Proposal

## Why

Every LLM call in this project today goes straight through a bare provider adapter
(`AnthropicTriageClassifier`, `OllamaAgentLLM`, `AnthropicGroundedAnswerer`, ...): no span or cost
is recorded, a slow or 5xx provider call has nothing but the raw transport-retry loop between it
and the caller, a failing provider has no fallback, every call is billed in full even when an
identical deterministic call was just made, and recovered PII/secrets reach a trace or log with no
scrubbing step. `README.md`'s own Week 5 roadmap entry calls this out as "not started": tracing and
observability, caching, fallbacks between models, accuracy metrics, and release. Homework 9 is that
week: make the service production-ready by wrapping the *existing* ports
(`TriageClassifierPort`, `GroundedAnswererPort`, `AgentLLMPort`, `JudgePort`, `RetrieverPort`,
`ToolExecutorPort`, `EmbeddingPort`) in infrastructure adapters composed at the FastAPI `Depends`
composition roots, without changing what any port contractually does or touching
`src/app/services/`.

## What Changes

- Add an `InstrumentedLLMAdapter`-style decorator per LLM-shaped port: a root span (`trace_id`,
  `session_id`/`tenant_id`, `app_version`, `total_latency_ms`, `total_cost_usd`, `status`) with
  child spans for retrieval, generation, and tool calls (tokens, cost, cached tokens, finish
  reason, fallback flag). Export is OpenTelemetry-based and fail-safe: a slow/unreachable
  exporter never fails or delays the user-facing response. A `TRACE_CONTENT_ENABLED` setting
  gates whether raw prompt/response content is attached to a span (metadata-only by default is
  not required, but content must be scrubbed either way — see guardrails below). The request's
  trace id is echoed back as an `X-Trace-Id` response header.
- Add a `ResilientLLMAdapter`-style decorator: reuses `Settings.llm_timeout_seconds` and
  extends `adapters/llm/retry.py`'s existing `call_with_transport_retry` with jitter and a
  circuit breaker (CLOSED → OPEN after N consecutive failures/a failure-rate threshold → HALF_OPEN
  after a cooldown → CLOSED on a successful probe or back to OPEN on a failed one). While OPEN,
  calls skip the primary and go straight to a configured fallback adapter (e.g. Anthropic primary
  → Ollama secondary). If every adapter in the cascade fails, the caller gets a typed, honest
  degraded result (e.g. the RAG path returns retrieved chunks with a `degraded` status) instead of
  a raw exception.
- Add hard per-call budget caps (`max_request_cost_usd`, `max_input_tokens`,
  `max_output_tokens`) plus a rolling per-user/session/CI-run limit; exceeding a cap raises a new
  typed `BudgetExceededError` *before* the expensive call is made. Add a Redis-backed exact
  response cache for deterministic (temperature-0) calls, keyed by a hash of (normalized prompt +
  model + prompt_version + context_hash + tenant_id), with a `cache_hits` counter surfaced in the
  trace. Reorder each adapter's message-building so the static system prompt and tool descriptions
  come strictly first (no dynamic timestamp/request_id in that prefix) and dynamic context
  (retrieved chunks, conversation history) comes last, so providers' own prompt caching can key off
  the shared prefix.
- Add a `PiiSecretScrubber` applied both `before_llm` (any cloud LLM call) and `before_log`
  (anything written to a trace/log): mask API keys/tokens/private keys and PII (email, phone, card
  numbers) with `[REDACTED_SECRET]`/`[REDACTED_EMAIL]`/etc. Add a direct-prompt-injection input
  guard (length limits, normalization, heuristic hijack-phrase detection) and an output guard that
  scans the model's final answer for leaked system-prompt/secret content before it reaches the
  caller. Both guards must pass at least 3 benign-technical-question cases with no false positive
  (e.g. "how does .gitignore work?" must not trip on "ignore"). Indirect-injection/context
  isolation (`_untrusted_tool_content`, `<retrieved_chunk trust="untrusted">`) and the HITL
  execution guard (`ToolSpec.is_destructive`) already exist (`docs/security/threat-model.md`
  LLM01/LLM06) and are extended/confirmed here, not rebuilt.
- New runtime dependencies: `redis` (redis-py) for the cache, and `opentelemetry-sdk` +
  `opentelemetry-exporter-otlp-proto-http` for tracing — added to `requirements.txt` and to the
  `additional_dependencies` of the `mypy`/`pytest` pre-commit hooks.
- Update `README.md`'s Week 5 roadmap line once the work lands (tracked as a task, not done now).

Out of scope: changing any existing endpoint's request/response contract; persisting trace/cost
data anywhere other than the configured OTel exporter; a UI or dashboard for traces/costs;
multi-tenant auth (no tenant concept exists yet — `tenant_id`/`session_id` are carried as opaque
fields, not newly authenticated); rebuilding indirect-injection isolation or the HITL gate from
scratch (both already ship); evaluating guardrail quality via the eval harness (`evals/`) — that is
`eval-suite`'s concern, not this change's.

## Capabilities

### New Capabilities
- `llm-observability`: per-request span hierarchy (root + retrieval/generation/tool-call children)
  with cost/token accounting, fail-safe export that never blocks or fails the response, content
  redaction before anything is traced/logged, a `TRACE_CONTENT_ENABLED` toggle, and an `X-Trace-Id`
  response header.
- `llm-resilience`: per-call timeout, retry-on-transient-only with backoff and jitter, a circuit
  breaker with CLOSED/OPEN/HALF_OPEN states, a model/provider fallback cascade, and graceful
  degradation (a typed, honest degraded result) when the whole cascade fails.
- `llm-cost-control`: hard per-call and rolling budget caps enforced before the expensive call
  (`BudgetExceededError`), a Redis-backed exact cache for deterministic calls with a surfaced
  hit counter, and a prompt-caching-friendly static-prefix/dynamic-suffix message ordering.
- `llm-guardrails`: PII/secret redaction applied before any cloud LLM call and before any log/trace
  write, a direct-prompt-injection input guard, an output guard against system-prompt/secret
  leakage, and a benign-case false-positive guarantee — built alongside (not replacing) the
  already-shipped indirect-injection isolation and HITL execution guard.

### Modified Capabilities

(none — verified by reading all seven existing specs in full:
`agent-triage`, `bug-ingestion`, `bug-report-retrieval`, `configuration-secrecy`,
`knowledge-retrieval`, `mcp-tool-server`, `ticket-triage`. Every one of them describes an
endpoint's request/response contract, a field constraint, or a stop/HITL/trust-boundary rule that
this change does not touch — the whole point of wrapping ports in infra adapters at the
composition root is that `POST /bug-reports/{id}/triage`, `POST /knowledge/query`,
`POST /bug-reports/{id}/agent-triage`, the MCP server's tool contract, and ingestion/retrieval all
keep behaving exactly as specified. A later change that, say, makes `degraded` RAG status visible
in `POST /knowledge/query`'s response schema would need to revisit `knowledge-retrieval`, but that
is not required for this change's goal and is left out per the "no requirement invented just to
satisfy validation" rule.)

## Impact

- `src/app/adapters/llm/`: new `instrumented.py` (tracing decorator), `resilient.py` (timeout/
  retry/circuit-breaker/fallback decorator), `cache.py` (Redis-backed cache), `budget.py` (budget
  caps), `guardrails.py` (PII/secret scrubber, injection/output guards) — all implementing the
  existing Port Protocols they wrap, per `import-linter`'s "adapters may depend on anything,
  services may not reach adapters" contract.
- `src/app/api/{triage,knowledge,agents}.py`'s `Depends(...)` factory functions: compose the new
  decorator chain around the existing primary/fallback adapters (e.g. `get_agent_llm` yields
  `ResilientLLMAdapter(InstrumentedLLMAdapter(primary, tracer=...), fallback=secondary,
  breaker=...)`). No change to `src/app/services/agent_runner.py` or `src/app/services/triage.py`.
- `src/app/core/config.py`: new settings for budget caps, circuit-breaker thresholds, cache TTL,
  `TRACE_CONTENT_ENABLED`, the OTel exporter endpoint, and the Redis URL (cache use, distinct from
  Dramatiq's broker use of the same Redis instance).
- `docker-compose.yml`'s already-provisioned `redis` service gets a second consumer (the cache);
  no new service.
- `requirements.txt` and `.pre-commit-config.yaml`'s `additional_dependencies`: add `redis`,
  `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http`.
- `docs/security/threat-model.md`: new/updated entries for LLM02 (log/trace redaction), LLM01
  (direct-injection input guard, confirming the existing indirect-injection mitigation still
  stands), LLM06 (confirming the HITL gate is unchanged), and LLM10 (budget caps as a second
  unbounded-consumption mitigation alongside the existing body-size limit).
- `README.md`'s Week 5 roadmap line (tracked as a task).
