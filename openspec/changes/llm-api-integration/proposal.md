# Proposal

## Why

`TriageClassifierPort` (added by `architecture-security`) is a typed seam with nothing behind it:
no production code calls it, `TriageResult` has only three fields, and there is no endpoint through
which a stored report is ever actually classified. Week 3 asks for a real LLM behind that port —
both a cloud model (Anthropic) and a local one (Ollama), a strict structured-output contract with a
business invariant and a self-correction retry loop, safe read-only tool calling with hard
guardrails, and a streaming endpoint — while keeping `make check` green with zero network access
and zero real credentials. This is the first change that gives the triage port a reason to exist.

## What Changes

- Extend `TriageResult` to six fields (`severity`, `category`, `summary`, `suggested_actions`,
  `confidence`, `reasoning`), replacing `priority` with `severity` (the two were redundant; `severity`
  matches the existing `BugReportCreate.severity` vocabulary). Add one business invariant beyond
  JSON Schema: a `critical` severity SHALL carry `confidence >= 0.5`.
- Extend `TriageClassifierPort` with a streaming method (`classify_stream`, yielding `TriageEvent`s);
  `classify` becomes the terminal-result wrapper around it — one real control flow, not two. Add two
  typed domain errors (`LLMContractError`, `LLMTransportError`) and a narrow new read port
  (`RecentReportsPort`) to `src/app/ports.py`.
- Add two adapters under a new `src/app/adapters/llm/` subpackage: `AnthropicTriageClassifier` (the
  official `anthropic` SDK, cloud, `claude-haiku-4-5`) and `OllamaTriageClassifier` (the official
  `openai` SDK pointed at Ollama's OpenAI-compatible endpoint, local, `qwen2.5:7b`). Both use the
  provider's native structured-output mechanism for the final answer (not a forced-tool-call
  workaround — see `design.md` Decision 1) and a shared, SDK-independent `ToolDispatcher` for the two
  read-only tools. Neither `anthropic` nor `openai` types appear outside `adapters/llm/`.
- Add two read-only tools callable by the classifier during a triage run: a stored-report lookup by
  `source` (backed by the new `RecentReportsPort`, implemented against real PostgreSQL) and a static
  source-to-owner lookup (a config mapping, explicitly documented as a simplification). Both validate
  their own arguments; an unregistered tool name is rejected without crashing; rounds and tool-output
  size are bounded.
- Add `POST /bug-reports/{report_id}/triage` (synchronous, returns `TriageResult`) and
  `GET /bug-reports/{report_id}/triage/stream` (`text/event-stream`, progress events) under a new
  `ticket-triage` capability, composed in `src/app/api/triage.py` and `src/app/services/triage.py`.
- Add a provider-selection setting (`LLM_PROVIDER=anthropic|ollama`) and an output-size guardrail
  setting (`LLM_MAX_OUTPUT_TOKENS`) to `Settings`, following the existing `SecretStr` /
  `hide_input_in_errors` pattern for `LLM_API_KEY`. (`.env.example` already carries the other LLM
  variables from this branch's carried-over change; this proposal only adds the two above.)
- Rework `tests/fakes.py`'s `FakeTriageClassifier` into a scriptable fake (sequenced outcomes for the
  validation-retry case, scripted tool turns for the tool-calling case) that drives the same
  `ToolDispatcher` the real adapters use, so allowlist/argument-validation/truncation behavior is
  exercised by unit tests without any network or SDK dependency.
- Add a `ticket-triage` capability spec describing the two endpoints, the structured-output contract,
  the business invariant, and the tool-calling guardrails as observable behavior.

## Capabilities

### New Capabilities
- `ticket-triage`: a stored bug report can be classified into a structured, constrained result by an
  LLM, synchronously or as a streamed progress of tool calls and the final result.

### Modified Capabilities
<!-- None: `bug-ingestion` and `bug-report-retrieval` are unchanged; this change only adds new
     endpoints and extends the as-yet-unused `TriageClassifierPort` contract from
     `architecture-security`, which was not itself spec'd (its spec delta was `configuration-secrecy`,
     an unrelated capability). -->

## Out of Scope

- A real tenant/auth system or rate limiting on the new endpoints (separate, already-deferred work).
- A real service-ownership data model; `get_source_owner` stays a static config mapping, documented
  as a simplification, not a new table or admin UI.
- Embeddings, RAG, vector search, or any cross-report similarity beyond the plain `source` filter in
  `lookup_recent_reports` (Week 3-4 territory beyond this homework).
- Persisting the triage result anywhere (no new column on `bug_reports`, no new table, no worker). The
  result is computed on demand and returned in the response only; a durable "processed" status and
  background triage is `add-report-processing`'s concern, not this change's.
- PII/secret scrubbing of ticket text before it reaches the LLM beyond what already exists (NUL
  rejection, size limits at ingest). `title`/`description`/`stack_trace` are sent to the LLM as the
  untrusted `ticket_text` argument the port already separates from trusted metadata; a dedicated
  redaction pass is a future change if the user wants one.
- A frontend or JS client for the SSE endpoint; this change only defines and tests the server side.
- Re-running mutation testing or the CRAP gate as a dedicated exercise; the existing `make check`
  pipeline (which already includes the CRAP gate from `test-hardening`) covers the new code the same
  way it covers everything else.
- Opening the pull request or assigning a reviewer — drafted as a task, opened only on the user's
  explicit go-ahead, same convention as `architecture-security`.

## Impact

- Code: `src/app/models/triage.py` (extended), `src/app/ports.py` (extended), new
  `src/app/adapters/llm/__init__.py`, `anthropic_classifier.py`, `ollama_classifier.py`, `tools.py`,
  `source_owners.py`; new `src/app/adapters/pg_recent_reports.py`; new `src/app/services/triage.py`;
  new `src/app/api/triage.py` (registered in `main.py`); `src/app/core/config.py` (two new settings).
- Tests: reworked `tests/fakes.py`; new `tests/test_triage_structured_output.py`,
  `tests/test_tool_dispatcher.py`, `tests/test_triage_api.py`; a manual (not `make check`) real-model
  verification captured in this change folder's evidence doc.
- Docs: new spec `openspec/changes/llm-api-integration/specs/ticket-triage/spec.md`; refreshed
  `context/`; `README.md` gets a short "running triage: cloud vs local, testing without a key"
  section.
- Tooling: `requirements.txt` gains `anthropic` and `openai`; both go into the `mypy`/`pytest` hooks'
  `additional_dependencies` per the Workflow rule. No import-linter contract changes — the new
  adapter package is already covered by the existing `app.services` forbidden-modules contract.
