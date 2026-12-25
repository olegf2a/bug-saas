# Proposal

## Why

Every AI capability so far (`ticket-triage`, `knowledge-retrieval`) is one or two LLM calls deep:
classify this one report, or answer this one question from retrieved chunks. Neither can carry out
a real investigation — reformulating a search when the first pass comes back thin, checking a
runbook once a likely cause is known, and only then proposing a concrete next step. Week 4 asks for
exactly that: a transparent, bounded multi-step agent loop (ReAct) over the existing `LLMPort`-style
and `RetrieverPort` ports, plus a standards-based way (MCP) for that loop's tools to be reused by
other hosts (an IDE, a desktop agent) instead of being custom wiring this project alone understands.
An agent that calls tools on its own initiative is also the first place this project can cause an
external effect from an LLM's decision, so the change must land with hard safeguards (step/token
limits, loop detection, human approval before any mutation) from the start, not as a follow-up.

## What Changes

- Add a new multi-step, HITL-gated triage flow alongside the existing single-shot one:
  `POST /bug-reports/{report_id}/agent-triage` starts a bounded `AgentRunner` (ReAct loop) that
  searches similar incidents, checks runbook steps, and proposes a status update for the report;
  `POST /bug-reports/{report_id}/agent-triage/{run_id}/approve` resumes a run paused for human
  approval before its one mutating action.
- Add the four safeguards the loop must enforce before it can run against a real LLM: a step limit,
  a token budget with graceful summarization on exhaustion, a doom-loop detector on repeated
  identical tool calls, and a human-in-the-loop gate on any tool marked destructive — each ending the
  run in its own named `StopReason` rather than an exception.
- **Extend `bug_reports.status`** with a new value, `triaged`, settable only through an approved
  `propose_ticket_update` call (see `bug-report-retrieval` under Modified Capabilities). No new
  column, no migration: `status` is already a plain `VARCHAR(50)`.
- Add a custom MCP server (Streamable HTTP transport, a new service in `docker-compose.yml`) exposing
  the agent's tools to any MCP-compliant host, not just this project's own `AgentRunner`:
  `search_incidents` and `get_runbook_steps` (read-only, wrapping the existing `RetrieverPort`),
  `propose_ticket_update` (`destructiveHint: true`), and one resource, `service://health-summary`
  (report counts by status, knowledge-index chunk counts). Tool arguments are validated (Pydantic),
  errors are actionable, and `destructiveHint`/`readOnlyHint` annotations are set on every tool.
- Add `McpToolExecutorAdapter`, the infrastructure adapter that lets `AgentRunner` call the MCP
  server's tools through the existing-pattern `ToolExecutorPort`, translating `destructiveHint` into
  the HITL policy the loop enforces.
- Add two new ports (`AgentLLMPort`, `ToolExecutorPort`) and two new LLM adapters
  (`AnthropicAgentLLM`, `OllamaAgentLLM`), mirroring the existing `TriageClassifierPort` /
  `GroundedAnswererPort` provider split (`LLM_PROVIDER`).

### Out of scope

- Persisting an agent run's state past this process's lifetime, or across multiple worker
  processes — an in-memory, run-id-keyed store is enough for this change; a restart losing an
  in-flight paused run is an accepted limitation, not a defect.
- A persisted free-text triage note — `propose_ticket_update` changes only `status`; there is
  nowhere to store a note without a new column, and an argument that's accepted and silently
  dropped is worse than not offering it.
- Any real external ticketing system — `propose_ticket_update` mutates only this service's own
  `bug_reports` row.
- Authentication on the new MCP HTTP endpoint — no endpoint in this project is authenticated yet;
  adding it here alone would be inconsistent, not an improvement.
- Dramatiq/worker integration (`add-report-processing`, `add-error-grouping`) — unrelated, already
  tracked as its own deferred change.

## Capabilities

### New Capabilities
- `agent-triage`: a bounded, human-in-the-loop-gated multi-step investigation of a stored report —
  the `AgentRunner` loop, its four safeguards, and the two HTTP endpoints that start and resume it.
- `mcp-tool-server`: the custom MCP server's own contract, independent of any caller — which tools
  and resource it exposes, their annotations and argument validation, and its transport.

### Modified Capabilities
- `bug-report-retrieval`: "Stored reports have the queued status" currently requires `status` to be
  `queued` for *every* stored report. It becomes: `queued` for any report that has not had an
  approved `propose_ticket_update`, and `triaged` after one — still a closed, two-value set, and
  still never set by anything other than that one approved mutation.

## Impact

- **New code**: `models/agent.py`; `ports.py` additions (`AgentLLMPort`, `ToolExecutorPort`,
  `ReportRepository.update_status`); `services/agent_runner.py`;
  `adapters/llm/anthropic_agent.py`, `adapters/llm/ollama_agent.py`;
  `adapters/mcp/server.py`, `adapters/mcp/client_adapter.py`; `api/agents.py` (the two new routes
  plus the in-memory run store); `pg_repository.py`'s `update_status`.
- **Changed existing code**: `models/bug_report.py` (`Status.TRIAGED`); `context/` docs (per
  `.claude/rules/project.md`'s post-change maintenance); `docs/security/threat-model.md` (this is
  the first change that opens a real mutation channel and a real agentic-tool-call surface — both
  LLM06 Excessive Agency and LLM08/Tool Poisoning become live, not forward-looking).
- **New dependency**: the official `mcp` Python SDK (`requirements.txt`, plus
  `additional_dependencies` for the `mypy`/`pytest` pre-commit hooks).
- **New infrastructure**: a `mcp` service in `docker-compose.yml` (same image, different command, a
  new port) with a healthcheck, settings in `.env.example` (`MCP_PORT` and whatever the loop's
  safeguards need to be tunable: step/token/time limits).
- **Architecture fitness functions**: `import-linter`'s existing `app.services` contract must stay
  green with the new `app.adapters.mcp`/`app.adapters.llm` modules added to its forbidden-imports
  list for `app.services`, the same way `hybrid-rag`'s new adapter packages were.
