# Threat Model

Track 1 (AI-First Web Service / SaaS Backend); this threat model covers today's deterministic ingest/retrieval surface plus the AI boundary about to open in Week 3.

## OWASP Top 10 for LLMs (2025)

- **LLM10 (Unbounded Consumption)** — already satisfied: `BodySizeLimitMiddleware` rejects bodies over 256 KB with `413` before parsing (`src/app/api/body_limit.py`, `tests/test_body_limit.py`); `BugReportCreate` field limits (title ≤200, description ≤20000, stack_trace ≤50000 chars) also bound any future LLM input.
- **LLM02 (Sensitive Information Disclosure)** — this change's guardrail: `Settings.database_url` is now `pydantic.SecretStr` with `hide_input_in_errors=True` (`src/app/core/config.py`), so the DB credential cannot leak into a validation error or log line (`tests/test_settings_secrets.py`).
- **LLM01 (Prompt Injection, Direct & Indirect)** — preparation only: ticket text (`title`/`description`/`stack_trace`) is untrusted and will feed the Week 3 classifier; `TriageClassifierPort.classify(ticket_text, metadata)` keeps it as a separate argument from trusted metadata, blocking silent merging into one prompt — necessary but not sufficient; no system-prompt defense exists yet.
- **LLM06 (Excessive Agency)** — forward-looking: a future worker will act on `TriageResult`; the port returns a closed enum+scalar with no command/tool-call fields, so the contract grants the classifier no action capability — least-privilege/human-in-the-loop for any future worker is out of scope here.

## Trust boundaries

- Untrusted: client-supplied report fields (`title`, `description`, `stack_trace`, `severity`, `external_id`), unauthenticated today — a separate, already-deferred concern.
- Sensitive: the `bug_reports` table (may incidentally hold secrets/PII, per `openspec/config.yaml`'s no-LLM-without-scrubbing constraint) and the DB credential, the one application secret.
- Output channels: only read-only responses from `GET /health` and `GET /bug-reports/{id}` — no outbound HTTP, email, or second write target exists today.

## Lethal Trifecta analysis

Private-data access = PostgreSQL + the DB credential; untrusted-content processing = ticket text, soon fed to the Week 3 classifier; external output/mutation channel = none beyond the read-only API response today. The mutation vertex is architecturally broken by design: `TriageClassifierPort`'s typed, side-effect-free result means classifying untrusted text cannot, through this port alone, reach an external system or trigger a write; a future change adding a real mutation channel (auto-reply, external ticketing API, second store) must re-examine this claim.
