# Triage LLM transport failures

## Symptoms

- `POST /bug-reports/{id}/triage` or `GET /bug-reports/{id}/triage/stream` returns `502`.
- Logs show either `LLMTransportError` (the call to the LLM provider itself failed) or
  `LLMContractError` (the provider responded, but never produced a valid `TriageResult` after
  retrying) — both are mapped to `502` by `triage.llm_error_handler`, registered in `src/app/
  main.py` for both exception types.
- Which provider is in play depends on `LLM_PROVIDER` (`anthropic` or `ollama`, `.env.example`):
  `anthropic` calls the real Anthropic Messages API via `LLM_API_KEY`; `ollama` calls a local
  Ollama instance's OpenAI-compatible endpoint via `OLLAMA_BASE_URL`.

## Likely cause

`src/app/adapters/llm/retry.py` implements two independent retry loops; which one is exhausted
tells you what actually went wrong:

1. **Transport retry** (`call_with_transport_retry`, `MAX_TRANSPORT_ATTEMPTS = 3`: one try plus
   two retries with exponential backoff). A `429` (rate limit) or `5xx`/connection error is
   retried; a `401`/`403` (bad or missing credential) is **not** retried — it fails immediately as
   `LLMTransportError`. If transport retries exhaust, `LLMTransportError("transport retries
   exhausted")` is raised. In practice: `401`/`403` almost always means `LLM_API_KEY` is wrong,
   unset, or still the `.env.example` placeholder (`sk-ant-REPLACE_ME`/`sk-REPLACE_ME`-shaped);
   repeated `429`/`5xx` after retries usually means the provider is genuinely rate-limiting or
   degraded, not a config error.
2. **Validation retry** (`MAX_VALIDATION_ATTEMPTS = 3`). The transport call succeeded, but the
   model's response text didn't parse into a valid `TriageResult` (`validate_triage_result`) —
   e.g. malformed JSON, a missing required field, or a business-rule violation like
   `severity=critical` with `confidence < 0.5` (`TriageResult._critical_needs_confidence`). The
   error is fed back to the model for another attempt; if all attempts fail, `LLMContractError` is
   raised. This usually means the model is weak/under-specified for the prompt (more likely with a
   small local Ollama model) rather than a transport/credential problem.

## Diagnosis

1. Check the exception type in the logs first — `LLMTransportError` vs `LLMContractError` — they
   point at completely different fixes.
2. For `LLMTransportError`: check which provider is configured (`echo $LLM_PROVIDER`), then check
   credentials (`anthropic`: `LLM_API_KEY` validity) or reachability (`ollama`: is `ollama serve`
   running and `OLLAMA_BASE_URL` correct — `curl -s http://localhost:11434/api/tags`).
3. For `LLMContractError`: re-run the same report through triage once manually and read the raw
   model output if available in logs/traces — look for which field failed validation. If it's
   consistently the `severity=critical`/low-confidence combination, that's the model
   under-committing on a genuinely ambiguous ticket, not a bug in the validator.
4. Note that neither of these failure types touches Postgres: a `502` here is independent of
   `StorageUnavailable`/`503` — the report itself is already safely stored (triage happens after
   ingestion, on an existing row), only the classification step failed.

## Fix / Mitigation

- Credential issues: fix `LLM_API_KEY`/`LLM_MODEL` (or `OLLAMA_BASE_URL`/`OLLAMA_MODEL`) and retry
  the same `POST /bug-reports/{id}/triage` call — it's safe to retry, triage reads the stored
  report and does not mutate it.
- Provider-side outage (`429`/`5xx` persisting past the retry budget): wait and retry later, or
  switch `LLM_PROVIDER` to the other adapter as a temporary fallback if both are configured.
- Persistent `LLMContractError` on a specific ticket: inspect whether the ticket text is
  unusually ambiguous or adversarial (recall the system prompt and read-only tool-calling
  guardrails this pipeline relies on); this is a model-quality issue to track, not necessarily an
  incident to page on.
