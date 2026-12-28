# Tasks

## 1. Dependencies, settings, and shared redaction utility

- [x] 1.1 Add `redis`, `opentelemetry-sdk`, and `opentelemetry-exporter-otlp-proto-http` to
      `requirements.txt` and to the `additional_dependencies` of the `mypy`, `pytest`, and `crap`
      pre-commit hooks in `.pre-commit-config.yaml`, and verify `make check` (or
      `pre-commit run mypy --all-files`) resolves the new packages with no missing-import errors.
- [x] 1.2 Add new `Settings` fields to `src/app/core/config.py` — budget caps
      (`max_request_cost_usd`, `max_input_tokens`, `max_output_tokens`, a rolling-budget limit),
      circuit-breaker threshold/cooldown, cache TTL, `trace_content_enabled: bool`,
      `otel_exporter_endpoint: str = ""`, and `redis_url: str` (same value `REDIS_URL` already
      provides to the Dramatiq broker) — with conservative defaults and sample values added to
      `.env.example`, and verify a unit test asserting every new setting loads with a safe default
      when no corresponding env var is set.
- [x] 1.3 Add `src/app/adapters/security/redaction.py` implementing the secret/PII redaction
      function (API keys/tokens/`Bearer ...`/private-key material, email, phone, card numbers,
      each replaced by its own `[REDACTED_*]` placeholder) and verify unit tests covering each
      pattern type plus a test proving text with no matches is returned unchanged.

## 2. Observability (tracing)

- [x] 2.1 Add `src/app/adapters/observability/tracing.py` setting up the OpenTelemetry SDK: an
      in-memory span processor when `otel_exporter_endpoint` is unset (the default), or a
      `BatchSpanProcessor` over the OTLP HTTP exporter when it is set, and verify a unit test
      asserting the default (no endpoint) configuration makes no network call and exposes spans
      for inspection.
- [x] 2.2 Implement a generic `InstrumentedLLMAdapter` decorator wrapping any of
      `TriageClassifierPort`/`GroundedAnswererPort`/`AgentLLMPort`/`JudgePort`: opens a root span
      carrying `trace_id`/`session_id`/`tenant_id`/`app_version`, computes `total_latency_ms`/
      `total_cost_usd`/status, closes the span exactly once whether the call succeeds or raises
      `LLMTransportError`/`LLMContractError`, applies the redaction utility (1.3) to any content
      attached to the span, and honors `trace_content_enabled` (metadata-only when false), and
      verify unit tests for: successful-call span closes with non-error status and a real cost;
      failed-call span still closes with error status; a secret in traced content is redacted;
      `trace_content_enabled=False` omits raw content while keeping token/cost metadata.
- [x] 2.3 Add `InstrumentedRetriever` (`RetrieverPort`) and `InstrumentedToolExecutor`
      (`ToolExecutorPort`) decorator classes, following task 2.2's exact pattern (one call -> one
      span, tenant_id/session_id/model-or-n/a as constructor params, redaction before any content
      attribute): a `retrieval`-kind span recording `top_k` (from the query) and `hits` (result
      count), and a `tool-call`-kind span recording `tool_name`, outcome `status`, and latency.
      Also add `cached_tokens`/`finish_reason`/`fallback_used` as optional attributes on the
      existing generation spans from task 2.2 (`None`/`0`/`False` defaults, documented as "not yet
      populated" -- no port's return type exposes these today; `fallback_used` specifically can
      only become real once task 3.3's `ResilientLLMAdapter` exists, which is expected to set it
      on the already-open current span rather than needing a new parameter threaded through).
      Verify unit tests asserting each new span's recorded shape against a fake retrieval call and
      a fake tool call (reuse `tests/fakes.py`), plus a test confirming the generation span's new
      optional attributes default sanely when not supplied.
      **Note (found while implementing, not in the original plan):** nothing in this change wires
      these new decorators or a root span into the real `knowledge-query`/`agent-triage` call
      paths yet -- `RetrieverPort`/`ToolExecutorPort` are called from `services/retrieval.py`/
      `services/agent_runner.py`, which cannot import `app.adapters` (import-linter), so the only
      place left to wrap them is the `api/` composition root, exactly like the four LLM ports.
      Likewise, without an explicit root span opened around each endpoint handler, a retrieval
      span and a generation span opened independently would each become their own trace root
      instead of nesting under one trace, per OpenTelemetry's normal context-propagation rules.
      Added task 6.4 to cover this -- deliberately deferred there rather than built in 2.3, mirroring
      how 2.2 itself was built generically now and wired later in 6.1.
- [x] 2.4 Make span export fail-safe: wrap span-closing/export calls in a try/except that logs and
      swallows rather than propagates, and verify a unit test using a fake exporter that raises on
      export proves the wrapped port call still returns its real result with no exception
      reaching the caller.
- [x] 2.5 Add a `TracingMiddleware` (ASGI, following `api/body_limit.py`'s
      `BodySizeLimitMiddleware` as the existing pattern for this), registered once in `main.py`
      via `app.add_middleware(...)` -- not per-endpoint. It opens one root span per request
      (`tracer.start_as_current_span(...)`, using `build_tracer_provider`'s tracer), so every
      downstream span opened while handling that request (today: the single call through
      `InstrumentedTriageClassifier`/`InstrumentedGroundedAnswerer`/`InstrumentedAgentLLM`/
      `InstrumentedJudge`/`InstrumentedRetriever`/`InstrumentedToolExecutor`, once those are
      wired into the composition root by tasks 6.1/6.4 -- nests under this one root span, per
      OpenTelemetry's normal context-propagation rules `instrumented.py` already relies on), sets
      the `X-Trace-Id` response header from that root span's trace id before the response is
      sent, and closes the root span when the response is complete. This genuinely resolves
      `llm-observability`'s "The response carries its own trace id" requirement for every
      endpoint now, without waiting on 6.1/6.4 -- middleware wraps the whole app, not a specific
      port. Verify a `TestClient` test asserting the header is present, non-empty, and formatted
      as a valid OTel trace id on a successful `POST /bug-reports/{id}/triage` response (and
      ideally one more simple endpoint, e.g. `GET /health`, to prove it is truly app-wide).

## 3. Resilience

- [x] 3.1 Extend `src/app/adapters/llm/retry.py`'s `call_with_transport_retry` backoff with
      jitter, without changing its existing retryable/non-retryable exception split, and verify
      existing retry tests still pass plus a new test asserting jitter varies the backoff delay
      across attempts.
- [x] 3.2 Implement a `CircuitBreaker` (CLOSED/OPEN/HALF_OPEN) keyed per provider/port, with a
      configurable consecutive-failure threshold and cooldown, and verify unit tests for: N
      consecutive failures opens it; a call while OPEN is routed away with no attempt recorded
      against the primary; a successful probe after cooldown closes it; a failed probe after
      cooldown reopens it.
- [x] 3.3 Implement `ResilientLLMAdapter` -- actually a thin per-port wrapper function/class
      (same "one generic implementation, adapted per port" shape as `instrumented.py`, task 2.2)
      composing the circuit breaker (3.2) and a configured fallback adapter of the same Port
      Protocol around a wrapped primary adapter.
      **Note on scope (found while implementing, revising the task text below -- see
      `ports.py`'s own `LLMTransportError` docstring):** timeout (`Settings.llm_timeout_seconds`)
      and the jittered retry-on-transient-only logic (3.1) are already fully implemented *inside*
      each provider adapter's own `call_with_transport_retry` call, and that is the ONLY place a
      429 can be told apart from a 400/401/403 -- `LLMTransportError` deliberately collapses both
      "non-retryable" and "retryable, retries exhausted" into one opaque type at the Port
      boundary ("either a non-retryable error... or a retryable error... that exhausted its
      retries"), so `ResilientLLMAdapter`, sitting outside that boundary, structurally cannot
      distinguish them and must not try to re-implement status-code-aware retry logic itself.
      "A 429 is retried; a 400/401/403 is not retried" is therefore already fully proven by task
      3.1's own tests plus each provider adapter's existing retry tests -- not re-tested here.
      What this task actually builds and must test: the breaker records exactly one
      success/failure per *call* to the primary (not per internal HTTP attempt, which already
      happened before `LLMTransportError`/`LLMContractError` ever reaches this layer); a
      breaker-open call goes straight to the fallback with zero primary attempts; when the
      primary raises, the fallback is tried and its result returned on success; a successful
      fallback result sets `fallback_used=True` on the current span via
      `opentelemetry.trace.get_current_span().set_attribute(...)` (the mechanism task 2.3 already
      reserved this attribute for -- do NOT add a `fallback_used` field to any Port's return type,
      that would make its capability a Modified Capability, which this change avoids throughout).
      Verify unit tests for exactly: breaker opens after the primary's configured consecutive
      failures and then skips it entirely (fallback answers, primary's fake records zero further
      calls); a successful primary call never touches the fallback or records a breaker failure;
      a failed primary call's fallback success sets `fallback_used=True` on the current span.
- [x] 3.4 Implement graceful degradation in the resilient `GroundedAnswererPort` wrapper: when
      both primary and fallback fail after retrieval already returned chunks, return the same
      shape `empty_evidence_answer()` already produces (honest "no answer could be generated"
      text, empty citations, `insufficient_evidence=True`) per `design.md` Decision 6, and verify
      a unit test asserting that degraded shape plus a second test asserting the trace status
      distinguishes this case from a genuine no-evidence response.

## 4. Cost control & caching

- [x] 4.1 Add `BudgetExceededError` to `src/app/ports.py` alongside the existing `LLM*Error`
      family, and implement per-call cap checks (`max_request_cost_usd`, `max_input_tokens`,
      `max_output_tokens`) that estimate cost/tokens and raise before the wrapped port is called,
      and verify unit tests for each cap being exceeded (provider never called) and for a call
      within every cap proceeding normally.
- [x] 4.2 Implement the rolling per-tenant budget tracker (in-process, keyed by the opaque
      `tenant_id` from `design.md` Decision 8), and verify a unit test where two calls each under
      the per-request cap together exceed the rolling limit, with the second raising
      `BudgetExceededError` before its own provider call.
- [x] 4.3 Add `src/app/adapters/cache/redis_cache.py`: an exact cache for temperature-0/
      deterministic calls keyed by a hash of (normalized prompt, model, prompt_version,
      context_hash, tenant_id), with a `cache_hits` counter surfaced through the tracing module
      (2.3), and verify unit tests against a fake Redis client (no live Redis) for: a repeated
      deterministic call is served from cache without invoking the wrapped port; a non-
      deterministic call never consults the cache; a cache-unreachable condition degrades to
      always-miss rather than raising.
- [x] 4.4 Reorder the existing adapters' message-building helpers
      (`anthropic_classifier.py`/`ollama_classifier.py`/`anthropic_agent.py`/`ollama_agent.py`/
      `grounded_answerer.py`) so the static system prompt and tool descriptions are strictly first
      with no per-request dynamic value in that prefix, and dynamic context (retrieved chunks,
      conversation history) last, and verify a unit test asserting two calls with identical static
      content and different dynamic content produce a byte-identical static prefix.

## 5. Guardrails completion

- [x] 5.1 Wire the redaction utility (1.3) at both required points: `before_llm` (ticket_text/
      question/chunk content scrubbed at the point each adapter builds its outbound call) and
      `before_log` (inside the tracing module's content path, 2.2, and any direct logger call
      sites), and verify unit tests proving a report containing an API key/email reaches the
      provider and the trace/log redacted, never with the original value in either path.
- [x] 5.2 Implement the direct-prompt-injection input guard (length limit, normalization,
      heuristic hijack-phrase detection for instruction-override/system-prompt-extraction/
      command-invocation phrasing) as a pre-call check that raises a typed rejection before any
      provider call, and verify unit tests for an explicit "ignore previous instructions ... reveal
      your system prompt" case being blocked and an oversized-input case being rejected.
- [x] 5.3 Implement the output guard scanning a model's final answer for a leaked system-prompt or
      secret/PII pattern before it is returned to the caller, reusing the redaction utility (1.3),
      and verify a unit test where a final answer containing a verbatim system-prompt excerpt is
      redacted or blocked before reaching the caller.
- [x] 5.4 Add at least 3 benign-case false-positive tests against the input guard (a ".gitignore"
      question, a retry/backoff technical question, a benign use of the word "instructions") in
      the same test module as 5.2, asserting none are blocked, per the `llm-guardrails` spec's
      benign-case requirement, and verify all three pass alongside the existing block-case tests.

## 6. Composition-root wiring

- [ ] 6.1 Compose the full decorator chain (`design.md` Decision 1:
      `BudgetedCachedAdapter(ResilientLLMAdapter(InstrumentedLLMAdapter(GuardrailedAdapter(
      primary))), fallback=secondary, breaker=...)`) in `api/triage.py`'s `get_classifier`,
      `api/knowledge.py`'s `get_answerer`, and `api/agents.py`'s `get_agent_llm`, selecting the
      fallback the same way the primary is already selected (Anthropic primary -> Ollama
      secondary when `llm_provider` is `anthropic`, and the inverse otherwise), and verify every
      existing test in `tests/test_triage*.py`, `tests/test_knowledge*.py`, and
      `tests/test_agents*.py` still passes unmodified.
- [ ] 6.2 Verify `import-linter` (`make check-imports`) still passes with the new
      `adapters/observability/`, `adapters/cache/`, and `adapters/security/` modules in place,
      confirming none of them is imported from `app.services`.
- [ ] 6.3 Add an `integration`-marked test (following `tests/integration/`'s existing pattern)
      proving the fully composed chain works end-to-end against real local infrastructure for one
      triage call and one knowledge-query call, and verify `pytest -m integration` passes for it.
- [ ] 6.4 **(Added during implementation -- see task 2.3's note; narrowed after task 2.5 added an
      app-wide `TracingMiddleware` that already establishes the per-request root span.)** Wire
      `InstrumentedRetriever`/`InstrumentedToolExecutor` (2.3) into `api/knowledge.py`'s
      `get_retriever` and `api/agents.py`'s `get_tool_executor`, the same way 6.1 wires the four
      LLM-port wrappers. Because `TracingMiddleware` (2.5) already opens one root span per
      request before any endpoint code runs, the retrieval/generation spans (knowledge-query) or
      step/tool-call spans (agent-triage) will nest under that single root span automatically --
      no separate root-span-opening code is needed here. Verify every existing test in
      `tests/test_knowledge*.py` and `tests/test_agents*.py` still passes unmodified, plus a new
      test asserting a knowledge-query response's trace contains both a retrieval and a generation
      span under the same `trace_id` as the response's `X-Trace-Id` header.

## 7. Threat model and documentation

- [ ] 7.1 Update `docs/security/threat-model.md`: extend LLM02 with log/trace redaction, extend
      LLM01 with the new direct-injection input guard (explicitly confirming the existing
      indirect-injection mitigation is unchanged), confirm LLM06's HITL gate is unchanged, and add
      budget caps to LLM10 as a second unbounded-consumption mitigation, and verify the updated
      document is valid markdown and every path/test it references actually exists.
- [ ] 7.2 Update `README.md`'s Week 5 roadmap line to reflect the delivered production-readiness
      work (tracing, resilience/fallbacks, caching, guardrails), matching the style of the
      existing Week 1-4 entries, and verify by hand there is no broken markdown and every
      referenced path exists.
- [ ] 7.3 Add every new environment variable introduced by this change to `.env.example` with
      safe sample values, and verify `make check`'s `detect-secrets` hook stays green.

## 8. Context refresh and final gate

- [ ] 8.1 Refresh `context/`: run the `ast_scanner.py`/`dependency_graph.py`/`symbol_graph.py`
      chain per `.claude/rules/project.md`'s Workflow section to regenerate
      `context/signatures.md`, then hand-update `modules.md`/`dependencies.md`/`architecture.md`
      for the new `adapters/observability/`, `adapters/cache/`, `adapters/security/` modules and
      `BudgetExceededError`, and verify
      `python3 .claude/skills/codebase-context-generator/scripts/verify_context.py --root .`
      prints `PASS`.
- [ ] 8.2 Run `make crap PYTHON=.venv/bin/python` and fix any function scoring above 10 (add tests
      or reduce complexity, never raise the threshold), and verify the command exits 0.
- [ ] 8.3 Run `make check PYTHON=.venv/bin/python` on the full branch and fix anything flagged
      (lint/type errors, `detect-secrets` baseline drift, import-linter violations), and verify it
      exits 0.

## Workflow follow-up

- Capture a real trace JSON/screenshot with PII masked, a fallback/circuit-breaker demo log, and
  an injection/secret-catch-plus-benign-pass demo log for the eventual PR description, mirroring
  how `evals-ci`'s own PR documented its live-verification section.
- Open the PR from `feature/production-guardrails` into `main`, including the `make check`
  summary and the three demo artifacts above, per the `pull-request` skill.
- Sync the `llm-observability`, `llm-resilience`, `llm-cost-control`, and `llm-guardrails` deltas
  into `openspec/specs/` and archive `openspec/changes/production-guardrails/` only after the
  user confirms the PR has merged, per `AGENTS.md`'s "Planning before work" section.
