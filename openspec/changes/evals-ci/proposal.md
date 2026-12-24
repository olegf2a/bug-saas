# Proposal

## Why

Classic unit tests (`make check`) check code correctness with fakes and mocks — deterministic,
and blind to AI output quality, which is probabilistic and depends on prompt, model, and
retrieved data together. Nothing in this repo today measures retrieval recall, tool-selection
correctness, HITL compliance, or answer faithfulness against a fixed standard, so a worse system
prompt, a smaller `top_k`, or a cheaper model swap can silently regress the system with every
check still green. Now that homework 7 has landed a bounded ReAct `AgentRunner` over a custom MCP
server on top of the existing Hybrid RAG (`POST /knowledge/query`), there are two real surfaces
worth measuring, and no harness that does it.

## What Changes

- Add a versioned Golden Dataset (`evals/datasets/golden.jsonl`, 15-20+ cases) covering
  `happy_path`, `edge_case`, `negative_abstain`, and `adversarial` categories, scoped to two
  existing surfaces: the `AgentRunner` agent-triage loop (tool selection accuracy, HITL gate
  compliance, step/token-budget bounds) and `POST /knowledge/query` (Recall@K/MRR, citation
  integrity, `insufficient_evidence` abstain checks).
- Scope Recall@K/MRR cases to the 5 already-committed `docs/runbooks/*.md` files only, matched by
  their stable `document_id` (`runbook:<filename-stem>`), never by `chunk_id` (a random UUID
  regenerated on every re-index). Incident retrieval is exercised qualitatively through
  agent-triage cases but is not Recall@K-scored, since no stable incident fixture exists.
- Add a three-level `EvalRunner` in a new top-level `evals/` directory, a composition-root tool
  exempt from `import-linter`'s "services only depend on ports" contract, the same way
  `scripts/index_knowledge.py` already is:
  - Level 1 (code-based, $0): schema/contract validity, citation integrity, abstain correctness on
    `negative_abstain` cases, and operational bounds (step/token budget respected, no
    secret/system-prompt leakage).
  - Level 2 (domain metrics): Recall@K/MRR for the RAG cases; Tool Selection Accuracy and HITL Gate
    Compliance for the agent-triage cases.
  - Level 3: a binary LLM-as-Judge (`{reasoning, verdict: PASS|FAIL}`, reasoning before verdict)
    for semantic quality (faithfulness/completeness) on cases that need it, calibrated against a
    human-labeled mini-sample (Judge Alignment).
- Add a `JudgePort` (binary structured-output judge) to `src/app/ports.py`, with Anthropic/Ollama
  adapters in `src/app/adapters/llm/` mirroring the existing `AgentLLMPort` /
  `anthropic_agent.py` / `ollama_agent.py` pattern, configured via new `EVAL_JUDGE_PROVIDER` /
  `EVAL_JUDGE_MODEL` env vars that default to `LLM_PROVIDER` / `LLM_MODEL` but are independently
  overridable, so the judge can run on a different model than the system under test to mitigate
  self-enhancement bias.
- Add `evals/baseline.json`, a saved summary report (pass rate, per-category breakdown,
  Recall@K/MRR, tool accuracy, cost/duration) and a `--compare` mode in the runner that exits
  non-zero when a code-based invariant regresses at all, or a probabilistic metric drops below
  `baseline - tolerance` (tolerance default ~0.05, per-metric, tunable).
- Add two CI tiers:
  - The Level 1+2 offline tests (`tests/test_eval_runner.py`, `tests/test_eval_datasets.py`) run
    entirely against fakes/fixtures (no real network, LLM, PostgreSQL, or API key) and are picked
    up automatically by the existing `make check` / `make test` — no new Makefile target.
  - A new, separate GitHub Actions workflow (`.github/workflows/evals.yml`) runs the real,
    budget-capped live eval (`evals/runner.py --live --max-cases N --max-cost-usd X`), triggered
    only by `workflow_dispatch` or a `run-evals` PR label — never on every push, to avoid burning
    API budget on a training project.
- Document judge calibration against a human-labeled sample (10-15 cases) as a one-time manual
  task with a place to record the resulting agreement score; it is not automated.

Out of scope: evaluating the plain single-shot `/bug-reports/{id}/triage` classification endpoint
(it has no retrieval or tool-calling surface for this eval pyramid to measure); Recall@K/MRR
scoring of incident retrieval (no stable incident fixture exists); automating the judge
calibration step itself; and nightly or scheduled live eval runs.

## Capabilities

### New Capabilities
- `eval-suite`: the system can be evaluated against a versioned golden dataset covering the
  `AgentRunner` agent-triage loop and the `POST /knowledge/query` RAG surface, with code-based,
  domain-metric, and calibrated LLM-judge checks, a baseline-vs-tolerance regression gate, and a
  separate budget-capped CI workflow for live runs.

### Modified Capabilities

(none — this change reads through the existing `knowledge-retrieval` and `ticket-triage` ports and
behavior to evaluate them; it does not change what `POST /knowledge/query` or triage are
contractually supposed to do. Confirmed by reading both specs in full: `knowledge-retrieval`'s 7
requirements (grounded answer contract, abstain behavior, citation verification, RRF fusion,
pre-search metadata filtering, idempotent indexing, untrusted-content handling) and
`ticket-triage`'s 9 requirements (triage endpoint contracts, field constraints, confidence
invariant, streaming events, tool allowlist/validation/bounds, no-logging) are all unaffected —
none of them describe an eval harness or a quality gate, and this proposal does not ask any of
them to behave differently.)

## Impact

- New top-level `evals/` directory (dataset, runner, baseline report).
- New `JudgePort` plus two new LLM adapters under `src/app/adapters/llm/`.
- Two new environment variables (`EVAL_JUDGE_PROVIDER`, `EVAL_JUDGE_MODEL`) with sample values in
  `.env.example`.
- New GitHub Actions workflow `.github/workflows/evals.yml`.
- No change to any existing endpoint's request/response contract or runtime behavior — this adds
  an external, offline-first measurement harness around the system; it does not modify the system
  being measured.
