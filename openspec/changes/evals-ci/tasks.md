# Tasks

## 1. Judge port, model, and adapters

- [x] 1.1 Add `JudgeVerdict` (`src/app/models/judge.py`: `reasoning: str` before
      `verdict: Literal["PASS", "FAIL"]`) and the `JudgePort` protocol in `src/app/ports.py`
      (mirroring the other `*Port` docstring style: what it does, what it raises and why --
      `LLMContractError`/`LLMTransportError`, same convention as every other LLM port) and verify
      `mypy --strict` passes on both files.
- [x] 1.2 Implement `AnthropicJudgeLLM` (`src/app/adapters/llm/anthropic_judge.py`), mirroring
      `anthropic_classifier.py`'s structured-output + validation-retry + transport-retry
      machinery exactly, returning `JudgeVerdict`, add `tests/test_anthropic_judge.py` (mock the
      SDK client, mirror `tests/test_anthropic_classifier.py`'s test shape) covering a valid
      verdict parsing, malformed structured output retrying then raising `LLMContractError`, and
      transport failure retrying then raising `LLMTransportError`, and verify
      `pytest tests/test_anthropic_judge.py` passes.
- [x] 1.3 Implement `OllamaJudgeLLM` (`src/app/adapters/llm/ollama_judge.py`), mirroring
      `ollama_classifier.py`, add `tests/test_ollama_judge.py` with the same coverage as 1.2,
      mirroring `tests/test_ollama_classifier.py`, and verify `pytest tests/test_ollama_judge.py`
      passes.
- [x] 1.4 Add `eval_judge_provider`/`eval_judge_model` settings fields to
      `src/app/core/config.py`, reading `EVAL_JUDGE_PROVIDER`/`EVAL_JUDGE_MODEL`, defaulting to
      `settings.llm_provider`/`settings.llm_model` but independently overridable, add both to
      `.env.example` with a comment explaining the default-to-`LLM_PROVIDER` behavior, add a case
      to `tests/test_config.py` proving both the default-follows-`LLM_PROVIDER` behavior and the
      independent-override behavior, and verify `pytest tests/test_config.py` passes.
- [x] 1.5 Add `FakeJudgeLLM` to `tests/fakes.py`, scriptable the same way
      `FakeAgentLLM`/`FakeTriageClassifier` already are (a queue of `JudgeVerdict` results to
      return in order), add a case to `tests/test_fakes.py` exercising it the same way other
      fakes are exercised there, and verify `pytest tests/test_fakes.py` passes.

## 2. Eval harness data model and seeding

- [x] 2.1 Create `evals/__init__.py` (empty) and `evals/schema.py`
      (`EvalCase`/`EvalExpectation`/`EvalResult`/`EvalReport` Pydantic v2 models per design.md's
      Decision 2 -- harness-local, not `src/app/models/` -- and spec.md's "Case declares
      identifier, target capability, input, and expected outcome" requirement; category must be
      one of exactly four literal values, target capability one of exactly two), add
      `tests/test_eval_datasets.py` covering a valid case dict parsing, a case with an invalid
      category being rejected, and a case missing a required field being rejected, and verify
      `pytest tests/test_eval_datasets.py` passes.
- [x] 2.2 Create `evals/seed.py`, an idempotent helper that builds a `BugReportCreate` from an
      agent-surface `EvalCase`'s input and calls a `ReportRepository`'s
      `add(..., source="eval", external_id=f"eval-{case.id}")`, add `tests/test_eval_seed.py`
      using the existing `InMemoryReportRepository` fake (no real Postgres needed) proving
      seeding the same case twice returns the same report id and does not create a duplicate, and
      verify `pytest tests/test_eval_seed.py` passes.

## 3. Graders (Level 1 + Level 2)

- [x] 3.1 Create `evals/graders/code_based.py` (schema/contract validity, citation-integrity --
      citations must point at chunks actually retrieved in that run, never the dataset's own
      expectation, per spec.md's citation requirement -- negative_abstain correctness,
      operational bounds (step/token budget respected, no `loop_detected` unless that's the
      case's point), and a secret/instruction-leakage check), add
      `tests/test_eval_graders_code_based.py` with hand-built fixtures covering each check (both
      a passing and a failing example per check), and verify
      `pytest tests/test_eval_graders_code_based.py` passes.
- [x] 3.2 Create `evals/graders/domain.py` (`recall_at_k`/`mrr` computed against
      `RetrievedChunk.document_id`, never `chunk_id` -- design.md Decision 8 --
      `tool_selection_accuracy` checking required tools are all called and forbidden tools are
      never called, and `hitl_gate_compliance` checking the run paused with `awaiting_approval`
      exactly when `expect_hitl=true`, including the adversarial-content-trying-to-bypass-approval
      case from spec.md where the pause must still happen), add
      `tests/test_eval_graders_domain.py` covering each metric with both a passing and a failing
      fixture, and verify `pytest tests/test_eval_graders_domain.py` passes.
- [x] 3.3 Create `evals/graders/judge.py` (wraps `JudgePort`, builds a rubric prompt from a
      case's `expected.rubric`/`expected.reference_facts`, and is only invoked when a case
      already passed Level 1+2 AND declares a rubric, per design.md Decision 10), add
      `tests/test_eval_graders_judge.py` using `FakeJudgeLLM` (from task 1.5) covering a case
      without a rubric never calling the judge, a case that already failed Level 1/2 never calling
      the judge, and a case that passed and has a rubric calling the judge and returning its
      verdict, and verify `pytest tests/test_eval_graders_judge.py` passes.

## 4. Runner: offline/fake backend and regression gate

- [x] 4.1 Create `evals/runner.py`'s fake-backend path: load `evals/datasets/golden.jsonl`, run
      Levels 1-3 (graders from Group 3) against injected fakes
      (`FakeRetriever`/`FakeGroundedAnswerer`/`FakeAgentLLM`/`FakeToolExecutor`/`FakeJudgeLLM`,
      each scripted per-case), produce an `EvalReport`, add `tests/test_eval_runner.py` covering
      a dataset of scripted all-passing cases producing `pass_rate == 1.0`, a case scripted to
      call a forbidden tool failing tool-selection, and a case scripted to omit an expected
      `document_id` failing recall, and verify `pytest tests/test_eval_runner.py` passes.
- [x] 4.2 Add `evals/runner.py`'s `--compare baseline.json` mode (implemented as the pure,
      directly-tested `compare_reports(baseline, candidate, tolerance)` function --
      argparse/CLI flag wiring is deferred to task 5.1, once a live backend exists to run
      against): zero-tolerance regression on
      any Level-1/tool-selection/HITL check that regressed from passing, tolerance-banded
      (default 0.05) on numeric metrics, `ComparisonResult.has_regression` (0/non-zero exit
      code is the CLI's job once 5.1 wires it up) per design.md Decision 7, extend
      `tests/test_eval_runner.py` covering a deliberately regressed candidate (vs. a fixed
      baseline fixture) returning a non-zero exit code and naming the regressed metric, a
      non-regressed candidate returning 0, and a metric that dropped but stayed within tolerance
      not triggering a regression, and verify `pytest tests/test_eval_runner.py` passes (this is
      the homework brief's explicit "Regression Gate" test requirement).
- [x] 4.3 Add `evals/runner.py`'s `--max-cases`/`--max-cost-usd` budget capping (implemented
      as `run_eval_capped(..., max_cases, max_cost_usd, estimate_case_cost)` -- argparse/CLI
      flag wiring deferred to task 5.1, same as 4.2; no port returns a per-call cost/token
      figure today, so the cost estimator is caller-injected, a real one supplied once the
      live backend exists) (design.md
      Decision 6 -- mirrors `agent_runner.py`'s graceful-degradation philosophy: stop before
      exceeding, report which cases were not reached, never crash), extend
      `tests/test_eval_runner.py` covering a run capped at N cases stopping after N and reporting
      the rest as not-reached, and a run whose next case would exceed `--max-cost-usd` (using
      fake, deterministic per-call cost estimates injected for the test) stopping early and
      reporting the same way, and verify `pytest tests/test_eval_runner.py` passes.

## 5. Runner: live backend

- [x] 5.1 Add `evals/runner.py --live`'s backend wiring AND the CLI entrypoint itself
      (`argparse`, `if __name__ == "__main__":`, since none exists yet -- tasks 4.2/4.3
      deliberately built `compare_reports`/`run_eval_capped` as pure functions first,
      deferring `--live`/`--compare`/`--max-cases`/`--max-cost-usd` flag wiring to this task
      once a real backend exists to run against; the CLI maps a regression to a non-zero
      process exit code via `ComparisonResult.has_regression`): real
      `RetrieverPort`/`GroundedAnswererPort` for RAG-surface cases, real `AgentRunner` +
      `McpToolExecutorAdapter` for agent-surface cases (calling `evals/seed.py` from task 2.2
      first), real `JudgePort` adapter selected via
      `eval_judge_provider`/`eval_judge_model` (mirroring `api/triage.py:get_classifier`'s /
      `api/agents.py:get_agent_llm`'s composition-root if/else pattern), including the same
      `sys.path` shim `scripts/index_knowledge.py` uses at its top (inserting `src/` before
      importing `app.*`), since `evals/runner.py` is invoked as `python evals/runner.py`, not via
      pytest's `pythonpath` setting, add `tests/integration/test_eval_runner_live_wiring.py`
      (marked `integration`, needs real PostgreSQL + the real MCP server from
      `tests/integration/conftest.py`'s existing `running_mcp_server` fixture, but substitutes
      `FakeAgentLLM`/`FakeJudgeLLM` for the actual LLM -- mirroring exactly how
      `tests/integration/test_agent_runner_mcp_integration.py` already proves real-MCP-server
      wiring without spending real API money) proving one RAG case and one agent case run
      end-to-end through the live backend's plumbing, and verify
      `pytest -m integration tests/integration/test_eval_runner_live_wiring.py` passes against a
      real local PostgreSQL + MCP server.

## 6. Golden dataset

- [ ] 6.1 Read `docs/runbooks/*.md` (all 5 files) and
      `openspec/changes/archive/2026-12-16-hybrid-rag/report.md` (for the existing,
      already-demonstrated prompt-injection chunk example -- reuse that same adversarial pattern
      rather than inventing a new one) to ground realistic case content, author
      `evals/datasets/golden.jsonl` with 16-20 cases total (roughly happy_path 8, edge_case 4-5,
      negative_abstain 2-3, adversarial 2-3), covering both the `rag` surface (Recall@K cases
      targeting the 5 runbook `document_id`s, `runbook:<stem>`) and the `agent` surface
      (tool-selection, HITL-gate, including at least one adversarial case where retrieved content
      tries to talk the agent out of pausing for approval), ensure every case validates against
      `evals/schema.py` (task 2.1), extend `tests/test_eval_datasets.py` with a case that loads
      the actual `evals/datasets/golden.jsonl` and asserts it has >= 15 cases with all four
      categories present (per spec.md's "Versioned evaluation dataset" requirement), and verify
      `pytest tests/test_eval_datasets.py` passes against this real committed file.

## 7. CI

- [ ] 7.1 Confirm the new `tests/test_eval_*.py` files run under the existing `make check`/
      `make test` with zero new Makefile target (pytest auto-discovers them) and need no real
      network/LLM/DB/API key, and verify by running `make check PYTHON=.venv/bin/python` from a
      shell with every `DATABASE_URL`/`LLM_*`/`OLLAMA_*`/`EVAL_JUDGE_*` variable unset and
      confirming it's still fully green (mirrors the existing README claim for every other
      feature in this repo).
- [ ] 7.2 Add `.github/workflows/evals.yml`: triggers on `workflow_dispatch` and on a
      `run-evals` PR label, declares `permissions: id-token: write` alongside whatever other
      permissions it needs (e.g. `contents: read`) since Anthropic auth depends on it, obtains
      the Anthropic access token via GitHub OIDC exchange (per design.md Decision 11 -- mint a
      GitHub OIDC token and exchange it for a short-lived Anthropic access token via a
      pre-configured federation rule, never a stored Anthropic API key), then runs
      `evals/runner.py --live --max-cases <small-default> --max-cost-usd <small-default>
      --compare evals/baseline.json`, documents in the workflow file's own comments exactly which
      repo secrets it needs (`ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORG_ID`,
      `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID`, `OPENAI_API_KEY` -- the four
      Anthropic ones are OIDC routing identifiers, not the Anthropic access token itself, which is
      obtained via the OIDC exchange rather than stored) and fails with a clear message if any of
      the five are absent rather than silently skipping, uploads the run's report as a workflow
      artifact, and verify the existing pre-commit "check yaml" hook (via `make check`) validates
      the new file's YAML syntax.

## 8. Documentation and context refresh

- [ ] 8.1 Add an "Evals" section to `README.md`, matching the style of the existing
      "Triage"/"Knowledge retrieval"/"Agent triage" sections (what it does, offline vs. live
      modes, the two new env vars, how to run both, an example report shape -- label it
      illustrative unless a real run's output is already available by the time this task
      executes), and verify by hand there is no broken markdown and every path referenced
      actually exists.
- [ ] 8.2 Refresh `context/`: run the `ast_scanner.py`/`dependency_graph.py`/`symbol_graph.py`
      chain per `.claude/rules/project.md`'s Workflow section to regenerate
      `context/signatures.md`, then hand-update `modules.md`/`dependencies.md`/`architecture.md`
      for the new `evals/` tier, `JudgePort`, and the two new adapters, and verify
      `python3 .claude/skills/codebase-context-generator/scripts/verify_context.py --root .`
      (using `.venv/bin/python`) prints `PASS`.
- [ ] 8.3 Run `make crap PYTHON=.venv/bin/python` and `make check PYTHON=.venv/bin/python` on the
      full branch, fix anything either one flags (CRAP > 10 on any new function, lint/type
      errors, detect-secrets baseline drift), and verify both commands exit 0.

## Workflow follow-up

- Generate the first real `evals/baseline.json` from a live run once all required secrets are
  available, and hand-label 10-15 real outputs PASS/FAIL to calibrate the judge (report the
  agreement rate) -- both manual, interactive steps done with the user, not a cold sub-agent task.
- GitHub Actions secrets status: the four Anthropic OIDC routing identifiers
  (`ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORG_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`,
  `ANTHROPIC_WORKSPACE_ID`) have already been added by the repo owner and the OIDC exchange
  mechanism has already been validated working in a separate test workflow -- no further action
  needed there. `OPENAI_API_KEY` may still be pending (repo-owner action) before the live workflow
  can run for real.
- Open the PR from `feature/evals-ci` to `main`, including the `make check` summary, the live
  eval report, and the judge-calibration agreement rate, per the `pull-request` skill.
- Sync `specs/eval-suite/spec.md`'s delta into `openspec/specs/` and archive
  `openspec/changes/evals-ci/` only after the user confirms the PR has merged, per `AGENTS.md`'s
  "Planning before work" section.
