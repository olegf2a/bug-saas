# Design

## Context

See `proposal.md` for the Why and What Changes. This document covers how the eval harness is
laid out, how its runner is wired, and how the regression gate works.

Relevant existing conventions this design mirrors rather than reinvents: `src/app/ports.py`'s
Protocol-based ports (one `*Port` per capability, docstrings stating exactly what is raised and
why); the `AgentLLMPort` adapter pair `src/app/adapters/llm/anthropic_agent.py` /
`ollama_agent.py` (shared transport-retry machinery, provider chosen by a settings field);
`scripts/index_knowledge.py`'s composition-root-script convention (imports SQLAlchemy/adapters
directly, explicitly exempt from import-linter's `app.services`-only-ports contract, documented
in its own module docstring); `src/app/services/agent_runner.py`'s token-budget
graceful-degradation pattern (stop early, report partial results, never crash); and
`tests/fakes.py`'s scripted-double style (`FakeAgentLLM`, `FakeRetriever`,
`FakeGroundedAnswerer`, `FakeToolExecutor`, `InMemoryReportRepository`).

## Goals / Non-Goals

**Goals:**
- Define the `evals/` layout, the new `JudgePort` + adapters, and the runner's fake/live backend
  split precisely enough to start implementation without further design decisions.
- Specify the regression gate's exact semantics (what is zero-tolerance vs tolerance-banded, exit
  codes, cost capping) so `tasks.md` can be written against a fixed contract.

**Non-Goals:**
- Multi-trial (`pass^k`) statistical evaluation — single-trial per case only (see Risks).
- Automating judge calibration itself — it stays a documented manual task.
- Scoring incident retrieval with Recall@K/MRR — already excluded in `proposal.md`.
- Any change to `POST /knowledge/query`'s or triage's existing request/response contracts or
  runtime behavior — this harness only reads through existing ports to measure them.

## Decisions

### 1. `evals/` as a new top-level directory, parallel to `scripts/`, not under `src/app/`

The eval harness — dataset, runner, graders, baseline report — lives in a new top-level `evals/`
directory, the same tier as `scripts/`, not inside `src/app/`.

**Alternative considered:** put the runner under `src/app/evals/` as a real application module.
**Rejected:** it is not part of the running service (nothing in `src/app/` imports or depends on
it), and putting it there would need its own import-linter carve-out instead of reusing the
exemption `scripts/` already has for exactly this kind of composition-root tool. `evals/` gets
the same treatment as `scripts/index_knowledge.py`: free to import SQLAlchemy and adapters
directly, documented in its own module docstrings, not bound by "services depend only on ports."

Layout:

```
evals/
  datasets/golden.jsonl        # one JSON object per line: id, category, surface, input, expected
  baseline.json                 # saved report: pass_rate, per-category breakdown, recall@k/mrr,
                                 # tool accuracy, hitl compliance rate, cost, duration
  schema.py                     # EvalCase/EvalExpectation/EvalResult/EvalReport (Pydantic v2)
  seed.py                       # idempotent helper: seed a "golden" bug report for an
                                 # agent-surface case via the real ReportRepository.add
  runner.py                     # CLI entrypoint: load dataset -> run Level 1/2/3 -> print+save
                                 # report -> optional --compare baseline.json -> exit code
  graders/
    code_based.py               # Level 1
    domain.py                   # Level 2
    judge.py                    # Level 3

src/app/ports.py                 # + JudgePort(Protocol)
src/app/models/judge.py          # JudgeVerdict
src/app/adapters/llm/anthropic_judge.py   # AnthropicJudgeLLM
src/app/adapters/llm/ollama_judge.py       # OllamaJudgeLLM
```

### 2. `evals/schema.py` holds the harness's own data models, not `src/app/models/`

`EvalCase`, `EvalExpectation`, `EvalResult`, `EvalReport` are Pydantic v2 models defined in
`evals/schema.py`, not in `src/app/models/`.

**Alternative considered:** put them in `src/app/models/eval.py`, alongside `agent.py`,
`knowledge.py`, `triage.py`. **Rejected:** they are the harness's own data contract (what a
golden-dataset line and a scored run look like), not part of the running service's domain —
nothing in `src/app/` constructs or consumes them. This mirrors how `scripts/index_knowledge.py`
already keeps its own helper types/functions local to the script rather than growing
`src/app/models/` for a composition-root concern.

`JudgeVerdict` is the one exception: it lives in `src/app/models/judge.py` because it is the
return type of `JudgePort`, a real port in `src/app/ports.py` — ports and their result types
belong together with the other `*Port` result models (`AgentStep`, `GroundedAnswer`, etc.),
unlike the eval harness's own case/report bookkeeping types.

### 3. `JudgePort`: binary structured-output judge, mirroring `AgentLLMPort`'s pattern

```python
class JudgePort(Protocol):
    def judge(
        self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]
    ) -> JudgeVerdict:
        """..."""
        ...
```

`JudgeVerdict` is `{reasoning: str, verdict: Literal["PASS", "FAIL"]}`, with `reasoning` declared
first so the model writes its reasoning before committing to a verdict — the same
reasoning-before-answer ordering `TriageResult` already uses for `reasoning`/`confidence`.
Raises `LLMContractError` if structured-output validation is exhausted, and `LLMTransportError`
if the underlying transport call fails after exhausting retries — the same two exceptions every
other LLM-backed port already raises, for the same reasons (never any ticket/report content in
the message).

`AnthropicJudgeLLM` (`src/app/adapters/llm/anthropic_judge.py`) and `OllamaJudgeLLM`
(`ollama_judge.py`) mirror `anthropic_agent.py`/`ollama_agent.py`'s transport-retry machinery and
logging shape, but — like `anthropic_classifier.py`/`ollama_classifier.py` — they do have a
structured-output contract (`JudgeVerdict`'s closed schema), so they also reuse the
validation-retry/`output_config`/`response_format` machinery those classifier adapters already
have, not the tool-call-or-text branching `*_agent.py` has.

**Alternative considered:** reuse `AgentLLMPort`/a classifier port for judging, since the shapes
are superficially similar. **Rejected:** a judge call has a fixed, closed schema and no tool
calls or conversation loop — collapsing it into `AgentLLMPort` (whose contract is "zero or more
tool calls, or free text") would force every judge call through a tool-less path of a port that
was not designed to need validation-retry, while collapsing it into `TriageClassifierPort` would
tie an unrelated domain (judge verdicts) to triage's schema. A small, dedicated port with its own
narrow contract is simplest and matches how `GroundedAnswererPort` already exists separately from
`TriageClassifierPort` for the same reason.

### 4. Dedicated `EVAL_JUDGE_PROVIDER`/`EVAL_JUDGE_MODEL`, not a reuse of `LLM_PROVIDER`/`LLM_MODEL`

New settings fields `eval_judge_provider`/`eval_judge_model`, read from env vars
`EVAL_JUDGE_PROVIDER`/`EVAL_JUDGE_MODEL`, default to `settings.llm_provider`/`settings.llm_model`
but are independently overridable. `evals/runner.py` has its own backend-selection function that
mirrors `api/triage.py:get_classifier`'s and `api/agents.py:get_agent_llm`'s if/else-on-provider
composition-root pattern, but selects `AnthropicJudgeLLM`/`OllamaJudgeLLM` keyed off
`eval_judge_provider`/`eval_judge_model` instead.

**Alternative considered:** always judge with whatever `LLM_PROVIDER`/`LLM_MODEL` the system
under test already uses. **Rejected** per `proposal.md`: a model judging its own output is
subject to self-enhancement bias; a dedicated, independently-overridable knob lets the judge run
on a different model than the system under test when that is desired, while still defaulting to
the same model when no override is set (so a from-scratch `.env` still works with zero extra
configuration).

### 5. Two runner backends: fake (offline, `make check`) and live (`--live`, real infra)

`evals/runner.py` takes its ports as arguments rather than importing adapters itself, the same
dependency-injection shape `AgentRunner.run`/`resume` already use (`llm`, `tools`, `repo` passed
in, not imported). Two backends populate those arguments:

- **Fake backend**: the existing `tests/fakes.py` doubles (`FakeRetriever`,
  `FakeGroundedAnswerer`, `FakeAgentLLM`, `FakeToolExecutor`), scripted per-case to the dataset's
  own `expected` block. Used by the offline unit tests (`tests/test_eval_runner.py`) to prove the
  *grading logic* is correct — these do NOT prove the real system is good, only that the runner
  correctly scores known-good and known-bad trajectories. This is also how the regression gate
  itself gets a test: the homework brief's "Тест Regression Gate: при искусственном падении
  метрики ниже baseline − tolerance runner возвращает exit code != 0" requires a deliberately
  broken fake trajectory (e.g. `FakeAgentLLM` scripted to call a forbidden tool, or
  `FakeRetriever` scripted to omit the expected `document_id`) to prove the gate actually fails
  closed. `tests/test_eval_runner.py` needs a `FakeJudgeLLM` to exist in `tests/fakes.py` for the
  same reason the other four fakes do — scripting Level 3 outcomes without a real judge call.
- **Live backend**: real `RetrieverPort`/`GroundedAnswererPort` for RAG cases, real
  `AgentRunner` + `McpToolExecutorAdapter` for agent cases, real `JudgePort` adapter (selected per
  Decision 4). Used only by `evals/runner.py --live`.

**Alternative considered:** a single mode that always hits real infra (drop the fake backend
entirely, always exercise the real stack). **Rejected:** that breaks `make check`'s zero-cost/
zero-network invariant this project has held since homework 5 (`TestClient`-only tests, mocked
LLM/DB/Redis) — every eval test would then need a live API key and network access just to run
`make check`, which is unacceptable for CI and for contributors without credentials.

### 6. Cost capping mirrors `agent_runner.py`'s token-budget graceful degradation

The live runner tracks a running total of estimated cost so far. Before each live LLM/judge call,
if making that call would push the total over `--max-cost-usd`, the runner stops early and
reports partial results with a clear "budget exhausted" marker on every case it didn't reach —
the same graceful-degradation philosophy `_run_loop`'s `max_total_tokens` check and
`_finish_under_exhausted_budget` already prove out for `AgentRunner`, not a hard crash or a
silently-incomplete report. `--max-cases N` is a simpler, unconditional slice of the dataset
applied before any calls happen (first N cases only), not itself cost-aware.

**Alternative considered:** invent a different capping mechanism (e.g. a hard token ceiling, or
no cap at all and rely on provider-side billing alerts). **Rejected:** `agent_runner.py` already
has a proven, reviewed pattern for exactly this problem (stop before exceeding a budget, degrade
gracefully, record why) — reusing it keeps the two budget-aware code paths in this codebase
consistent instead of introducing a second philosophy for the same kind of risk.

### 7. Regression gate: zero-tolerance on code-based invariants, tolerance band on domain/judge metrics

Level 1 (code-based) results must stay at 100% — any regression there (a schema validation
failure, a citation pointing outside the run's own retrieved chunks, a missed abstain, an
exceeded operational bound, leaked secret/system-prompt text) is a hard failure with no
tolerance, because these are deterministic contract violations, not measurement noise. Level 2/3
(domain metrics: Recall@K/MRR, tool selection accuracy, HITL compliance; and the judge's PASS
rate) use `candidate >= baseline - tolerance`, default `tolerance = 0.05`, overridable per run via
a CLI flag — per the homework brief's own stated threshold policy. Exit code 0 means no
regression on any metric; non-zero means at least one metric regressed. `--compare baseline.json`
prints a diff table (metric name, baseline value, candidate value, verdict) before exiting.

**Alternative considered:** require an exact match against the baseline for every metric.
**Rejected:** live LLM output is never bit-for-bit reproducible even at `temperature=0` (provider
batching, retries, minor model/version drift) — an exact-match gate would fail on noise, not
regressions, training the team to ignore it. A tolerance band on the probabilistic metrics, with
zero tolerance kept only where determinism actually holds (Level 1), matches where
non-determinism can and cannot occur.

### 8. Recall@K/MRR scored by `document_id`, not `chunk_id`

Already decided and justified in `proposal.md` ("Scope Recall@K/MRR cases to the 5
already-committed `docs/runbooks/*.md` files... matched by their stable `document_id`
(`runbook:<filename-stem>`), never by `chunk_id`"); referenced here, not re-derived.
`evals/graders/domain.py` computes `recall_at_k`/`mrr` against `RetrievedChunk.document_id`.

### 9. Agent-surface live cases seed their own fixture report via `evals/seed.py`

`evals/seed.py` is idempotent: for each agent-surface case it calls the real
`ReportRepository.add(..., source="eval", external_id=f"eval-{case.id}")` before the live runner
invokes the agent-triage flow against it. This reuses `ReportRepository.add`'s existing
`(source, external_id)` idempotency contract (`src/app/ports.py`'s docstring: "Idempotent on
(source, external_id) when external_id is not None: a repeat returns the existing report and
False") — no new DB schema, no migration, and reruns never duplicate rows.

### 10. Level 3 (judge) only runs for cases that pass Levels 1-2 and declare a rubric

`evals/graders/judge.py` wraps `JudgePort`, builds a rubric prompt from the case's
`expected.rubric`/`expected.reference_facts`, and is only invoked for a case that (a) already
passed Level 1 and Level 2 grading and (b) actually declares a rubric in its dataset entry. Not
every case needs semantic judgment (e.g. a pure Recall@K case has nothing for a judge to assess);
skipping ungraded-by-rubric and already-failed cases saves live judge cost without weakening the
gate — a case that already failed a deterministic or domain check doesn't need a semantic opinion
to be correctly marked failed.

### 11. Anthropic authentication for the live workflow: GitHub OIDC identity federation, not a static `LLM_API_KEY` secret

The live CI workflow (task 7.2) authenticates to Anthropic via GitHub's OIDC identity federation
rather than a static, long-lived API key: the workflow declares `permissions: id-token: write`,
mints a GitHub OIDC token scoped to the specific repo/run
(`core.getIDToken('https://api.anthropic.com')`), and exchanges it for a short-lived Anthropic
access token via a pre-configured federation rule (`POST /v1/oauth/token`,
`grant_type: urn:ietf:params:oauth:grant-type:jwt-bearer`). No `LLM_API_KEY`-equivalent static
credential for Anthropic is stored in GitHub at all. The exchange needs four routing identifiers
-- `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORG_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`,
`ANTHROPIC_WORKSPACE_ID` -- which are still stored as GitHub Actions secrets, conservatively, even
though they are routing identifiers rather than bearer credentials by themselves (their exact
sensitivity under Anthropic's trust-policy model isn't something to assume here). `OPENAI_API_KEY`
is unaffected: OIDC federation is Anthropic-specific, so OpenAI embeddings (needed for RAG
retrieval in live CI, since no local Ollama is available there) still authenticate with a
conventional stored key.

This decision came from validating a real, working OIDC exchange workflow outside this repo
before adopting it here -- it reflects a tested mechanism, not a theoretical choice.

**Alternative considered:** plain `LLM_API_KEY` secret -- rejected once a working, more secure
OIDC alternative was validated, since it eliminates a long-lived credential entirely for the
Anthropic half.

## Risks / Trade-offs

- **LLM output non-determinism across live runs** → pin `temperature=0` on both the
  system-under-test and the judge calls where the provider supports it; tolerance band on
  probabilistic metrics (Decision 7); single-trial per case, no `pass^k` multi-trial. This last
  point is an accepted limitation, not an oversight: multiplying live cost by running each case
  several times isn't justified for a homework-scale project, and is explicitly not a goal of
  this change.
- **Live CI still needs secrets only the repo owner can add -- four Anthropic OIDC routing
  identifiers (`ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORG_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`,
  `ANTHROPIC_WORKSPACE_ID`) plus `OPENAI_API_KEY` (or Ollama is simply unavailable in CI)** → per
  Decision 11, the Anthropic half no longer needs a static, long-lived API key secret at all
  (GitHub OIDC identity federation replaces it), eliminating that long-lived-credential risk
  entirely for Anthropic; `OPENAI_API_KEY` remains a plain secret since OIDC federation is
  Anthropic-specific. The workflow fails fast with a clear message naming the missing secret,
  never a silent skip -- this principle now applies to all five secret names, not the original
  two; the exact secret names needed are documented as a task in `tasks.md`.
- **Incident retrieval isn't Recall@K/MRR-scored** — already an accepted, documented
  proposal-level limitation; referenced here, not re-litigated.
- **Eval-seeded bug reports could accumulate in whatever Postgres a live run targets** →
  `source="eval"` plus a deterministic `external_id` (Decision 9) make them identifiable and
  idempotent, so reruns never duplicate; live runs should target a dev/scratch database, not a
  shared one. This project has no production database yet, so the real-world risk today is low,
  but the identifiability holds regardless of which database is targeted later.
- **`docs/runbooks/*.md` filename changes silently break `expected_document_ids` in
  `golden.jsonl`**, since `document_id` is derived from the filename stem (`runbook:<stem>`) →
  `tests/test_eval_datasets.py` schema-validates the dataset, and renaming a runbook file is now
  a documented process note: update `golden.jsonl`'s affected `expected_document_ids` in the same
  change that renames the file.

## Migration Plan

None needed. There is no database schema change: eval-seeded reports reuse the existing
`bug_reports` table and its existing `(source, external_id)` idempotency contract (Decision 9) —
no Alembic migration. Deploy is merging the PR; rollback is reverting it. Neither direction
touches stored data.

## Open Questions

- The default tolerance (`0.05`) and the default live-run cost cap are starting points, not
  values derived from real measurements yet — there is no existing baseline to tune them against
  until the first live run produces one. This is safely deferrable: adjusting either constant
  later changes neither the spec, the chosen approach, nor the task breakdown, only a number in
  `baseline.json`/a CLI default.
