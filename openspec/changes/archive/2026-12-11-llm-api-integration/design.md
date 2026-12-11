# Design

## Context

`src/app/ports.py` already has `TriageClassifierPort.classify(ticket_text, metadata) -> TriageResult`
and `TriageResult` in `src/app/models/triage.py` has only `category`, `confidence`, `priority`
(`architecture-security`, scaffolding only, nothing calls it). The existing ingest/retrieval slice
(`api/bug_reports.py` -> `services/{ingest,retrieval}.py` -> `ports.py` <- `adapters/pg_repository.py`
+ `db/`) is the layering this change attaches to, unchanged: `services/` depends only on `ports.py`;
`adapters/` and `db/` implement ports; `api/` is the composition root. Two import-linter `forbidden`
contracts already enforce `app.services` cannot reach `app.adapters`/`app.db`/`app.api`/
`fastapi`/`sqlalchemy`/`psycopg`/`alembic`, and `app.ports` cannot reach the rest of the app; a new
adapter living under `app.adapters.llm` is already inside the forbidden-modules list for `services`,
so no contract edit is needed. `Settings.database_url` is already `SecretStr` with
`hide_input_in_errors=True` (the pattern to repeat for `LLM_API_KEY`). `.env.example` already carries
`LLM_API_KEY`/`LLM_MODEL`/`LLM_TIMEOUT_SECONDS`/`OLLAMA_BASE_URL`/`OLLAMA_MODEL` from this branch's
carried-over change; this design does not touch that file.

One fact worth recording because it overturns an assumption in the assignment text: current Anthropic
API documentation (checked via this project's bundled `claude-api` skill, which is newer than the
"no separate structured-output endpoint" framing the assignment was written against) shows Anthropic
now ships native structured outputs — `output_config.format` / `client.messages.parse()` — and lists
`claude-haiku-4-5` explicitly among the supported models. Forced tool choice (`tool_choice`
`any`/`tool`) is also available on `claude-haiku-4-5` (it is only removed on the Fable/Mythos 5.1
tier) — so the assignment's fallback concern does not apply to the chosen model either way. Decision
1 below picks the structured-output mechanism over the forced-tool-call workaround precisely because
it now exists and is simpler.

## Goals / Non-Goals

**Goals:**
- A real classification call, cloud or local, behind the unchanged two-argument `classify` shape,
  returning a strictly validated six-field result with one enforced business invariant.
- A tool-calling loop with a hard allowlist, per-tool argument validation, a round limit, and output
  truncation — exercised by unit tests with no network and no real credentials.
- One synchronous and one streaming endpoint over the same underlying classification logic.
- Keep `app.services` and `app.ports` free of `anthropic`/`openai` imports; the fitness functions from
  `architecture-security` pass unchanged.

**Non-Goals:**
- Persisting triage results, building a worker, or changing `bug_reports`' schema.
- A real service-ownership model, embeddings, RAG, or auth/rate-limiting on the new endpoints.
- Matching OpenAI's or Anthropic's SDKs feature-for-feature; only what Steps 1-4 require.

## Decisions

**1. Structured-output mechanism: native format, not a forced tool call.** The Anthropic adapter
calls `client.messages.parse(model=..., max_tokens=LLM_MAX_OUTPUT_TOKENS, messages=[...],
output_format=TriageResult)` for the final answer, after any tool-calling rounds finish. The SDK
strips the JSON-Schema keywords Anthropic's structured outputs do not support
(`minLength`/`maxLength`/`minimum`/`maximum`, per the skill's documented limitations) before sending
the schema, then validates the parsed JSON against the *full* `TriageResult` model locally —
`confidence`'s `ge=0,le=1`, `summary`'s `max_length`, and the custom business-invariant validator all
still run, just client-side rather than server-enforced. The Ollama adapter uses the `openai` SDK's
`response_format={"type": "json_schema", "json_schema": {"name": "triage_result", "schema": ...,
"strict": true}}` on `chat.completions.create` (Ollama's OpenAI-compatible endpoint has supported
this shape since its structured-outputs feature shipped) and validates the returned JSON the same way
(`TriageResult.model_validate_json`). **Rejected alternative:** the assignment's own suggested
fallback — a single forced tool call (`tool_choice: {"type": "tool", "name": ...}`) whose
`input_schema` is `TriageResult.model_json_schema()`, parsing `tool_use.input`. Rejected because (a)
it is unnecessary — native structured outputs are documented as supported on `claude-haiku-4-5`
today — and (b) it conflates "ask a question" with "call a tool", which reads oddly next to the two
*real* tools this change adds; keeping classification as structured output and tool use as tool use
keeps the two mechanisms distinct in the adapter code and in logs. **Risk, not rejected:** Ollama's
`qwen2.5:7b` actually honoring `response_format` reliably through the OpenAI-compatible layer is
unverified until the Step 5 manual run; if it does not hold up, the fallback is a plain
instruction-plus-manual-`json.loads` path behind the same `classify`/`classify_stream` contract — an
implementation-time swap, not a port change.

**Amendment (2026-12-11): `client.messages.create`, not `.parse()`, plus the private schema
transform it relies on.** The implemented adapter calls `client.messages.create` directly, not
`client.messages.parse(... output_format=TriageResult)` as this decision originally described —
`.parse()`'s automatic schema validation raises synchronously while building its return value, which
would hide `response.stop_reason` exactly in the refusal/truncation cases Decision 3 needs to
distinguish from a genuinely invalid JSON body; `.create()` lets the adapter inspect `stop_reason`
first. The tradeoff: `.create()` does not get `.parse()`'s automatic schema sanitization for free, so
`_OUTPUT_CONFIG`'s schema was built by passing `TriageResult.model_json_schema()` to
`output_config.format.schema` as-is — which is exactly what the original text above said the SDK would
strip for us. A live-model smoke test against the real Anthropic API found this raw-schema approach
actually breaks every real call: `output_config.format.schema: For 'array' type, property 'maxItems'
is not supported` (from `suggested_actions`' `Field(max_length=5)`, which Pydantic renders as
`maxItems` in `model_json_schema()`). The fix reuses `anthropic.lib._parse._transform.transform_schema`
— a private, underscore-prefixed SDK module, not meant for external reuse — because it is the exact
same transform `.parse()` applies internally, i.e. the SDK's own canonical knowledge of which
JSON-Schema keywords Anthropic's structured-output feature actually supports (for `array` types: keep
`items` recursively transformed and `minItems` only if 0 or 1, always drop `maxItems`; similar
treatment for `minLength`/`maxLength`/`minimum`/`maximum`/`pattern` elsewhere — anything unrecognized
is demoted into the field's `description` as a human-readable hint instead of a hard constraint).
Hand-rolling an equivalent filter instead of reusing the SDK's own transform would silently drift from
Anthropic's real, undocumented-outside-the-SDK accepted-keyword set — which is exactly how this bug
was introduced in the first place, so it is rejected as the alternative here. Accepted risk: `_transform`
is private SDK internals with no public stability guarantee, and `requirements.txt` pins no exact
`anthropic` version, so a routine SDK upgrade could move, rename, or remove it without a deprecation
notice — if that happens, the fix is to re-locate the equivalent helper in the new version (or vendor
the transform logic), not to revert to the raw, unsanitized schema. This loosening is wire-format only:
it does not weaken this app's actual validation, since `validate_triage_result` still runs every
response through the full, unmodified `TriageResult` Pydantic model (real `max_length=5` on
`suggested_actions` included) regardless of what the model saw as a schema hint versus a hard
constraint.

**2. `TriageResult` shape.** Six fields, `model_config = ConfigDict(extra="forbid")`:

```python
class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TriageResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    severity: Severity
    category: TriageCategory  # unchanged enum from HW4
    summary: str = Field(min_length=1, max_length=280)
    suggested_actions: list[Annotated[str, Field(max_length=200)]] = Field(
        min_length=1, max_length=5
    )
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _critical_needs_confidence(self) -> "TriageResult":
        if self.severity is Severity.CRITICAL and self.confidence < 0.5:
            raise ValueError("severity=critical requires confidence >= 0.5")
        return self
```

`priority: Literal[...]` is removed, not kept alongside `severity`. **Rejected alternative:** keep
both — rejected as redundant (both were already a low/medium/high/critical closed set) and confusing
about which one a consumer should read; `severity` is chosen as the surviving name because it matches
the existing `BugReportCreate.severity: str | None` vocabulary the rest of the system already uses,
so a future "is the model's severity assessment consistent with the reporter's?" comparison reads
naturally. The business invariant (`critical` implies `confidence >= 0.5`) is the assignment's second
example option, chosen over "`reasoning` must not restate `category`" because it is mechanically
checkable with a plain comparison — no fuzzy text-similarity heuristic to get wrong or to flake in CI.

**3. Validation-retry loop.** On a `ValidationError` from step 2's schema or the business invariant,
on a refusal-equivalent stop (`stop_reason == "refusal"` for Anthropic; `finish_reason ==
"content_filter"` for the OpenAI-compatible Ollama path), on a truncation-equivalent stop
(`stop_reason == "max_tokens"` / `finish_reason == "length"`), or on invalid JSON: retry up to 2 times
(3 attempts total), feeding the validation error's text (or "response was truncated, be more concise"
/ "response was declined, rephrase without the refused content" for the other two cases) back as the
next user turn. Both adapters normalize these four outcomes into one internal signal
(`_StopSignal: COMPLETE | TRUNCATED | REFUSED | INVALID_JSON`) before the shared retry logic runs, so
the retry loop itself is identical code for both providers. Exhausting retries raises
`LLMContractError` (new, in `src/app/ports.py` alongside `StorageUnavailable`, same precedent: a
port's domain error lives next to the port, never a raw SDK exception). **Rejected alternative:**
raising immediately on the first bad result — rejected because a one-shot LLM call failing a strict
schema is exactly the expected, recoverable case the assignment asks this change to handle.

**4. Transport reliability.** Each adapter wraps the single underlying API call (not the whole
validation-retry loop) with its own bounded-retry helper: catch 429/5xx/connection errors, retry up to
2 times with exponential backoff (base 1s); 400/401/403 (and the SDKs' matching typed exceptions —
`BadRequestError`/`AuthenticationError`/`PermissionDeniedError`) fail immediately, no retry, and
surface as `LLMTransportError` (new, alongside `LLMContractError`). This is a second, independent
retry axis from Decision 3 — a transient network failure during attempt 1 of the validation loop does
not consume a validation-retry attempt. `LLM_TIMEOUT_SECONDS` (existing setting) sets the client
timeout for both adapters. A new setting, `LLM_MAX_OUTPUT_TOKENS` (default `1024`; added to `Settings`
and `.env.example` as an implementation task, not part of this planning change's own diff), is the
mandatory `max_tokens` ceiling on every call — the LLM10 guardrail's output-side half, distinct from
the existing input-side `BodySizeLimitMiddleware`. Logging on every call: `model`, `latency_ms`,
`input_tokens`, `output_tokens` — never `ticket_text`, never the key (`LLM_API_KEY` stays `SecretStr`
with `hide_input_in_errors=True`, same as `database_url`).

**5. Two tools, real schema, narrow new port.** `lookup_recent_reports(source: Source, limit: int =
5)` (`limit` bounded `1..10`) backed by a new Protocol:

```python
class RecentReportsPort(Protocol):
    def list_recent(self, source: Source, limit: int) -> list[BugReportRead]: ...
```

implemented by a new `PgRecentReportsRepository` in `src/app/adapters/pg_recent_reports.py` (sibling
to `pg_repository.py`, not inside it) — a real `SELECT ... WHERE source = :source ORDER BY created_at
DESC LIMIT :limit` against `bug_reports`. **Rejected alternative:** adding `list_recent` to the
existing `ReportRepository` Protocol — rejected per the assignment's own steer and this codebase's
"narrow typed operations" convention: `ReportRepository` is ingest/retrieve-by-id only, and a second,
unrelated query shape does not belong on it. `get_source_owner(source: Source)` is backed by a plain
`dict[Source, str]` in `src/app/adapters/llm/source_owners.py`, explicitly commented as a
simplification standing in for a real ownership model that does not exist in this system. Both tools'
arguments are their own `BaseModel` (`LookupRecentReportsArgs`, `GetSourceOwnerArgs`) using the
existing `Source` enum — which makes "argument validation, even though these are simple enum args"
concrete: an unrecognized `source` string fails Pydantic enum coercion before anything resembling a
query or a dict lookup runs, the same mechanism that already stops injection-shaped input at
`BugReportCreate`'s boundary.

**6. Shared `ToolDispatcher`, not per-adapter tool logic.** A new `src/app/adapters/llm/tools.py`
holds a `ToolDispatcher` taking a `RecentReportsPort` and the static owner mapping, with one method:
`invoke(name: str, raw_args: dict[str, object]) -> str` — returns a truncated (max
`LLM_MAX_TOOL_RESULT_CHARS`, e.g. 2000 chars) result string on success, or a structured error string
(`"error: unknown tool 'x'"` / `"error: invalid arguments: <pydantic error text>"`) on failure; it
never raises for an unknown tool or bad arguments — only a real `StorageUnavailable` from the
underlying port propagates (mapped by the caller to a retryable transport-style failure). Both real
adapters and the test fake call the *same* `ToolDispatcher.invoke`, so the allowlist, argument
validation, and truncation behavior is genuinely shared and genuinely unit-tested, not re-implemented
once per provider and once in a fake standing in for both. **Rejected alternative:** letting each
adapter re-validate tool calls inline against its own provider's `tool_use`/`tool_calls` shape —
rejected because it is exactly the kind of logic that must behave identically regardless of which
provider proposed the call, and duplicating it is how an allowlist gap gets introduced in only one of
the two adapters later.

**7. `max_tool_rounds` ownership.** The round counter lives in each adapter's own driving loop (the
part that decides "ask the model again vs. stop"), not in `ToolDispatcher`, which is stateless per
call. Bound: 4 rounds (within the assignment's 3-5). On reaching the bound with the model still
requesting tools, the adapter stops issuing further tool calls and makes one final structured-output
request instructing the model to answer with what it has. **Rejected alternative:** bounding rounds
inside `ToolDispatcher` — rejected because round-counting is a property of one classification *run*
(one `classify`/`classify_stream` call), while `ToolDispatcher` is deliberately stateless and shared
across runs; giving it a counter would make it per-run state disguised as a shared utility.

**8. `classify_stream` is the one real implementation; `classify` wraps it.**

```python
class TriageEventKind(StrEnum):
    TOOL_START = "tool_start"
    TOOL_RESULT = "tool_result"
    DELTA = "delta"
    DONE = "done"
    ERROR = "error"


class TriageEvent(BaseModel):
    kind: TriageEventKind
    tool_name: str | None = None
    tool_args: dict[str, str | int] | None = None
    tool_result_summary: str | None = None
    delta_text: str | None = None
    result: TriageResult | None = None  # set only when kind is DONE
```

`TriageClassifierPort` gains `classify_stream(self, ticket_text: str, metadata: TicketMetadata) ->
Iterator[TriageEvent]`; `classify` becomes `last_done_event(self.classify_stream(...)).result` (a
default method on the Protocol's companion base, or duplicated one line per adapter — an
implementation detail). A `ValidationError`/exhausted-retry/exhausted-transport-retry case raises
through `classify_stream` as `LLMContractError`/`LLMTransportError` rather than yielding an `ERROR`
event; `ERROR` as an event kind exists only for the *streaming HTTP* layer (Decision 9), not the port.
**Rejected alternative:** two independent methods with separate implementations — rejected because
the assignment's own two-endpoint requirement is explicitly "a streaming-only API is awkward... but
both should exist", which reads as "one real behavior, two ways to consume it", not two behaviors;
duplicating the tool loop and retry logic across `classify` and `classify_stream` is the bug-prone
alternative this avoids. This is also the open design point flagged to the user below.

**9. Endpoints.** `POST /bug-reports/{report_id}/triage` calls `services/triage.py:run_triage`, which
does `repo.get(report_id)` (404 if missing, mirroring `retrieval.py`), builds `ticket_text` as
`title + "\n" + description + ("\n" + stack_trace if present else "")` and `metadata` from the stored
report's trusted fields, calls `classifier.classify(...)`, returns `200` with the `TriageResult` body;
`LLMContractError`/`LLMTransportError` map to `502` (upstream classification dependency failed — the
report itself is untouched and can be retried). `GET /bug-reports/{report_id}/triage/stream` is a
FastAPI `StreamingResponse` (`media_type="text/event-stream"`) relaying `classifier.classify_stream`
as SSE frames (`event: <kind>\ndata: <json>\n\n`); since headers are already sent once streaming
starts, a port exception caught mid-stream is translated into one final `event: error` frame instead
of an HTTP status change — this `ERROR` `TriageEventKind` is the one addition beyond the assignment's
named four (`tool_start`/`tool_result`/`delta`/`done`), needed because SSE has no mid-stream HTTP
status. **Confirmed by the user (2026-12-11):** this fifth event kind is kept.

**10. Provider selection (confirmed by the user, 2026-12-11).** A new setting,
`LLM_PROVIDER: Literal["anthropic", "ollama"] = "anthropic"`, read once by the composition root
(`api/triage.py`'s dependency provider) to decide
which concrete adapter to construct; the `RecentReportsPort` and tool/owner config are wired in
either way since both adapters share the same tool surface. **Rejected alternative:** exposing the
choice as a request-time query parameter — rejected because provider choice is an operational/cost
decision for whoever runs the service, not something an API caller should steer per request, and it
would leak an infrastructure concern into the public contract the spec describes.

**11. Fake design for tests (no network, no real client).** `tests/fakes.py`'s
`FakeTriageClassifier` is reworked to take two independent, orthogonal configuration inputs:
- `outcomes: Sequence[TriageResult | Literal["invalid"]]` — consumed in order by an internal loop
  inside the fake's own `classify_stream`, capped at the same 3-attempt bound as Decision 3; an
  `"invalid"` entry raises a `ValidationError` internally (constructing a `TriageResult` that violates
  the business invariant) which the fake's own loop catches and retries from, exactly mirroring the
  *observable* contract a real adapter provides (`classify` either returns a valid result or raises
  `LLMContractError` after exhaustion) without re-implementing an SDK call. A test wanting "invalid
  then valid" passes `outcomes=["invalid", <valid TriageResult>]` and asserts both the returned value
  and `fake.attempts == 2`.
- `tool_turns: Sequence[ScriptedTurn]` — each turn names zero or more `(tool_name, raw_args)` pairs to
  "propose" before the terminal turn's `outcomes` entry is produced; the fake dispatches every
  proposed call through the *same* `ToolDispatcher` the real adapters use (constructed with a fake
  `RecentReportsPort`, e.g. the existing `InMemoryReportRepository`-style double extended for
  `list_recent`), so "valid tool call accepted" and "unknown tool call rejected without crashing" are
  exercised against real allowlist/validation code, not against fake-specific stand-in logic. A turn
  list longer than `max_tool_rounds` proves the round limit by asserting the fake's loop stops issuing
  further tool calls at the bound and still reaches a terminal event. This answers the assignment's
  own flagged design problem (simulating a stateful, sequential tool loop without a real model) by
  making the *sequencing* fake-scripted while the *mechanics* (allowlist, validation, truncation,
  round-counting shape) are the real, shared code.

## Risks / Trade-offs

- [Native structured outputs on `qwen2.5:7b` via Ollama's OpenAI-compatible endpoint is unverified
  until Step 5] -> documented fallback in Decision 1; the port contract does not change if the
  fallback is needed, only the Ollama adapter's internals.
- [`classify` as a thin wrapper over `classify_stream` means every classification run pays for the
  streaming code path, even the synchronous endpoint] -> accepted: the alternative (duplicated tool
  loop and retry logic in two methods) is a correctness risk this design explicitly trades latency
  overhead to avoid; the overhead is one extra generator-consumption loop in Python, not an extra
  network round trip.
- [The fifth `ERROR` event kind is a deviation from the assignment's named four] -> confirmed by the
  user (2026-12-11) before implementation started; kept as designed.
- [`get_source_owner`'s static mapping will drift from reality the moment `source` ownership
  actually changes] -> accepted and documented in the tool's own description string, per the
  assignment's explicit instruction to be honest about the simplification rather than pretend it is a
  real ownership system.
- [Two new third-party SDKs (`anthropic`, `openai`) both need slopsquatting-style verification before
  `pip install`, per `AGENTS.md`'s security constraints] -> both are large, long-established packages
  (official SDKs, millions of downloads); flagged here so the implementing agent checks and records
  this rather than skipping it because the packages are "obviously real."
- [`LLM_MAX_OUTPUT_TOKENS` and `LLM_PROVIDER` are new settings this proposal did not get to pre-add to
  `.env.example`, unlike the other five LLM variables already carried over] -> an explicit
  implementation task (group 1) adds them; flagged so the gap is not missed.
