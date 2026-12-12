# Modules

## Project structure

```
src/app/main.py          creates the FastAPI app: lifespan (fail-fast config), body-size middleware, exception handlers, routers
src/app/api/             HTTP layer: FastAPI routers, one module per domain (health, bug_reports, triage) plus errors and body_limit
src/app/services/        business logic, independent of HTTP and storage
src/app/models/          Pydantic v2 schemas: API contracts and domain entities
src/app/db/              SQLAlchemy 2.0 declarative base, `bug_reports` ORM table, lazy engine/session factory, Alembic env and migrations
src/app/adapters/        implementations of ports: PostgreSQL repositories (`pg_repository`, `pg_recent_reports`) and, under `adapters/llm/`, the two real LLM triage classifiers plus their shared retry/tool mechanics
src/app/adapters/llm/    `anthropic_classifier`, `ollama_classifier` (both `TriageClassifierPort`), `retry` (shared `StopSignal`/retry helpers), `tools` (`ToolDispatcher`), `source_owners` (static `SOURCE_OWNERS`)
src/app/core/            configuration from environment variables (pydantic-settings); `database_url` is a `SecretStr`
src/app/ports.py         Protocols implemented by adapters: `ReportRepository`, `RecentReportsPort`, `TriageClassifierPort` (classify + classify_stream), now called from production (not just a future seam)
src/app/models/triage.py DTOs for AI triage: `TicketMetadata`, `TriageCategory`, `Severity`, `TriageResult` (6 fields, closed, typed; never free text), `TriageEvent`/`TriageEventKind` for the streaming endpoint
scripts/crap.py          CRAP gate: radon CC + unit-test line coverage per function, fails above 10 (pre-push hook `crap`)
scripts/check_imports.py Architecture boundary gate: runs import-linter contracts from `pyproject.toml` (`make check-imports`, pre-commit hook `import-linter`)
tests/                   pytest tests (FastAPI TestClient + fakes; see the rows below)
alembic.ini              Alembic config at the repo root (`script_location = src/app/db/migrations`; URL comes from `DATABASE_URL`)
requirements.txt         runtime dependencies
requirements-dev.txt     dev dependencies (pytest, httpx2, hypothesis, radon, coverage, pre-commit, import-linter, detect-secrets); also includes `-r requirements.txt`
pyproject.toml           project metadata, pytest and mypy config, `[tool.ruff.lint]` (bandit-equivalent `S` rules, `S101` scoped to `tests/**`), `[tool.importlinter]` contracts
.pre-commit-config.yaml  all linters/checkers (ruff, mypy, pre-commit-hooks, pytest on push, import-linter, detect-secrets)
Makefile                 entry point for install / lint / typecheck / test / test-integration / crap / check / check-imports
Dockerfile               container image for the app (uvicorn on port 8000)
docker-compose.yml       app + PostgreSQL + Redis for local development (project name bug-triage)
.env.example             sample values for .env: Compose credentials, host ports and `DATABASE_URL`; the app does not read `.env` (export `DATABASE_URL` in the shell; Compose uses `.env` only for substitution)
.secrets.baseline        `detect-secrets` baseline (pre-commit hook "Detect secrets")
docs/adr/                Architecture Decision Records, e.g. `0001-architecture-and-ai-boundary.md`
docs/security/           `threat-model.md`
.github/workflows/ci.yml GitHub Actions: job `check` runs `make check`, job `integration` runs the real-PostgreSQL tests (service container); on every pull request and push to main
.github/workflows/docker.yml manual GitHub Actions run: validates Compose and builds the image
.claude/                 Claude Code settings, guardrail hooks, rules (rules/project.md) and skills
.agents/skills/          OpenSpec skills (linked from .claude/skills/)
openspec/                OpenSpec config, specs and change proposals
```

## Modules

| Module | Responsibility |
|---|---|
| `app.api.errors` | `validation_error_handler`: 422 with only `loc`, `msg`, `type` per error (never `input`, `ctx`, `url`) |
| `app.main` | Creates `app` with a `lifespan` that calls `get_settings()` (startup fails with a clear `RuntimeError` if `DATABASE_URL` is unset; no DB connection), adds `BodySizeLimitMiddleware`, registers the `StorageUnavailable` -> 503 and `LLMContractError`/`LLMTransportError` -> 502 handlers, includes routers (`health`, `bug_reports`, `triage`) |
| `app.api.bug_reports` | `router`: `POST /bug-reports` (202 new / 200 duplicate, returns `BugReportAccepted`), `GET /bug-reports/{report_id}` (200 / 404, malformed UUID 422); `get_repository` dependency (session per request, always closed; also reused by `app.api.triage` via its `Repo` type alias); `storage_unavailable_handler` (503, no content) |
| `app.api.triage` | `router`: `POST /bug-reports/{report_id}/triage` (200 `TriageResult` / 404 / 502 via the registered `LLMContractError`/`LLMTransportError` handler), `GET /bug-reports/{report_id}/triage/stream` (`text/event-stream`, 404 before any streaming starts, since `run_triage_stream` checks existence eagerly); `get_classifier` dependency builds a `PgRecentReportsRepository` on its own per-request session and returns `AnthropicTriageClassifier` or `OllamaTriageClassifier` (both wired with `SOURCE_OWNERS`) chosen by `settings.llm_provider`; `llm_error_handler` maps `LLMContractError`/`LLMTransportError` to 502; `_sse_events` relays `TriageEvent`s as `event: <kind>\ndata: <json>\n\n` frames, catching a mid-stream `LLMContractError`/`LLMTransportError` into one final `error` frame instead of letting it propagate (headers are already sent by then) |
| `app.api.body_limit` | `BodySizeLimitMiddleware`: pure ASGI, 413 above 256 KB by Content-Length or by counting streamed bytes, before the body is parsed |
| `app.services.ingest` | `ingest(repo, report)`: `repo.add`, then `repo.commit()` only for a new report; returns `(BugReportRead, created)` |
| `app.services.retrieval` | `get_report(repo, report_id)`: read-only lookup |
| `app.services.triage` | `run_triage(repo, classifier, report_id)`: 404-as-`None`, builds `ticket_text`/`TicketMetadata` from the stored report and calls `classifier.classify`; `run_triage_stream(...)`: same existence check run eagerly (so a caller sees `None` before any streaming starts), then delegates to an inner generator yielding `classifier.classify_stream`'s `TriageEvent`s. Now called from production by `app.api.triage`. |
| `app.api.health` | `router` with `GET /health`, handled by `health()`, returns `HealthResponse` |
| `app.models.health` | `HealthResponse` schema: `status: Literal["ok"]` |
| `app.core.config` | `Settings` (pydantic-settings, required `database_url` from `DATABASE_URL`): `llm_provider` (`Literal["anthropic", "ollama"]`, default `"anthropic"`), `llm_max_output_tokens` (default `1024`), `llm_api_key`/`llm_model`/`llm_timeout_seconds` (all defaulted so a missing LLM credential never blocks startup), `ollama_base_url` (default `"http://localhost:11434/v1"`), `ollama_model` (default `"qwen2.5:7b"`); cached `get_settings()` |
| `app.models.bug_report` | Enums `Kind`, `Source`, `Status`; DTOs `BugReportCreate` (validated ingest body, rejects unknown fields and NUL characters in the five text fields), `BugReportRead` (`occurred_at` and `created_at` are timezone-aware) and `BugReportAccepted` (`id`, `status`) |
| `app.ports` | `ReportRepository` Protocol: `add()` (idempotent on `(source, external_id)`), `get()` and `commit()`; `RecentReportsPort` Protocol: `list_recent(source, limit)`; `TriageClassifierPort` Protocol: `classify(ticket_text, metadata) -> TriageResult` and `classify_stream(...) -> Iterator[TriageEvent]`, called from production by `app.api.triage` via `app.services.triage`; `StorageUnavailable`, `LLMContractError` (validation-retry exhausted) and `LLMTransportError` (transport-retry exhausted) domain exceptions, all message-safe (never report content or a credential) |
| `app.models.triage` | `TicketMetadata` (trusted structured fields: `source`, `kind`, `occurred_at`), `TriageCategory` enum, `TriageResult` (`category`, `confidence` 0..1, `priority`) |
| `app.db.base` | `Base` (SQLAlchemy `DeclarativeBase`) |
| `app.db.models` | `BugReportRow`: ORM table `bug_reports` (strings for kind/source/status, TIMESTAMPTZ timestamps, unique `(source, external_id)`, index on `created_at`); not imported outside `db/` and `adapters/` (except `tests/test_pg_repository.py`) |
| `app.db.session` | `get_engine()` and `get_session_factory()`: created lazily and cached, so importing needs no `DATABASE_URL` |
| `app.db.migrations` | Alembic `env.py` (offline and online, URL from settings) and `versions/0001_create_bug_reports.py` |
| `app.adapters.pg_repository` | `PgReportRepository(session)`: `ReportRepository` on PostgreSQL; `add()` uses `INSERT ... ON CONFLICT (source, external_id) DO NOTHING RETURNING`, then selects the existing row; `commit()` commits the session; connectivity errors (`OperationalError`, `InterfaceError`, `InternalError`) become `StorageUnavailable`, other DB errors propagate; exposes `_guarded`/`_to_read` helpers reused by `pg_recent_reports` |
| `app.adapters.pg_recent_reports` | `PgRecentReportsRepository(session)`: `RecentReportsPort` on PostgreSQL; `list_recent(source, limit)` selects by `source`, ordered `created_at` desc, via the same `_guarded` helper as `PgReportRepository` |
| `app.adapters.llm.anthropic_classifier` | `AnthropicTriageClassifier`: `TriageClassifierPort` on the real Anthropic Messages API (`client.messages.create`, not `.parse()`, so `response.stop_reason` can be inspected before JSON parsing); native structured output via `output_config.format`, built from `TriageResult.model_json_schema()` and sanitized through the `anthropic` SDK's own private `transform_schema` helper (strips keywords like `maxItems` that Anthropic's structured outputs reject); tool calls dispatched through the shared `ToolDispatcher`, capped at `MAX_TOOL_ROUNDS`; never logs `ticket_text` or the API key |
| `app.adapters.llm.ollama_classifier` | `OllamaTriageClassifier`: `TriageClassifierPort` via the `openai` SDK's `chat.completions.create` pointed at `OLLAMA_BASE_URL`; same structured-output/validation-retry/transport-retry/tool-dispatch mechanics as the Anthropic adapter, reused unchanged from `app.adapters.llm.retry`, against the OpenAI-compatible request/response shape (`response_format={"type": "json_schema", ...}`, `finish_reason`) |
| `app.adapters.llm.retry` | Shared, provider-agnostic mechanics reused by both classifiers: `StopSignal` enum (`COMPLETE`/`TRUNCATED`/`REFUSED`/`INVALID_JSON`), `call_with_transport_retry` (exponential backoff, `MAX_TRANSPORT_ATTEMPTS`), `validate_triage_result` (parses/validates a `TriageResult`), `coerce_tool_args`, `summarize` |
| `app.adapters.llm.tools` | `ToolDispatcher.invoke(name, raw_args)`: the one place that validates tool-call arguments (`LookupRecentReportsArgs`, `GetSourceOwnerArgs`), calls `RecentReportsPort`/`SOURCE_OWNERS`, and formats/truncates results (`MAX_TOOL_RESULT_CHARS`); unknown tool names and invalid arguments return an error string instead of raising, so the adapter loop can feed them back to the model; a `StorageUnavailable` from the port propagates unchanged |
| `app.adapters.llm.source_owners` | `SOURCE_OWNERS: dict[Source, str]`, a static mapping standing in for a real service-ownership model, so the `get_source_owner` tool has something plausible to return |
| `tests/test_health.py` | Test for `GET /health` |
| `tests/fakes.py` | `InMemoryReportRepository`, fake of `ReportRepository` (`calls` records `add`/`commit` order) now also satisfying `RecentReportsPort` via `list_recent(source, limit)` (filters by source, sorts by `created_at` desc); `FakeTriageClassifier`, scriptable fake of `TriageClassifierPort` per `openspec/changes/llm-api-integration/design.md` Decision 11 — takes `outcomes` (`TriageResult` or `"invalid"`, consumed by `classify_stream`'s own validation-retry loop capped at `MAX_VALIDATION_ATTEMPTS`, raising `LLMContractError` on exhaustion; `self.attempts` counts entries consumed) and `tool_turns` (`ScriptedTurn` rounds of `(tool_name, raw_args)` pairs dispatched through a real `ToolDispatcher`, capped at `MAX_TOOL_ROUNDS`) |
| `tests/test_triage_structured_output.py` | `FakeTriageClassifier` success, invalid-then-valid retry (`fake.attempts == 2`), and exhaustion (`LLMContractError`) via scripted `outcomes` |
| `tests/test_tool_dispatcher.py` | Tool-calling sequencing through `FakeTriageClassifier`'s `tool_turns`, against the real `ToolDispatcher`: valid call reaches a terminal `DONE`, unknown tool name yields a structured `TOOL_RESULT` error without crashing, turns beyond `MAX_TOOL_ROUNDS` stop dispatching further rounds |
| `tests/test_triage_api.py` | `TestClient` coverage of `app.api.triage`'s two endpoints via `app.dependency_overrides[get_classifier]` and `FakeTriageClassifier`: 200 with all six result fields, 404 for a missing report (both for the sync and the streaming endpoint, including before any SSE body is sent), 502 on exhausted attempts with nothing new stored, SSE frame ordering for no-tool/one-tool/unregistered-tool/invalid-argument/round-limit-exceeded runs, a stream ending in an `error` frame instead of `done` when classification cannot complete, and a `caplog` check that no report text or credential reaches the logs |
| `tests/test_triage_model.py` | `TriageResult`/`TriageEvent` validation: all 6 `TriageResult` fields, the `severity=critical` requires `confidence>=0.5` invariant (accepted and rejected cases), `extra="forbid"`, and each `TriageEventKind` |
| `tests/test_triage_service.py` | `run_triage`/`run_triage_stream` against `InMemoryReportRepository` and `FakeTriageClassifier`: found report returns the classifier's result, missing report is `None` (and, for the stream, `None` returned before any event is yielded) |
| `tests/test_ports.py` | `RecentReportsPort`/`TriageClassifierPort` Protocol conformance, and `LLMContractError`/`LLMTransportError` are plain, message-safe exceptions alongside `StorageUnavailable` |
| `tests/test_anthropic_classifier.py` | `AnthropicTriageClassifier` against a mocked `anthropic` client (no real network): no-tool success, one and two tool-call rounds, the `MAX_TOOL_ROUNDS` cutoff, transport retry/exhaustion for rate-limit and connection errors vs. immediate failure on 401/404, and validation-retry recovery from truncation, refusal and invalid JSON |
| `tests/test_ollama_classifier.py` | Same scenario coverage as `test_anthropic_classifier.py`, against a mocked `openai` client's `chat.completions.create` (`finish_reason`-based signals instead of `stop_reason`) |
| `tests/test_tools.py`, `tests/test_tool_dispatcher.py` | `ToolDispatcher.invoke`: valid `lookup_recent_reports`/`get_source_owner` calls, invalid arguments and an unknown tool name return an error string rather than raising, truncation at `MAX_TOOL_RESULT_CHARS`, and a `StorageUnavailable` from `RecentReportsPort` propagating unchanged; `test_tool_dispatcher.py` additionally drives this through `FakeTriageClassifier`'s scripted `tool_turns` |
| `tests/test_source_owners.py` | Every `Source` has a non-empty entry in `SOURCE_OWNERS` |
| `tests/test_pg_recent_reports.py` | `PgRecentReportsRepository.list_recent` against a stub `Session` (statement shape, row mapping, no SQL text); connectivity errors become `StorageUnavailable` |
| `tests/integration/test_pg_recent_reports.py` | `integration`-marked: `list_recent` on real PostgreSQL, filtering by source and ordering by `created_at` desc, against inserted `BugReportRow`s |
| `tests/test_settings_secrets.py` | Negative test for the settings secret-hygiene guardrail: `database_url` never appears in a validation error, `repr()`, `str()` or log line |
| `tests/test_bug_reports_api.py`, `tests/test_services.py`, `tests/test_pg_storage_errors.py` | Endpoint scenarios (TestClient + fake via `dependency_overrides`), service tests, and error translation in the Pg adapter |
| `tests/test_db_models.py`, `tests/test_pg_repository.py` | ORM metadata checks and repository results (type and fields, no SQL text) against a stub `Session` (no database) |
| `tests/test_get_repository.py` | `get_repository`: yields a `PgReportRepository` on the session and closes it after use, on `close()` and on a thrown error |
| `tests/conftest.py`, `tests/strategies.py`, `tests/test_properties.py` | Hypothesis profiles and strategies (valid `BugReportCreate` with arbitrary Unicode, NUL optional); unit properties on the in-memory fake and the API: JSON and ingest/get roundtrip, ingest idempotence, `f(f(x)) == f(x)` over POST then GET, field bounds 0..10^6 (accepted unchanged or `ValidationError`; API never 5xx, no echoed input) |
| `tests/test_nul_regression.py` | Pinned regression for the NUL gap found by Hypothesis (`description="\x00"`): each text field gives 422, nothing stored, no echoed input |
| `tests/test_body_limit.py` | `BodySizeLimitMiddleware` driven directly over ASGI: declared length at and over the limit, rejection before the app runs, unparsable length, streamed bytes, 413 response shape, default 256 KiB limit, non-HTTP pass-through |
| `tests/integration/test_properties_pg.py` | Roundtrip and `f(f(x)) == f(x)` properties on real PostgreSQL; the NUL-allowed variant expects 422 and nothing stored for a NUL, the roundtrip otherwise |
| `tests/integration/conftest.py`, `tests/integration/test_postgres.py` | `integration`-marked tests on real PostgreSQL in a temporary schema: POST/GET round trip, idempotency, concurrent duplicates, migration objects, NUL-in-title gap (500) |
| `tests/test_errors_and_lifespan.py` | 422 does not echo input; lifespan fails/succeeds depending on `DATABASE_URL` |
| `tests/test_config.py`, `tests/test_bug_report_models.py`, `tests/test_fakes.py` | Tests for settings, DTO limits and the fake repository |
