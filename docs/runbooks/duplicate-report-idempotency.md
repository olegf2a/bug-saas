# Duplicate-report / idempotency surprises

## Symptoms

- A client re-sends the same `POST /bug-reports` payload (e.g. a retried webhook from Sentry or
  Jira after a timeout) and gets back `200` with an existing `id`, instead of the `202` it
  expected for a brand-new report — this is correct behavior, but it surprises integrators who
  haven't read the contract.
- Conversely: a client expected a duplicate to be silently ignored ("upserted") but instead got a
  `202` and a second, distinct report — usually because `external_id` was omitted or differed
  between the two calls.
- A request with an unexpected `422` where the body looks superficially fine (field lengths look
  under the documented max, no obvious typo).

## Likely cause

`(source, external_id)` is the only uniqueness key this system enforces
(`uq_bug_reports_source_external_id` in `src/app/db/models.py`; see `src/app/adapters/
pg_repository.py`'s `add`). The ingestion contract (`src/app/services/ingest.py`) is:

- a genuinely new `(source, external_id)` pair is inserted and committed, and the endpoint
  returns `202` with `status=queued`;
- a repeat of the same `(source, external_id)` pair writes nothing new and returns the
  **already-stored** report with `200` instead of `202` — `src/app/api/bug_reports.py`'s
  `create_bug_report` flips `response.status_code = 200` when `ingest()` reports `created=False`.

Two things trip people up:

1. **No `external_id` means no dedup.** `external_id` is optional (`BugReportCreate`); if it's
   omitted, every call with a fresh payload is "new" by definition (there's nothing to match
   against), even if the title/description are identical to a report submitted five seconds ago.
   Dedup is purely a lookup on `(source, external_id)`, not a content/fuzzy match.
2. **A validation `422` is not the same failure as an idempotency surprise, but gets reported as
   one.** Two concrete `422` causes worth checking before assuming the uniqueness logic is at
   fault:
   - **NUL characters.** `BugReportCreate._reject_nul` rejects any `title`/`description`/
     `severity`/`stack_trace`/`external_id` containing `\x00`, because PostgreSQL's `text` type
     cannot store it. A payload copy-pasted from a binary log dump or a stack trace with embedded
     null bytes fails here, not at the database.
   - **Oversized fields.** `title` (max 200), `description` (max 20000), `severity` (max 50),
     `stack_trace` (max 50000), `external_id` (max 255) — any field over its `Field(max_length=...)`
     bound is a `422`, not a silent truncation.

## Fix / Mitigation

- If a producer (Sentry/Jira integration) needs retried webhooks to be safely idempotent, make
  sure it always sends the same stable `external_id` for the same upstream event — that is what
  makes the `(source, external_id)` dedup actually fire.
- If a `422` looks unexplained, check the raw payload for NUL bytes (`grep -c $'\x00'` or
  equivalent) and field lengths before assuming it's a uniqueness-constraint issue — the uniqueness
  constraint never produces a `422`; it only ever produces a `200`-with-existing-id.
- To confirm which case you're in: `202` + new `id` is a genuinely new report; `200` + an `id` you
  recognize from an earlier call is the dedup path working as designed, not a bug.
