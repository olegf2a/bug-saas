# Dependencies

## Internal imports

- `app.main` -> `app.api.agents`, `app.api.bug_reports`, `app.api.errors`, `app.api.health`, `app.api.triage`, `app.api.body_limit`, `app.core.config`, `app.ports`
- `app.api.bug_reports` -> `app.adapters.pg_repository`, `app.db.session`, `app.models.bug_report`, `app.ports`, `app.services.ingest`, `app.services.retrieval`
- `app.api.triage` -> `app.adapters.llm.anthropic_classifier`, `app.adapters.llm.ollama_classifier`, `app.adapters.llm.source_owners`, `app.adapters.pg_recent_reports`, `app.api.bug_reports` (reuses its `Repo` dependency alias), `app.core.config`, `app.db.session`, `app.models.triage`, `app.ports`, `app.services.triage`
- `app.services.ingest`, `app.services.retrieval` -> `app.models.bug_report`, `app.ports`
- `app.api.health` -> `app.models.health`
- `app.ports` -> `app.models.bug_report`, `app.models.triage`
- `app.models.triage` -> `app.models.bug_report`
- `app.db.models` -> `app.db.base`
- `app.db.session` -> `app.core.config`
- `app.db.migrations.env` -> `app.core.config`, `app.db.base`, `app.db.models`
- `app.adapters.pg_repository` -> `app.db.models`, `app.models.bug_report`, `app.ports`
- `app.adapters.pg_recent_reports` -> `app.adapters.pg_repository` (reuses `_guarded`/`_to_read`), `app.db.models`, `app.models.bug_report`
- `app.adapters.llm.anthropic_classifier`, `app.adapters.llm.ollama_classifier` -> `app.adapters.llm.retry`, `app.adapters.llm.tools`, `app.models.bug_report`, `app.models.triage`, `app.ports`
- `app.adapters.llm.retry` -> `app.models.triage`, `app.ports`
- `app.adapters.llm.tools` -> `app.models.bug_report`, `app.ports`
- `app.adapters.llm.source_owners` -> `app.models.bug_report`
- `app.api.knowledge` -> `app.adapters.llm.anthropic_grounded_answerer`, `app.adapters.llm.ollama_grounded_answerer`, `app.adapters.retrieval.embeddings`, `app.adapters.retrieval.pg_hybrid_retriever`, `app.core.config`, `app.db.session`, `app.models.knowledge`, `app.ports`, `app.services.knowledge`
- `app.api.agents` -> `app.adapters.llm.anthropic_agent`, `app.adapters.llm.ollama_agent`, `app.adapters.mcp.client_adapter`, `app.api.bug_reports` (reuses its `Repo` dependency alias), `app.core.config`, `app.models.agent`, `app.ports`, `app.services.agent_runner`
- `app.services.agent_runner` -> `app.models.agent`, `app.ports` (no `app.adapters`/`app.db`/`app.api` import, per the `app.services` import-linter contract)
- `app.adapters.llm.anthropic_agent` -> `app.adapters.llm.retry`, `app.models.agent`
- `app.adapters.llm.ollama_agent` -> `app.adapters.llm.retry`, `app.models.agent`, `app.ports`
- `app.adapters.mcp.server` -> `app.adapters.pg_repository`, `app.adapters.retrieval.embeddings`, `app.adapters.retrieval.pg_hybrid_retriever`, `app.core.config`, `app.db.models`, `app.db.session`, `app.models.bug_report`, `app.models.knowledge`, `app.ports` (duplicates `api/knowledge.py`'s retriever composition rather than importing `app.api`, per `app.adapters.mcp`'s own layering note)
- `app.adapters.mcp.client_adapter` -> `app.models.agent`, `app.ports`
- `app.services.indexing` -> `app.models.knowledge`, `app.ports` (no `app.adapters`/`app.db`/SQLAlchemy import, per the `app.services` import-linter contract)
- `app.services.knowledge` -> `app.models.knowledge`, `app.ports`
- `app.adapters.retrieval.chunking` -> `app.models.bug_report`, `app.models.knowledge`
- `app.adapters.retrieval.rrf` -> stdlib only (no internal or third-party import)
- `app.adapters.retrieval.embeddings` -> `app.models.knowledge` (`ChunkRecord` not required here; vectors are `list[float]`), `app.ports`
- `app.adapters.retrieval.pg_hybrid_retriever` -> `app.adapters.retrieval.rrf`, `app.db.models`, `app.models.knowledge`, `app.ports`
- `app.adapters.retrieval.pg_knowledge_index` -> `app.db.models`, `app.models.knowledge`, `app.ports`
- `app.adapters.llm.grounded_answerer` -> `app.adapters.llm.retry`, `app.models.knowledge`
- `app.adapters.llm.anthropic_grounded_answerer`, `app.adapters.llm.ollama_grounded_answerer` -> `app.adapters.llm.grounded_answerer`, `app.adapters.llm.retry`, `app.models.knowledge`, `app.ports`
- `app.adapters.llm.anthropic_judge`, `app.adapters.llm.ollama_judge` -> `app.adapters.llm.retry`, `app.models.judge`, `app.ports` (evals-ci; called only by `evals/runner.py`)
- `scripts/index_knowledge.py` -> `app.adapters.pg_repository`, `app.adapters.retrieval.chunking`, `app.adapters.retrieval.embeddings`, `app.adapters.retrieval.pg_knowledge_index`, `app.core.config`, `app.db.models`, `app.db.session`, `app.models.bug_report`, `app.models.knowledge`, `app.ports`, `app.services.indexing` (composition-root script, same category as `api/*.py`/`alembic/env.py`: not subject to the `app.services`-only-depends-on-ports contract itself)
- `evals/schema.py` -> `pydantic`/stdlib only (no internal `app.*` or `evals.*` import -- the harness's own data contract, not part of `src/app/`'s domain)
- `evals/seed.py` -> `app.models.bug_report`, `app.ports`, `evals.schema`
- `evals/graders/code_based.py` -> `app.models.agent`, `app.models.knowledge`, `evals.graders` (`CheckResult`), `evals.schema`
- `evals/graders/domain.py` -> `app.models.agent`, `app.models.knowledge`, `evals.graders`, `evals.schema`
- `evals/graders/judge.py` -> `app.models.judge`, `app.ports`, `evals.graders`, `evals.schema`
- `evals/runner.py` -> `app.adapters.llm.anthropic_agent`, `app.adapters.llm.anthropic_grounded_answerer`, `app.adapters.llm.anthropic_judge`, `app.adapters.llm.ollama_agent`, `app.adapters.llm.ollama_grounded_answerer`, `app.adapters.llm.ollama_judge`, `app.adapters.mcp.client_adapter`, `app.adapters.pg_repository`, `app.adapters.retrieval.embeddings`, `app.adapters.retrieval.pg_hybrid_retriever`, `app.core.config`, `app.db.session`, `app.models.agent`, `app.models.knowledge`, `app.ports`, `app.services.agent_runner`, `evals.seed`, `evals.graders` (`code_based`, `domain`, `judge`), `evals.schema` (composition-root script, same category as `scripts/index_knowledge.py` above: `pyproject.toml`'s `[tool.importlinter]` sets `root_package = "app"`, so `evals/`, like `scripts/`, sits outside the import-linter's scope entirely and is exempt from the `app.services`-only-depends-on-ports contract -- confirmed by `scripts/check_imports.py` not inspecting it)
- `tests/test_db_models.py` -> `app.db.base`
- `tests/test_pg_repository.py` -> `app.adapters.pg_repository`, `app.db.models`, `app.models.bug_report`
- `tests/test_health.py` -> `app.main`
- `tests/test_bug_reports_api.py` -> `app.api.bug_reports`, `app.main`, `app.models.bug_report`, `app.ports`, `tests.fakes`
- `tests/test_errors_and_lifespan.py` -> `app.api.bug_reports`, `app.core.config`, `app.main`, `tests.fakes`
- `tests/integration/conftest.py` -> `app.adapters.mcp.server`, `app.core.config`, `app.db.session`, `app.main`, `app.models.knowledge`, `app.ports`, `tests.fakes` (agent-triage, homework 7: its `running_mcp_server` fixture runs `adapters.mcp.server.server` for real in a background thread over Streamable HTTP, monkeypatching its `_retriever` composition point to a `FakeRetriever` since this test environment has no guaranteed embedding provider)
- `tests/integration/test_postgres.py` -> `app.main`
- `tests/test_services.py` -> `app.models.bug_report`, `app.services.*`, `tests.fakes`
- `tests/test_pg_storage_errors.py` -> `app.adapters.pg_repository`, `app.models.bug_report`, `app.ports`
- `tests/fakes.py` -> `app.adapters.llm.retry`, `app.adapters.llm.tools`, `app.models.agent`, `app.models.bug_report`, `app.models.knowledge`, `app.models.triage`, `app.ports`
- `tests/test_rrf.py` -> `app.adapters.retrieval.rrf`
- `tests/test_chunking.py` -> `app.adapters.retrieval.chunking`, `app.models.bug_report`
- `tests/test_embedding_adapters.py` -> `app.adapters.retrieval.embeddings`, `app.ports`
- `tests/test_indexing_idempotency.py` -> `app.models.knowledge`, `app.ports`, `app.services.indexing`, `tests.fakes`
- `tests/test_grounded_answerer.py` -> `app.adapters.llm.grounded_answerer`, `app.adapters.llm.retry`, `app.models.knowledge`
- `tests/test_anthropic_grounded_answerer.py`, `tests/test_ollama_grounded_answerer.py` -> `app.adapters.llm.anthropic_grounded_answerer`/`app.adapters.llm.ollama_grounded_answerer`, `app.models.knowledge`, `app.ports`
- `tests/test_knowledge_model.py` -> `app.models.knowledge`
- `tests/test_knowledge_service.py` -> `app.models.knowledge`, `app.ports`, `app.services.knowledge`, `tests.fakes`
- `tests/test_knowledge_api.py` -> `app.api.knowledge`, `app.main`, `app.models.knowledge`, `app.ports`, `tests.fakes`
- `tests/test_pg_hybrid_retriever.py`, `tests/integration/test_pg_hybrid_retriever.py` -> `app.adapters.retrieval.pg_hybrid_retriever`, `app.db.models`, `app.models.knowledge` (unit test also -> `app.ports`)
- `tests/test_pg_knowledge_index.py`, `tests/integration/test_pg_knowledge_index.py` -> `app.adapters.retrieval.pg_knowledge_index`, `app.db.models`, `app.models.knowledge`
- `tests/test_triage_structured_output.py` -> `app.adapters.llm.retry`, `app.models.bug_report`, `app.models.triage`, `app.ports`, `tests.fakes`
- `tests/test_tool_dispatcher.py` -> `app.adapters.llm.retry`, `app.adapters.llm.source_owners`, `app.models.bug_report`, `app.models.triage`, `tests.fakes`
- `tests/test_triage_api.py` -> `app.adapters.llm.retry`, `app.adapters.llm.source_owners`, `app.api.bug_reports`, `app.api.triage`, `app.main`, `app.models.bug_report`, `app.models.triage`, `tests.fakes`
- `tests/test_triage_model.py` -> `app.models.triage`
- `tests/test_triage_service.py` -> `app.models.bug_report`, `app.models.triage`, `app.services.ingest`, `app.services.triage`, `tests.fakes`
- `tests/test_ports.py` -> `app.models.bug_report`, `app.models.triage`, `app.ports`
- `tests/test_anthropic_classifier.py` -> `app.adapters.llm.anthropic_classifier`, `app.adapters.llm.source_owners`, `app.models.bug_report`, `app.models.triage`, `app.ports`
- `tests/test_ollama_classifier.py` -> `app.adapters.llm.ollama_classifier`, `app.adapters.llm.source_owners`, `app.models.bug_report`, `app.models.triage`, `app.ports`
- `tests/test_tools.py`, `tests/test_tool_dispatcher.py` -> `app.adapters.llm.source_owners`, `app.adapters.llm.tools`, `app.models.bug_report`, `app.ports` (`test_tool_dispatcher.py` also -> `app.adapters.llm.retry`, `app.models.triage`, `tests.fakes`)
- `tests/test_source_owners.py` -> `app.adapters.llm.source_owners`, `app.models.bug_report`
- `tests/test_pg_recent_reports.py`, `tests/integration/test_pg_recent_reports.py` -> `app.adapters.pg_recent_reports`, `app.db.models`, `app.models.bug_report` (unit test also -> `app.ports`)
- `tests/test_settings_secrets.py` -> `app.core.config`
- `tests/test_fakes.py` -> `app.models.bug_report`, `app.ports`, `tests.fakes`
- `tests/test_bug_report_models.py` -> `app.models.bug_report`
- `tests/test_config.py` -> `app.core.config`
- `tests/test_agent_runner.py` -> `app.models.agent`, `app.models.bug_report`, `app.services.agent_runner`, `tests.fakes`
- `tests/test_agents_api.py` -> `app.api.agents`, `app.api.bug_reports`, `app.main`, `app.models.agent`, `app.models.bug_report`, `app.ports`, `tests.fakes`
- `tests/test_anthropic_agent.py` -> `app.adapters.llm.anthropic_agent`, `app.models.agent`, `app.ports`
- `tests/test_ollama_agent.py` -> `app.adapters.llm.ollama_agent`, `app.models.agent`, `app.ports`
- `tests/test_mcp_server.py` -> `app.adapters.mcp.server`, `app.models.bug_report`, `app.models.knowledge`, `app.ports`, `tests.fakes`
- `tests/test_mcp_client_adapter.py` -> `app.adapters.mcp.client_adapter`, `app.ports`
- `tests/integration/test_mcp_client_adapter.py` -> `app.adapters.mcp.client_adapter`, `app.adapters.pg_repository`, `app.models.bug_report`
- `tests/integration/test_agent_runner_mcp_integration.py` -> `app.adapters.mcp.client_adapter`, `app.adapters.pg_repository`, `app.models.agent`, `app.models.bug_report`, `app.services.agent_runner`, `tests.fakes`
- `tests/integration/test_production_guardrails_e2e.py` -> `app.api.knowledge`, `app.api.triage`, `app.main`, `app.models.knowledge`, `app.models.triage`, `tests.fakes`

## Third-party

- Runtime (`requirements.txt`): `fastapi`, `pydantic>=2`, `uvicorn`, `sqlalchemy>=2`, `psycopg[binary]>=3`, `alembic`, `pydantic-settings`, `anthropic`, `openai`, `pgvector`, `mcp` (`psycopg` is used only through the SQLAlchemy URL `postgresql+psycopg://`; `anthropic` and `openai` are the first dependencies making real outbound HTTP calls, to the Anthropic Messages API and to an OpenAI-compatible Ollama server respectively — see `conventions.md`; `openai`'s client is also reused for both embedding adapters, `OllamaEmbeddingAdapter`/`OpenAIEmbeddingAdapter`, same client, different `base_url`/key/model; `pgvector` is only `pgvector.sqlalchemy.Vector`, used by the `0002_knowledge_chunks` migration and `app.db.models.KnowledgeChunkRow` — never imported from `app.services`/`app.ports`; `mcp` (agent-triage, homework 7) is the official MCP Python SDK/FastMCP — `design.md` Decision 10, rejecting a hand-rolled JSON-RPC implementation — used by `app.adapters.mcp.server` (the server side, `MCPServer`/`mcp.types`) and `app.adapters.mcp.client_adapter` (the client side, `mcp.client.session`/`mcp.client.streamable_http`; also pulls in `anyio`, used directly there to run the async MCP client from the sync `ToolExecutorPort`, and `httpx2`'s `HTTPError` for transport-failure detection) — never imported from `app.services`/`app.ports`).
- Dev (`requirements-dev.txt`): `httpx2`, `pytest`, `hypothesis`, `radon`, `coverage`, `pre-commit`, `import-linter`, `detect-secrets`.

evals-ci added no new runtime or dev third-party dependency: `evals/` imports only `pydantic`, stdlib, and `app.*` (which in turn uses `anthropic`/`openai`, already listed above for the LLM adapters). `requirements.txt`/`requirements-dev.txt` are unchanged by this branch's evals-ci commits — confirmed via `git diff` against `main`, which shows only the unrelated, earlier `agents-and-mcp` commit (`chore(deps): Add the mcp SDK`) touching `requirements.txt` on this branch. The mypy pre-commit hook's `--strict` scope was widened from `[src, tests]` to `[src, tests, evals]` (`.pre-commit-config.yaml`) so `make check` actually type-checks `evals/`, but that is a hook-args change, not a new dependency.

`scripts/check_imports.py` imports `importlinter.cli` directly to run the `[tool.importlinter]` contracts in `pyproject.toml` (see `architecture.md`); `import-linter` is also an `additional_dependencies` entry on the `mypy` and local `pytest` pre-commit hooks so those environments can import it.

The rule for adding runtime dependencies is in `.claude/rules/project.md`.
