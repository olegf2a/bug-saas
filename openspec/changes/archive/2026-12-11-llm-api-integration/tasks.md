# Tasks

Work stays on branch `feature/llm-api-integration`. Tests and docs land in the same group as the
code they cover; `make check` must pass at the end of every group. Do not edit `.env`/`.env.example`
beyond the two new settings named in group 1 — the five LLM variables already there from this
branch's carried-over change are not to be redone.

## 1. Settings, domain model, ports (Step 1-2 scaffolding)

- [x] 1.1 Before adding `anthropic`/`openai` to `requirements.txt`, check both packages exist on
  PyPI under those names, are the official SDKs, and have real long-standing adoption (per
  `AGENTS.md`'s anti-slopsquatting rule); record the check. Add both to `requirements.txt` and to
  `additional_dependencies` of the `mypy` and `pytest` pre-commit hooks. Verify: `make check` passes
  with the new dependencies installed.
- [x] 1.2 Add `llm_provider: Literal["anthropic", "ollama"]` (default `"anthropic"`) and
  `llm_max_output_tokens: int` (default `1024`) to `Settings` in `src/app/core/config.py`; add both
  to `.env.example` with safe placeholder/default values, alongside (not replacing) the five existing
  LLM variables. Verify: a unit test that both settings load with their defaults and from env
  overrides; `mypy --strict` passes.
- [x] 1.3 Rewrite `src/app/models/triage.py`'s `TriageResult` to the six-field shape from `design.md`
  Decision 2 (`Severity` enum replacing `priority`, `summary`, `suggested_actions`, `reasoning`, the
  `critical`-confidence business-invariant validator); add `TriageEventKind` and `TriageEvent`
  (Decision 8, including the `error` kind from Decision 9). Verify: unit tests constructing a valid
  `TriageResult`, one violating each field limit (rejected), and one violating the business
  invariant (rejected with a message naming the invariant, not just a generic Pydantic error).
- [x] 1.4 Extend `src/app/ports.py`: add `classify_stream` to `TriageClassifierPort`; add
  `RecentReportsPort` (Decision 5); add `LLMContractError` and `LLMTransportError` alongside
  `StorageUnavailable`. Verify: `mypy --strict` passes; `grep -n 'import' src/app/ports.py` shows no
  `anthropic`/`openai`/FastAPI/SQLAlchemy import.

## 2. Shared tool infrastructure (Step 3, mechanics)

- [x] 2.1 Add `src/app/adapters/pg_recent_reports.py`: `PgRecentReportsRepository.list_recent(source,
  limit)` implementing `RecentReportsPort` against real PostgreSQL (`SELECT ... WHERE source = ...
  ORDER BY created_at DESC LIMIT ...`). Verify: a unit test with a stubbed session, and an
  integration test (`make test-integration`) against real PostgreSQL returning reports in the
  expected order and respecting `limit`.
- [x] 2.2 Add `src/app/adapters/llm/source_owners.py`: a static `dict[Source, str]` with a module
  docstring stating explicitly this is a simplification standing in for a real ownership model.
  Verify: a unit test that every `Source` value has an entry (no `KeyError` at lookup time for any
  known source).
- [x] 2.3 Add `src/app/adapters/llm/tools.py`: `LookupRecentReportsArgs`, `GetSourceOwnerArgs`
  (Pydantic argument schemas), and `ToolDispatcher.invoke(name, raw_args) -> str` (Decision 6):
  truncates successful results to a fixed max length, returns a structured (never raised) error
  string for an unknown tool name or invalid arguments, and propagates `StorageUnavailable` from the
  underlying port unchanged. Verify: unit tests for a valid call to each tool, an unknown tool name,
  invalid arguments (including a `source` value outside the enum), and a result longer than the
  truncation limit actually being truncated.

## 3. Anthropic adapter (Step 1-3, cloud half)

- [x] 3.1 Add `src/app/adapters/llm/anthropic_classifier.py`: `AnthropicTriageClassifier`
  constructed with `LLM_API_KEY` (`.get_secret_value()`), `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`,
  `LLM_MAX_OUTPUT_TOKENS`, a `RecentReportsPort`, and the owner mapping. Implements
  `classify_stream` only; `classify` delegates per Decision 8. Uses `client.messages.parse(...,
  output_format=TriageResult)` for the final answer and real tool-use rounds (bounded by
  `max_tool_rounds=4`, dispatched through `ToolDispatcher`) beforehand. Verify: `mypy --strict`
  passes; no test in this group makes a real network call (mock the `anthropic` client).
- [x] 3.2 Implement transport retry (Decision 4): bounded retries with backoff for
  429/5xx/connection errors via the SDK's typed exceptions, immediate failure for
  400/401/403, raising `LLMTransportError` on exhaustion. Verify: unit tests with a mocked client
  that fails transiently then succeeds (retry proven), and one that fails with a 401 and asserts no
  retry occurred (call count == 1).
- [x] 3.3 Implement the validation-retry loop (Decision 3): on a schema/invariant `ValidationError`,
  a `stop_reason == "refusal"`, or `stop_reason == "max_tokens"`, feed the issue back and retry up to
  2 times before raising `LLMContractError`. Verify: unit tests (mocked client) for each of the three
  triggering conditions reaching a successful second attempt, and one exhausting all attempts and
  raising `LLMContractError`.
- [x] 3.4 Implement logging (Decision 4): `model`, `latency_ms`, `input_tokens`, `output_tokens` on
  every attempt; never the ticket text or the API key. Verify: a test using `caplog` asserting the
  logged fields are present and a known fake ticket-text substring and a known fake key substring are
  both absent from the captured log text.

## 4. Ollama adapter (Step 1-3, local half)

- [x] 4.1 Add `src/app/adapters/llm/ollama_classifier.py`: `OllamaTriageClassifier`, same
  `classify_stream`/`classify` shape as the Anthropic adapter, constructed with `OLLAMA_BASE_URL`,
  `OLLAMA_MODEL`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_OUTPUT_TOKENS`, the same `RecentReportsPort` and
  owner mapping, using the `openai` SDK's `client.chat.completions.create` pointed at
  `OLLAMA_BASE_URL`. Verify: `mypy --strict` passes; mocked-client unit tests only, no real Ollama
  call.
- [x] 4.2 Implement the same transport-retry, validation-retry (mapping `finish_reason ==
  "content_filter"` to the refusal-equivalent path and `"length"` to the truncation-equivalent path,
  per Decision 3), tool-calling (same `ToolDispatcher`, same round bound), and logging behavior as
  group 3, reusing any shared helper extracted while writing group 3 rather than copy-pasting adapter
  bodies verbatim. Verify: the same four categories of unit test as 3.2-3.4, adapted to the
  OpenAI-compatible response shape; `mypy --strict` and `make check` pass.

## 5. Scriptable fake + its own tests (Step 5, no network/no key)

- [x] 5.1 Rework `FakeTriageClassifier` in `tests/fakes.py` per `design.md` Decision 11:
  `outcomes` sequence (including an `"invalid"` entry that forces an internal retry) and `tool_turns`
  sequence, both consumed by the fake's own `classify_stream`, dispatching every scripted tool call
  through a real `ToolDispatcher` built on an in-memory `RecentReportsPort` double. Verify: `mypy
  --strict` accepts it as satisfying `TriageClassifierPort`.
- [x] 5.2 Add `tests/test_triage_structured_output.py`: (a) a successful classification via the fake
  with one scripted valid outcome; (b) a validation-retry test (`outcomes=["invalid", <valid>]`)
  asserting the final result is the valid one and `fake.attempts == 2`. Verify: `pytest
  tests/test_triage_structured_output.py` passes.
- [x] 5.3 Add `tests/test_tool_dispatcher.py` and a tool-calling suite using the fake's
  `tool_turns`: a valid tool call is accepted and its result reaches the terminal event; an unknown
  tool name in a scripted turn is rejected (the dispatcher's structured error, not a crash) and the
  run still completes; a turn list longer than `max_tool_rounds` proves the round limit stops further
  calls and still reaches a terminal event. Verify: `pytest tests/test_tool_dispatcher.py` passes.

## 6. Endpoints and service layer (Step 3-4)

- [x] 6.1 Add `src/app/services/triage.py`: `run_triage(repo, classifier, report_id) -> TriageResult`
  (404-as-`None` pattern from `retrieval.py`; builds `ticket_text`/`metadata` per `design.md`
  Decision 9) and a streaming counterpart yielding `TriageEvent`s. Verify: unit tests with the fake
  for found/not-found and for a successful stream ending in a `done` event.
- [x] 6.2 Add `src/app/api/triage.py`: `POST /bug-reports/{report_id}/triage` (`200`/`404`/`502`) and
  `GET /bug-reports/{report_id}/triage/stream` (`text/event-stream`, `404` before streaming starts,
  a final `error` event on failure mid-stream); a dependency provider choosing
  `AnthropicTriageClassifier`/`OllamaTriageClassifier` by `LLM_PROVIDER`, wired with
  `PgRecentReportsRepository` and the owner mapping; register the router in `main.py`. Verify:
  `TestClient` tests (using the fake, overriding the dependency) for every scenario in
  `specs/ticket-triage/spec.md`; a log-content test confirming no report text or credential appears.
- [x] 6.3 Confirm `.env.example`'s LLM variables are all placeholders (no real key committed) and
  that the two new settings from task 1.2 are present. Verify: manual read-through; noted in the
  evidence doc (group 8).

## 7. Documentation

- [x] 7.1 Add a `README.md` section: running triage against the cloud adapter vs. Ollama
  (`LLM_PROVIDER`), and that `make check`/`make test` run with zero real API key or Ollama instance
  (everything in groups 1-6 is fake-backed). Verify: the commands in the new section actually work as
  written.

## 8. Context refresh, verification, evidence

- [x] 8.1 Refresh `context/` (`signatures.md` regenerated, `modules.md`/`dependencies.md`/
  `architecture.md`/`conventions.md` updated by hand for the new router, services, ports, and
  adapters) per the `codebase-context-generator` post-change procedure. Verify:
  `python3 $S/verify_context.py --root .` prints `PASS`.
- [x] 8.2 Run `make check` (full hook chain, confirming the existing import-linter contracts still
  pass unchanged — no `anthropic`/`openai` import outside `app.adapters.llm`) and
  `make test-integration`. Verify: both pass.
- [x] 8.3 Manual real-model verification (not part of `make check`): run one real triage request
  against the Anthropic adapter (`claude-haiku-4-5`) and one against Ollama (`qwen2.5:7b`), each
  including at least one real tool call, and capture `model`, `latency_ms`, `input_tokens`,
  `output_tokens` for both in this change folder's evidence doc, with no secret value in the capture.
  Verify: the evidence doc's claims are each backed by a command/output; `grep` the capture for the
  real key value confirms it is absent.
- [x] 8.4 Draft the pull request description (do not run `gh pr create`): the structured-output and
  business-invariant decisions, the tool-calling guardrails, the two endpoints, the `make check` /
  test-count summary, and the real-model evidence from 8.3 — ready for the user's go-ahead to open
  the PR. Verify: covers all seven Definition-of-Done criteria from the homework.
