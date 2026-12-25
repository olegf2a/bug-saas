# Design

## Context

See `proposal.md` - Why. The existing hexagonal layering (`api/` -> `services/` -> `ports.py` <-
`adapters/`/`db/`, settled by `docs/adr/0001-architecture-and-ai-boundary.md`) already has two
single-shot AI ports (`TriageClassifierPort`, `GroundedAnswererPort`) and a hybrid-retrieval port
(`RetrieverPort`) this change builds on, plus `import-linter`'s existing contract that
`app.services` may not reach `app.adapters`, `app.db`, `app.api`, or FastAPI/SQLAlchemy/psycopg.

## Goals / Non-Goals

**Goals:**
- A ReAct loop (`AgentRunner`) that is pure business logic over ports, fully testable with a fake
  LLM and a fake tool executor.
- A standards-compliant MCP server any MCP host can use, not just this project's own loop.
- Four enforced safeguards (step limit, token budget, doom-loop detection, HITL gate) that always
  end a run in a named stop reason, never an unhandled exception.

**Non-Goals:** (see `proposal.md` - Out of Scope for the full list)
- Persisting agent-run state across restarts or multiple worker processes.
- Any ticketing-system integration beyond this project's own `bug_reports.status`.
- Authenticating the new MCP endpoint.

## Decisions

**1. Real folder names, no `domain`/`application` rename.** New code lands in the project's actual
layer names (`models/agent.py`, `ports.py` additions, `services/agent_runner.py`,
`adapters/llm/anthropic_agent.py` + `ollama_agent.py`, `adapters/mcp/server.py` +
`client_adapter.py`, `api/agents.py`), following ADR 0001 exactly as `ticket-triage` and
`hybrid-rag` did. **Rejected alternative:** introducing literal `domain/`/`application/`
directories - rejected as a drive-by restructure unrelated to this change's goal; ADR 0001 already
settled that question once.

**2. A new `AgentLLMPort`, not a reuse of the existing LLM ports.** Shape:
`step(messages, tool_specs) -> AgentStep`, where `AgentStep` is a tagged union of "more tool calls
requested" or "final answer", each carrying token usage. **Rejected alternative:** reusing
`TriageClassifierPort`/`GroundedAnswererPort` - rejected because both are closed, single-shot ports
with no concept of "give me back either more tool calls or a final answer, plus usage", which is
exactly what a ReAct step needs every iteration.

**3. `ToolExecutorPort` as the one seam `AgentRunner` calls through** (`list_tools() ->
list[ToolSpec]`, `execute(name, args) -> ToolResult`), with `McpToolExecutorAdapter` as its only
production implementation (talking to the MCP server over Streamable HTTP) and a fake/in-memory
implementation for the loop's own offline tests. **Rejected alternative:** `AgentRunner` importing
an MCP client type directly - rejected because that would let `app.services` reach the `mcp` SDK,
breaking the import-linter contract this project already enforces for every other port.

**4. Streamable HTTP transport, as its own `docker-compose.yml` service** (same application image,
a different command and port), not mounted into the existing FastAPI app. **Rejected
alternative:** mounting the MCP server as a sub-app on the main FastAPI process - rejected to keep
the `mcp` SDK and its own request lifecycle out of `app.main`'s composition root, and to let the
MCP server be restarted or scaled independently, the same way `db` and `redis` are already separate
services rather than in-process components.

**5. Agent-run state lives in memory, keyed by run id, behind `api/agents.py`'s composition root.**
**Rejected alternative:** a new table and migration for run state - rejected per `proposal.md`'s
Out of Scope: this change has no requirement for a run to survive a restart or to be resumable from
a different worker process; a future change can add that if it becomes a real need.

**6. `Status.TRIAGED` added with zero migrations, no note column.** `bug_reports.status` is already
a plain `VARCHAR(50)` (`db/models.py`), so a new enum member is a Python-only change.
**Rejected alternative:** a persisted free-text triage note alongside the status change - rejected
per `proposal.md`'s Out of Scope: there is no column to put it in without a migration, and a tool
argument that is accepted and silently dropped is a worse tool design than not offering one.

**7. `search_incidents`/`get_runbook_steps` call `RetrieverPort.retrieve` directly, not
`services.knowledge.ask`.** **Rejected alternative:** wrapping `ask()`, which also calls
`GroundedAnswererPort` - rejected because nesting a second LLM call inside a tool that the agent's
own outer LLM call invokes is redundant cost and confusing layering; the agent loop itself does the
reasoning over the chunks the tool returns.

**8. Doom-loop detection lives inside `AgentRunner` itself**, comparing `(tool_name,
normalized_args)` across the run's own step history; no new port. **Rejected alternative:**
delegating loop detection to the LLM adapter - rejected because an adapter only sees one step at a
time and has no visibility across the history the loop itself already holds.

**9. Both `AnthropicAgentLLM` and `OllamaAgentLLM` as real adapters**, selected by the existing
`LLM_PROVIDER` setting, built the same way `AnthropicTriageClassifier`/`OllamaTriageClassifier`
already are. No alternative considered - this extends an established pattern rather than choosing
between options.

**10. New dependency: the official `mcp` Python SDK (FastMCP).** **Rejected alternative:**
hand-rolling JSON-RPC 2.0 over HTTP for the tool/resource protocol - rejected as reimplementing a
spec-compliant protocol for no benefit over the reference SDK.

## Risks / Trade-offs

- [An in-memory run store loses any paused run on restart] -> Mitigated by treating this as an
  accepted, documented limitation (`proposal.md` - Out of Scope) rather than a silent gap; a client
  polling a dead run id gets a clear 404, not a hang.
- [Running two real LLM-adapter implementations doubles the agent-loop adapter surface to
  maintain] -> Mitigated by both adapters sharing the same `AgentLLMPort` contract and the same
  tool-dispatch/truncation helpers the existing `adapters/llm/tools.py` already centralizes for the
  triage adapters.
- [A destructive MCP tool executes unconditionally once called - the HITL gate is enforced by the
  caller (`AgentRunner`), not inside the MCP server itself] -> Mitigated by `mcp-tool-server`'s own
  spec still requiring correct `destructiveHint` annotation and strict argument/id validation, so a
  compliant host (this project's own, or any other) has what it needs to gate the call; documented
  explicitly in `docs/security/threat-model.md` as an Excessive Agency boundary that depends on the
  calling host's own policy, consistent with how MCP tool annotations are defined to work.
- [Two LLM providers for triage/grounded-answer already exist, and now two more for the agent loop
  - four provider-selection adapters total before this change's dependency count stabilizes] ->
  Accepted; all four are selected by the same single `LLM_PROVIDER` setting, so there is no new
  configuration surface, only new adapter files.
