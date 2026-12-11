## Summary

Gives the triage port added by `architecture-security` a real implementation: two LLM adapters
(Anthropic, cloud; Ollama, local) behind the same `TriageClassifierPort`, a strict six-field
structured-output contract with one business invariant and a bounded self-correction retry loop,
safe read-only tool calling with hard guardrails, and a synchronous plus a streaming (SSE) endpoint
— all verified against a real paid Anthropic key and a real local Ollama instance, with zero network
access or real credentials required for `make check`/`make test`.

This PR body addresses each of the homework's seven Definition-of-Done criteria explicitly; see
`openspec/changes/llm-api-integration/report.md` for the full evidence log this summarizes.

## Definition of Done

**1. Architecture: the LLM adapter is isolated in `adapters/`, and import-linter fitness functions
stay green.**

Both classifiers live under the new `src/app/adapters/llm/` subpackage
(`anthropic_classifier.py`, `ollama_classifier.py`, plus the shared `retry.py`/`tools.py`/
`source_owners.py`); neither `anthropic` nor `openai` is imported anywhere outside that package
(`grep -rn "^import anthropic\|^import openai\|from anthropic\|from openai" src/app` matches only
those two files). `pyproject.toml`'s `[tool.importlinter]` contracts are **unchanged** from
`architecture-security` — `services depend only on ports` (forbids `app.adapters`/`app.db`/
`app.api`/`fastapi`/`sqlalchemy`/`psycopg`/`alembic` from `app.services`) and `ports has no inward
dependency on the rest of the app` — and both still report `KEPT`/`Passed` with the new adapter
package in place, since it's already covered by the existing `app.services` forbidden-modules
contract. See `report.md` §1, §8.2.

**2. Structured Outputs: a strict Pydantic schema, one business invariant, refusal/max-tokens
handling, and a bounded validation retry.**

`TriageResult` (`src/app/models/triage.py`) is six closed fields (`model_config =
ConfigDict(extra="forbid")`): `severity` (`Severity` enum), `category`, `summary`
(`min_length=1, max_length=280`), `suggested_actions` (`list[str]`, `1..5` items, each
`max_length=200`), `confidence` (`0..1`), `reasoning` (`1..1000` chars). One business invariant
beyond JSON Schema: `severity == critical` requires `confidence >= 0.5`
(`TriageResult._critical_needs_confidence`, raising with that exact message, not a generic Pydantic
error). Both adapters normalize a schema/invariant `ValidationError`, a refusal
(`stop_reason == "refusal"` / `finish_reason == "content_filter"`), and truncation
(`stop_reason == "max_tokens"` / `finish_reason == "length"`) into one shared `StopSignal`
(`src/app/adapters/llm/retry.py`) and retry up to 2 times (3 attempts total,
`MAX_VALIDATION_ATTEMPTS`), feeding the issue back as the next turn before raising
`LLMContractError`. Tests: `tests/test_triage_model.py` (7), `tests/test_triage_structured_output.py`
(3, via the scripted fake), plus the retry-loop cases inside `tests/test_anthropic_classifier.py`
and `tests/test_ollama_classifier.py`. See `report.md` §1, §3, §4, §5.

**3. Tool Calling: two tools, allowlist + argument validation, `max_tool_rounds`, output
truncation, via a shared dispatcher.**

Two read-only tools: `lookup_recent_reports(source, limit=1..10)` (real PostgreSQL via the new
`RecentReportsPort`/`PgRecentReportsRepository`) and `get_source_owner(source)` (a static,
explicitly-documented-as-a-simplification `SOURCE_OWNERS` mapping). Both are dispatched through one
shared `ToolDispatcher.invoke` (`src/app/adapters/llm/tools.py`) used identically by both real
adapters and the test fake: an unknown tool name or invalid arguments (including an out-of-enum
`source`) return a structured `"error: ..."` string rather than raising; successful results are
truncated to `MAX_TOOL_RESULT_CHARS=2000`; a real `StorageUnavailable` propagates unchanged. Each
adapter's own driving loop bounds tool rounds at `MAX_TOOL_ROUNDS=4`. Tests: `tests/test_tools.py`
(8), `tests/test_tool_dispatcher.py` (3), plus the tool-round tests inside both adapter test
modules. See `report.md` §2, §3, §4, §5.

**4. Reliability/UX: timeouts, transient-error retries, mandatory `max_tokens`, and both a sync and
a streaming endpoint.**

`LLM_TIMEOUT_SECONDS` sets the client timeout for both adapters. A second, independent retry axis
(`call_with_transport_retry`, `src/app/adapters/llm/retry.py`) retries 429/5xx/connection errors up
to 2 times with exponential backoff (base 1s), while 400/401/403 fail immediately with no retry,
surfacing as `LLMTransportError`. `LLM_MAX_OUTPUT_TOKENS` (new setting, default 1024) is the
mandatory `max_tokens` ceiling on every call. Both `POST /bug-reports/{report_id}/triage` (sync,
`src/app/api/triage.py`) and `GET /bug-reports/{report_id}/triage/stream` (SSE, `text/event-stream`)
exist, backed by the one real `classify_stream` implementation per adapter (`classify` is a thin
terminal-result wrapper over it). Tests: the transport-retry cases in both adapter test modules, and
`tests/test_triage_api.py` (11) for both endpoints. See `report.md` §3, §4, §6.

**5. Tests/CI: `make check` passes with zero real API key.**

`make check` (ruff, bandit, mypy, pytest, the CRAP gate, import-linter) exits 0. `make test` → **257
passed, 11 deselected** (integration, run separately). `make test-integration` (against the real
`bug-triage-db-1` PostgreSQL container) → **11 passed, 257 deselected**. Every non-integration test
runs against `FakeTriageClassifier` (`tests/fakes.py`) or a mocked `anthropic`/`openai` client — no
real network call, no real `LLM_API_KEY`, no Ollama instance required. See `report.md` §8.2 for the
full hook-by-hook log.

**6. Live confirmation: a real tool call against at least one provider, model/latency/tokens
captured, no secret leaked.**

Done by calling `classify_stream` directly against real adapters (real `LLM_API_KEY`, real
`claude-haiku-4-5`; real local `qwen2.5:7b` via Ollama), with a ticket inviting the model to check
prior history before classifying. **Anthropic made two real tool calls**
(`lookup_recent_reports` then `get_source_owner`) before its final structured answer, and used the
real seeded PostgreSQL rows in its reasoning; model/latency/tokens were captured for all three real
API calls (e.g. the final answer: `claude-haiku-4-5-20251001`, `latency_ms=2960.0`,
`input_tokens=2071`, `output_tokens=275`). **Ollama (`qwen2.5:7b`) did not reliably trigger a tool
call** across 5 attempts with increasingly explicit prompts, reported honestly rather than
fabricated — its one captured run's model/latency/tokens are included too
(`qwen2.5:7b`, `latency_ms=5168.8`, `input_tokens=406`, `output_tokens=90`). All captured
output/log text was grepped for the real key value and confirmed clean (`grep -qF "$LLM_API_KEY"
<capture> → clean`, for all three capture files). Full transcript, metrics tables, and the grep
commands are in `report.md` §8.3.

**7. Security: no real API key ever in Git or logs.**

`Settings.llm_api_key` is `pydantic.SecretStr` with `SettingsConfigDict(hide_input_in_errors=True)`
(`src/app/core/config.py`), the same pattern already established for `database_url`. Both adapters'
`_log_call` logs only `model`/`latency_ms`/`input_tokens`/`output_tokens` — never `ticket_text`,
never anything derived from the key — asserted by a `caplog` test in both
`test_anthropic_classifier.py` and the API-level log test in `tests/test_triage_api.py`. `.env.example`
carries only placeholders (`LLM_API_KEY=sk-ant-REPLACE_ME`); the `Yelp/detect-secrets` baseline
(`.secrets.baseline`) covers the whole tree and passed in the final `make check` run. Deliberately
secret-*looking* test fixtures are each annotated `# pragma: allowlist secret` and reviewed as
non-secret (`tests/test_anthropic_classifier.py:20`, `tests/test_triage_api.py:28-31`,
`src/app/adapters/llm/ollama_classifier.py:66` — Ollama's dummy, unchecked placeholder key). The
task 8.3 live run's own secret-leak grep (criterion 6, above) is a second, direct confirmation on
top of these static controls.

## Test plan

- [x] `make check` passes end to end (ruff, bandit, mypy, pytest, CRAP gate, import-linter).
- [x] `make test` — 257 passed, 11 deselected.
- [x] `make test-integration` against a real PostgreSQL container — 11 passed, 257 deselected.
- [x] Import-linter contracts unchanged and still green with the new `adapters/llm/` package.
- [x] Real-model run against Anthropic (`claude-haiku-4-5`) with two real tool calls, metrics
      captured.
- [x] Real-model run against Ollama (`qwen2.5:7b`); tool-call attempt was honestly unsuccessful
      after 5 tries, metrics for the no-tool-call run captured anyway.
- [x] Secret-leak grep over all captured real-model output — clean on every file.

---

Targets `main` from `feature/llm-api-integration`. Please add `@larchanka` as a reviewer when ready
to open the PR — not opened yet, per this change's own scope (drafted here for the user's
go-ahead).
