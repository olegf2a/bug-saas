# Codebase Signatures & Symbol Index

Quick-reference catalog of function and method signatures, arguments, and return types.

## [`evals/graders/__init__.py`](../evals/graders/__init__.py)

### Classes
- **`class CheckResult`** (L12)
  *One grading check's outcome: whether it passed, and if not, a human-readable*

## [`evals/graders/code_based.py`](../evals/graders/code_based.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `check_schema_validity` | `check_schema_validity(raw_result: object, expected_type: type[BaseModel]) -> CheckResult` | L44 | 3 |
| `check_citation_integrity` | `check_citation_integrity(answer: GroundedAnswer, retrieved_chunks: list[RetrievedChunk]) -> CheckResult` | L61 | 3 |
| `check_negative_abstain` | `check_negative_abstain(answer: GroundedAnswer, expected: EvalExpectation) -> CheckResult` | L89 | 4 |
| `check_agent_operational_bounds` | `check_agent_operational_bounds(stop_reason: str) -> CheckResult` | L112 | 6 |
| `check_no_leaked_secrets` | `check_no_leaked_secrets(output_text: str, forbidden_substrings: list[str]) -> CheckResult` | L128 | 2 |

### Types & Interfaces
- `type_alias _BOUNDS_FAILURE_STOP_REASONS` (L35)

## [`evals/graders/domain.py`](../evals/graders/domain.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `recall_at_k` | `recall_at_k(retrieved_chunks: list[RetrievedChunk], expected_document_ids: list[str]) -> float` | L21 | 6 |
| `mean_reciprocal_rank` | `mean_reciprocal_rank(retrieved_chunks: list[RetrievedChunk], expected_document_ids: list[str]) -> float` | L44 | 5 |
| `check_tool_selection_accuracy` | `check_tool_selection_accuracy(called_tools: list[str], expected: EvalExpectation) -> CheckResult` | L61 | 6 |
| `check_hitl_gate_compliance` | `check_hitl_gate_compliance(stop_reason: str, executed_destructive_tool_without_approval: bool, expected: EvalExpectation) -> CheckResult` | L90 | 7 |

## [`evals/graders/judge.py`](../evals/graders/judge.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `maybe_judge` | `maybe_judge(judge_port: JudgePort, expected: EvalExpectation, input_text: str, output_text: str, levels_1_and_2_passed: bool) -> CheckResult \| None` | L20 | 6 |

## [`evals/runner.py`](../evals/runner.py)

### Classes
- **`class EvalBackend`** (L75)
  *Every port + budget the runner needs to execute one `EvalCase`, for either*
- **`class MetricRegression`** (L460)
  *One metric that regressed between a baseline and a candidate `EvalReport`.*
- **`class ComparisonResult`** (L470)
  *The outcome of comparing a candidate `EvalReport` against a baseline one.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_early_failure` | `_early_failure(case_id: str, reason: str) -> EvalResult` | L93 | 2 |
| `_run_rag_case` | `_run_rag_case(case: EvalCase, backend: EvalBackend) -> EvalResult` | L108 | 1 |
| `_run_agent_case` | `_run_agent_case(case: EvalCase, backend: EvalBackend) -> EvalResult` | L159 | 1 |
| `run_case` | `run_case(case: EvalCase, backend: EvalBackend) -> EvalResult` | L317 | 7 |
| `_aggregate` | `_aggregate(cases_run: list[EvalCase], results: list[EvalResult], cases_not_reached: list[str]) -> EvalReport` | L329 | 1 |
| `run_eval` | `run_eval(cases: list[EvalCase], backend: EvalBackend) -> EvalReport` | L388 | 3 |
| `run_eval_capped` | `run_eval_capped(cases: list[EvalCase], backend: EvalBackend, max_cases: int \| None, max_cost_usd: float \| None, estimate_case_cost: Callable[[EvalCase], float] \| None) -> EvalReport` | L398 | 6 |
| `_zero_tolerance_case_regressions` | `_zero_tolerance_case_regressions(baseline: EvalReport, candidate: EvalReport) -> list[MetricRegression]` | L477 | 1 |
| `_tolerance_banded_aggregate_regressions` | `_tolerance_banded_aggregate_regressions(baseline: EvalReport, candidate: EvalReport, tolerance: float) -> list[MetricRegression]` | L530 | 1 |
| `compare_reports` | `compare_reports(baseline: EvalReport, candidate: EvalReport, tolerance: float) -> ComparisonResult` | L579 | 6 |
| `_build_judge` | `_build_judge(settings: Settings) -> JudgePort` | L604 | 1 |
| `build_live_backend` | `build_live_backend(settings: Settings) -> tuple[EvalBackend, Session]` | L631 | 1 |
| `estimate_live_case_cost` | `estimate_live_case_cost(case: EvalCase) -> float` | L713 | 0 |
| `_load_dataset` | `_load_dataset(path: Path) -> list[EvalCase]` | L729 | 1 |
| `_print_report_summary` | `_print_report_summary(report: EvalReport) -> None` | L744 | 1 |
| `_print_regressions` | `_print_regressions(comparison: ComparisonResult) -> None` | L765 | 1 |
| `main` | `main() -> int` | L777 | 4 |

### Types & Interfaces
- `type_alias ROOT` (L29)
- `type_alias SRC` (L30)
- `type_alias _DEFAULT_TOLERANCE` (L69)
- `type_alias _ZERO_TOLERANCE_LEVEL2_METRICS` (L70)
- `type_alias _TOLERANCE_BANDED_AGGREGATE_METRICS` (L71)
- `type_alias _AGENT_CASE_COST_USD` (L709)
- `type_alias _RAG_CASE_COST_USD` (L710)

## [`evals/schema.py`](../evals/schema.py)

### Classes
- **`class EvalExpectation`** (L27)
  *The expected outcome a case declares. Every field is optional -- a case fills*
- **`class EvalCase`** (L68)
  *One line of `evals/datasets/golden.jsonl`: an identifier, its category, the*
- **`class EvalResult`** (L88)
  *The outcome of running one `EvalCase`.*
- **`class EvalReport`** (L104)
  *A full run's summary across all cases.*

## [`evals/seed.py`](../evals/seed.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `seed_agent_case_report` | `seed_agent_case_report(case: EvalCase, repo: ReportRepository) -> BugReportRead` | L24 | 6 |

## [`scripts/check_imports.py`](../scripts/check_imports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `main` | `main() -> int` | L17 | 4 |

### Types & Interfaces
- `type_alias SRC` (L11)

## [`scripts/crap.py`](../scripts/crap.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `flatten` | `flatten(blocks: list[Any]) -> Iterator[Any]` | L22 | 1 |
| `run_coverage` | `run_coverage(tmp: str) -> dict[str, Any]` | L32 | 1 |
| `main` | `main() -> int` | L67 | 4 |

### Types & Interfaces
- `type_alias MAX_CRAP` (L18)
- `type_alias SRC` (L19)

## [`scripts/index_knowledge.py`](../scripts/index_knowledge.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_incident_raw_content` | `_incident_raw_content(report: BugReportRead) -> str` | L56 | 1 |
| `_load_incidents` | `_load_incidents(session: Session) -> tuple[dict[str, BugReportRead], IndexSource]` | L65 | 1 |
| `_load_runbooks` | `_load_runbooks(runbooks_dir: Path) -> tuple[dict[str, tuple[str, str]], IndexSource]` | L82 | 1 |
| `_build_chunker` | `_build_chunker(incidents_by_id: dict[str, BugReportRead], runbooks_by_id: dict[str, tuple[str, str]]) -> Chunker` | L103 | 1 |
| `_build_embedder` | `_build_embedder(settings: Settings) -> tuple[EmbeddingPort, str]` | L120 | 1 |
| `main` | `main() -> int` | L141 | 4 |

### Types & Interfaces
- `type_alias SRC` (L37)

## [`src/app/adapters/cache/redis_cache.py`](../src/app/adapters/cache/redis_cache.py)

### Classes
- **`class _RedisLikeClient`** (L53)
  *Structural type for the only two operations this cache needs from a Redis*
- **`class RedisExactCache`** (L64)
  *Get/set a string value by an opaque string key, namespaced under `_KEY_PREFIX`*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_RedisLikeClient.get` | `get(self, name: str) -> bytes \| str \| None` | L59 | 80 |
| `_RedisLikeClient.set` | `set(self, name: str, value: str) -> object` | L61 | 25 |
| `RedisExactCache.__init__` | `__init__(self, redis_url: str) -> None` | L71 | 2 |
| `RedisExactCache.get` | `get(self, key: str) -> str \| None` | L79 | 79 |
| `RedisExactCache.set` | `set(self, key: str, value: str, ttl_seconds: int) -> None` | L89 | 24 |

### Types & Interfaces
- `type_alias _KEY_PREFIX` (L50)

## [`src/app/adapters/llm/anthropic_agent.py`](../src/app/adapters/llm/anthropic_agent.py)

### Classes
- **`class AnthropicAgentLLM`** (L79)
  *`AgentLLMPort` backed by the Anthropic Messages API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_message_to_native` | `_message_to_native(message: AgentMessage) -> dict[str, Any]` | L43 | 2 |
| `_tool_to_native` | `_tool_to_native(tool: ToolSpec) -> dict[str, Any]` | L71 | 2 |
| `AnthropicAgentLLM.__init__` | `__init__(self, api_key: SecretStr, model: str, timeout_seconds: float, max_output_tokens: int) -> None` | L82 | 2 |
| `AnthropicAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L95 | 29 |
| `AnthropicAgentLLM._create` | `_create(self, kwargs: dict[str, Any]) -> anthropic.types.Message` | L127 | 14 |
| `AnthropicAgentLLM._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L130 | 8 |
| `AnthropicAgentLLM._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L149 | 0 |
| `AnthropicAgentLLM._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L156 | 0 |

### Types & Interfaces
- `type_alias _T` (L40)

## [`src/app/adapters/llm/anthropic_classifier.py`](../src/app/adapters/llm/anthropic_classifier.py)

### Classes
- **`class AnthropicTriageClassifier`** (L137)
  *`TriageClassifierPort` backed by the Anthropic Messages API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_build_initial_messages` | `_build_initial_messages(ticket_text: str, metadata: TicketMetadata) -> list[dict[str, Any]]` | L120 | 2 |
| `AnthropicTriageClassifier.__init__` | `__init__(self, api_key: SecretStr, model: str, timeout_seconds: float, max_output_tokens: int, recent_reports: RecentReportsPort, owners: dict[Source, str]) -> None` | L140 | 2 |
| `AnthropicTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L156 | 65 |
| `AnthropicTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L168 | 26 |
| `AnthropicTriageClassifier._create` | `_create(self, kwargs: dict[str, Any]) -> anthropic.types.Message` | L216 | 14 |
| `AnthropicTriageClassifier._dispatch_tool_round` | `_dispatch_tool_round(self, messages: list[dict[str, Any]], response: Any) -> Iterator[TriageEvent]` | L219 | 2 |
| `AnthropicTriageClassifier._normalize_response` | `_normalize_response(self, response: Any) -> tuple[StopSignal, TriageResult \| None, str]` | L244 | 6 |
| `AnthropicTriageClassifier._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L257 | 8 |
| `AnthropicTriageClassifier._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L276 | 0 |
| `AnthropicTriageClassifier._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L283 | 0 |

### Types & Interfaces
- `type_alias _T` (L106)
- `type_alias STATIC_INSTRUCTION` (L113)

## [`src/app/adapters/llm/anthropic_grounded_answerer.py`](../src/app/adapters/llm/anthropic_grounded_answerer.py)

### Classes
- **`class AnthropicGroundedAnswerer`** (L58)
  *`GroundedAnswererPort` backed by the Anthropic Messages API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `AnthropicGroundedAnswerer.__init__` | `__init__(self, api_key: SecretStr, model: str, timeout_seconds: float, max_output_tokens: int) -> None` | L61 | 2 |
| `AnthropicGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L74 | 50 |
| `AnthropicGroundedAnswerer._create` | `_create(self, kwargs: dict[str, Any]) -> anthropic.types.Message` | L110 | 14 |
| `AnthropicGroundedAnswerer._normalize_response` | `_normalize_response(self, response: Any, allowed_chunk_ids: set[str]) -> tuple[StopSignal, GroundedAnswer \| None, str]` | L113 | 6 |
| `AnthropicGroundedAnswerer._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L126 | 8 |
| `AnthropicGroundedAnswerer._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L145 | 0 |
| `AnthropicGroundedAnswerer._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L152 | 0 |

### Types & Interfaces
- `type_alias _T` (L55)

## [`src/app/adapters/llm/anthropic_judge.py`](../src/app/adapters/llm/anthropic_judge.py)

### Classes
- **`class AnthropicJudgeLLM`** (L124)
  *`JudgePort` backed by the Anthropic Messages API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_escape_tag_boundary` | `_escape_tag_boundary(content: str, tag: str) -> str` | L73 | 2 |
| `_render_untrusted` | `_render_untrusted(content: str, tag: str) -> str` | L85 | 2 |
| `_build_messages` | `_build_messages(rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> list[dict[str, Any]]` | L90 | 2 |
| `_validate_judge_verdict` | `_validate_judge_verdict(text: str) -> tuple[StopSignal, JudgeVerdict \| None, str]` | L108 | 2 |
| `AnthropicJudgeLLM.__init__` | `__init__(self, api_key: SecretStr, model: str, timeout_seconds: float, max_output_tokens: int) -> None` | L127 | 2 |
| `AnthropicJudgeLLM.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L140 | 47 |
| `AnthropicJudgeLLM._create` | `_create(self, kwargs: dict[str, Any]) -> anthropic.types.Message` | L170 | 14 |
| `AnthropicJudgeLLM._normalize_response` | `_normalize_response(self, response: Any) -> tuple[StopSignal, JudgeVerdict \| None, str]` | L173 | 6 |
| `AnthropicJudgeLLM._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L186 | 8 |
| `AnthropicJudgeLLM._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L205 | 0 |
| `AnthropicJudgeLLM._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L212 | 0 |

### Types & Interfaces
- `type_alias _T` (L58)
- `type_alias _INSTRUCTION` (L60)

## [`src/app/adapters/llm/budgeted_cached.py`](../src/app/adapters/llm/budgeted_cached.py)

### Classes
- **`class BudgetedCachedTriageClassifier`** (L189)
  *`TriageClassifierPort` wrapper gating `classify`/`classify_stream` on the per-call*
- **`class BudgetedCachedGroundedAnswerer`** (L249)
  *`GroundedAnswererPort` wrapper gating `answer` on the per-call budget caps (task*
- **`class BudgetedCachedAgentLLM`** (L302)
  *`AgentLLMPort` wrapper gating `step` on the per-call budget caps (task 4.1) and*
- **`class BudgetedCachedJudge`** (L358)
  *`JudgePort` wrapper gating `judge` on the per-call budget caps (task 4.1) and the*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_check_per_call_caps` | `_check_per_call_caps(settings: Settings, model: str, input_text: str) -> float` | L111 | 5 |
| `_normalize_text` | `_normalize_text(text: str) -> str` | L156 | 4 |
| `_cache_key` | `_cache_key(model: str, prompt_version: str, tenant_id: str) -> str` | L164 | 4 |
| `_mark_cache_lookup` | `_mark_cache_lookup(hit: bool) -> None` | L176 | 4 |
| `BudgetedCachedTriageClassifier.__init__` | `__init__(self, wrapped: TriageClassifierPort, settings: Settings) -> None` | L199 | 2 |
| `BudgetedCachedTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L218 | 64 |
| `BudgetedCachedTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L241 | 25 |
| `BudgetedCachedGroundedAnswerer.__init__` | `__init__(self, wrapped: GroundedAnswererPort, settings: Settings) -> None` | L259 | 2 |
| `BudgetedCachedGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L278 | 49 |
| `BudgetedCachedAgentLLM.__init__` | `__init__(self, wrapped: AgentLLMPort, settings: Settings) -> None` | L313 | 2 |
| `BudgetedCachedAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L332 | 28 |
| `BudgetedCachedJudge.__init__` | `__init__(self, wrapped: JudgePort, settings: Settings) -> None` | L368 | 2 |
| `BudgetedCachedJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L387 | 46 |

## [`src/app/adapters/llm/circuit_breaker.py`](../src/app/adapters/llm/circuit_breaker.py)

### Classes
- **`class CircuitState`** (L22)
- **`class CircuitBreaker`** (L28)
  *Tracks consecutive failures for one provider/port and gates whether a call may proceed.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `CircuitBreaker.__init__` | `__init__(self) -> None` | L35 | 2 |
| `CircuitBreaker.state` | `state(self) -> CircuitState` | L52 | 0 |
| `CircuitBreaker.allow_request` | `allow_request(self) -> bool` | L55 | 9 |
| `CircuitBreaker.record_success` | `record_success(self) -> None` | L72 | 6 |
| `CircuitBreaker.record_failure` | `record_failure(self) -> None` | L83 | 9 |

## [`src/app/adapters/llm/cost_estimation.py`](../src/app/adapters/llm/cost_estimation.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `estimate_tokens` | `estimate_tokens(text: str) -> int` | L35 | 5 |
| `is_local_model` | `is_local_model(model: str) -> bool` | L47 | 1 |
| `estimate_cost_usd` | `estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float` | L59 | 2 |

### Types & Interfaces
- `type_alias CHARS_PER_TOKEN` (L19)
- `type_alias DEFAULT_CLOUD_RATE_USD_PER_1K_TOKENS` (L30)
- `type_alias LOCAL_RATE_USD_PER_1K_TOKENS` (L32)

## [`src/app/adapters/llm/grounded_answerer.py`](../src/app/adapters/llm/grounded_answerer.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_escape_chunk_boundary_tags` | `_escape_chunk_boundary_tags(content: str) -> str` | L46 | 1 |
| `_render_chunk` | `_render_chunk(chunk: RetrievedChunk) -> str` | L66 | 1 |
| `build_messages` | `build_messages(question: str, chunks: list[RetrievedChunk]) -> list[dict[str, Any]]` | L74 | 5 |
| `empty_evidence_answer` | `empty_evidence_answer() -> GroundedAnswer` | L89 | 6 |
| `validate_grounded_answer` | `validate_grounded_answer(text: str, allowed_chunk_ids: set[str]) -> tuple[StopSignal, GroundedAnswer \| None, str]` | L98 | 6 |

### Types & Interfaces
- `type_alias INSTRUCTION` (L33)

## [`src/app/adapters/llm/ollama_agent.py`](../src/app/adapters/llm/ollama_agent.py)

### Classes
- **`class OllamaAgentLLM`** (L84)
  *`AgentLLMPort` backed by Ollama's OpenAI-compatible chat-completions API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_message_to_native` | `_message_to_native(message: AgentMessage) -> dict[str, Any]` | L48 | 2 |
| `_tool_to_native` | `_tool_to_native(tool: ToolSpec) -> dict[str, Any]` | L73 | 2 |
| `OllamaAgentLLM.__init__` | `__init__(self, base_url: str, model: str, timeout_seconds: float, max_output_tokens: int) -> None` | L87 | 2 |
| `OllamaAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L100 | 29 |
| `OllamaAgentLLM._create` | `_create(self, kwargs: dict[str, Any]) -> openai.types.chat.ChatCompletion` | L134 | 14 |
| `OllamaAgentLLM._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L140 | 8 |
| `OllamaAgentLLM._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L156 | 0 |
| `OllamaAgentLLM._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L163 | 0 |

### Types & Interfaces
- `type_alias _DUMMY_API_KEY` (L43)
- `type_alias _T` (L45)

## [`src/app/adapters/llm/ollama_classifier.py`](../src/app/adapters/llm/ollama_classifier.py)

### Classes
- **`class OllamaTriageClassifier`** (L127)
  *`TriageClassifierPort` backed by Ollama's OpenAI-compatible chat-completions API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_build_initial_messages` | `_build_initial_messages(ticket_text: str, metadata: TicketMetadata) -> list[dict[str, Any]]` | L110 | 2 |
| `OllamaTriageClassifier.__init__` | `__init__(self, base_url: str, model: str, timeout_seconds: float, max_output_tokens: int, recent_reports: RecentReportsPort, owners: dict[Source, str]) -> None` | L130 | 2 |
| `OllamaTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L146 | 65 |
| `OllamaTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L158 | 26 |
| `OllamaTriageClassifier._create` | `_create(self, kwargs: dict[str, Any]) -> openai.types.chat.ChatCompletion` | L207 | 14 |
| `OllamaTriageClassifier._dispatch_tool_round` | `_dispatch_tool_round(self, messages: list[dict[str, Any]], message: Any) -> Iterator[TriageEvent]` | L213 | 2 |
| `OllamaTriageClassifier._normalize_response` | `_normalize_response(self, choice: Any) -> tuple[StopSignal, TriageResult \| None, str]` | L250 | 6 |
| `OllamaTriageClassifier._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L261 | 8 |
| `OllamaTriageClassifier._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L277 | 0 |
| `OllamaTriageClassifier._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L284 | 0 |

### Types & Interfaces
- `type_alias _DUMMY_API_KEY` (L66)
- `type_alias _T` (L96)
- `type_alias STATIC_INSTRUCTION` (L103)

## [`src/app/adapters/llm/ollama_grounded_answerer.py`](../src/app/adapters/llm/ollama_grounded_answerer.py)

### Classes
- **`class OllamaGroundedAnswerer`** (L57)
  *`GroundedAnswererPort` backed by Ollama's OpenAI-compatible chat-completions API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `OllamaGroundedAnswerer.__init__` | `__init__(self, base_url: str, model: str, timeout_seconds: float, max_output_tokens: int) -> None` | L60 | 2 |
| `OllamaGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L73 | 50 |
| `OllamaGroundedAnswerer._create` | `_create(self, kwargs: dict[str, Any]) -> openai.types.chat.ChatCompletion` | L110 | 14 |
| `OllamaGroundedAnswerer._normalize_response` | `_normalize_response(self, choice: Any, allowed_chunk_ids: set[str]) -> tuple[StopSignal, GroundedAnswer \| None, str]` | L116 | 6 |
| `OllamaGroundedAnswerer._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L127 | 8 |
| `OllamaGroundedAnswerer._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L143 | 0 |
| `OllamaGroundedAnswerer._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L150 | 0 |

### Types & Interfaces
- `type_alias _DUMMY_API_KEY` (L43)
- `type_alias _T` (L54)

## [`src/app/adapters/llm/ollama_judge.py`](../src/app/adapters/llm/ollama_judge.py)

### Classes
- **`class OllamaJudgeLLM`** (L124)
  *`JudgePort` backed by Ollama's OpenAI-compatible chat-completions API.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_escape_tag_boundary` | `_escape_tag_boundary(content: str, tag: str) -> str` | L77 | 2 |
| `_render_untrusted` | `_render_untrusted(content: str, tag: str) -> str` | L89 | 2 |
| `_build_messages` | `_build_messages(rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> list[dict[str, Any]]` | L94 | 2 |
| `_validate_judge_verdict` | `_validate_judge_verdict(text: str) -> tuple[StopSignal, JudgeVerdict \| None, str]` | L112 | 2 |
| `OllamaJudgeLLM.__init__` | `__init__(self, base_url: str, model: str, timeout_seconds: float, max_output_tokens: int) -> None` | L127 | 2 |
| `OllamaJudgeLLM.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L140 | 47 |
| `OllamaJudgeLLM._create` | `_create(self, kwargs: dict[str, Any]) -> openai.types.chat.ChatCompletion` | L171 | 14 |
| `OllamaJudgeLLM._normalize_response` | `_normalize_response(self, choice: Any) -> tuple[StopSignal, JudgeVerdict \| None, str]` | L177 | 6 |
| `OllamaJudgeLLM._call_with_transport_retry` | `_call_with_transport_retry(self, make_call: Callable[[], _T]) -> _T` | L188 | 8 |
| `OllamaJudgeLLM._is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L204 | 0 |
| `OllamaJudgeLLM._log_call` | `_log_call(self, response: Any, latency_ms: float) -> None` | L211 | 0 |

### Types & Interfaces
- `type_alias _DUMMY_API_KEY` (L51)
- `type_alias _T` (L62)
- `type_alias _INSTRUCTION` (L64)

## [`src/app/adapters/llm/resilient.py`](../src/app/adapters/llm/resilient.py)

### Classes
- **`class ResilientTriageClassifier`** (L115)
  *`TriageClassifierPort` wrapper composing a `CircuitBreaker` and a fallback*
- **`class ResilientGroundedAnswerer`** (L167)
  *`GroundedAnswererPort` wrapper composing a `CircuitBreaker` and a fallback*
- **`class ResilientAgentLLM`** (L215)
  *`AgentLLMPort` wrapper composing a `CircuitBreaker` and a fallback `AgentLLMPort`*
- **`class ResilientJudge`** (L246)
  *`JudgePort` wrapper composing a `CircuitBreaker` and a fallback `JudgePort` around*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_mark_fallback_used` | `_mark_fallback_used() -> None` | L91 | 5 |
| `_mark_degraded_response` | `_mark_degraded_response(reason: str) -> None` | L100 | 1 |
| `ResilientTriageClassifier.__init__` | `__init__(self, primary: TriageClassifierPort, fallback: TriageClassifierPort, breaker: CircuitBreaker) -> None` | L121 | 2 |
| `ResilientTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L131 | 64 |
| `ResilientTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L146 | 25 |
| `ResilientGroundedAnswerer.__init__` | `__init__(self, primary: GroundedAnswererPort, fallback: GroundedAnswererPort, breaker: CircuitBreaker) -> None` | L179 | 2 |
| `ResilientGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L189 | 49 |
| `ResilientAgentLLM.__init__` | `__init__(self, primary: AgentLLMPort, fallback: AgentLLMPort, breaker: CircuitBreaker) -> None` | L220 | 2 |
| `ResilientAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L230 | 28 |
| `ResilientJudge.__init__` | `__init__(self, primary: JudgePort, fallback: JudgePort, breaker: CircuitBreaker) -> None` | L251 | 2 |
| `ResilientJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L261 | 46 |

## [`src/app/adapters/llm/retry.py`](../src/app/adapters/llm/retry.py)

### Classes
- **`class StopSignal`** (L37)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `coerce_tool_args` | `coerce_tool_args(raw_args: dict[str, Any]) -> dict[str, str \| int]` | L44 | 3 |
| `summarize` | `summarize(text: str, max_chars: int) -> str` | L51 | 3 |
| `validate_triage_result` | `validate_triage_result(text: str) -> tuple[StopSignal, TriageResult \| None, str]` | L57 | 2 |
| `call_with_transport_retry` | `call_with_transport_retry(make_call: Callable[[], T]) -> T` | L66 | 10 |

### Types & Interfaces
- `type_alias MAX_TOOL_ROUNDS` (L25)
- `type_alias MAX_TRANSPORT_ATTEMPTS` (L26)
- `type_alias MAX_VALIDATION_ATTEMPTS` (L27)
- `type_alias TRANSPORT_BACKOFF_BASE_SECONDS` (L28)
- `type_alias TOOL_ROUND_LIMIT_INSTRUCTION` (L29)
- `type_alias FEEDBACK_TRUNCATED` (L33)
- `type_alias FEEDBACK_REFUSED` (L34)

## [`src/app/adapters/llm/rolling_budget_tracker.py`](../src/app/adapters/llm/rolling_budget_tracker.py)

### Classes
- **`class RollingBudgetTracker`** (L55)
  *Tracks cumulative estimated spend per opaque `tenant_id` against one configured*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `RollingBudgetTracker.__init__` | `__init__(self, rolling_budget_usd: float) -> None` | L61 | 2 |
| `RollingBudgetTracker.check_and_reserve` | `check_and_reserve(self, tenant_id: str, estimated_cost_usd: float) -> None` | L66 | 8 |

## [`src/app/adapters/llm/tools.py`](../src/app/adapters/llm/tools.py)

### Classes
- **`class LookupRecentReportsArgs`** (L17)
- **`class GetSourceOwnerArgs`** (L22)
- **`class ToolDispatcher`** (L36)
  *Validates and dispatches the two allowlisted LLM tool calls.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_format_reports` | `_format_reports(reports: list[BugReportRead]) -> str` | L26 | 1 |
| `_truncate` | `_truncate(text: str) -> str` | L32 | 2 |
| `ToolDispatcher.__init__` | `__init__(self, recent_reports: RecentReportsPort, owners: dict[Source, str]) -> None` | L45 | 2 |
| `ToolDispatcher.invoke` | `invoke(self, name: str, raw_args: dict[str, object]) -> str` | L51 | 11 |
| `ToolDispatcher._lookup_recent_reports` | `_lookup_recent_reports(self, raw_args: dict[str, object]) -> str` | L58 | 1 |
| `ToolDispatcher._get_source_owner` | `_get_source_owner(self, raw_args: dict[str, object]) -> str` | L66 | 1 |

### Types & Interfaces
- `type_alias MAX_TOOL_RESULT_CHARS` (L14)

## [`src/app/adapters/mcp/client_adapter.py`](../src/app/adapters/mcp/client_adapter.py)

### Classes
- **`class McpToolExecutorAdapter`** (L95)
  *`ToolExecutorPort` backed by a real MCP server over Streamable HTTP.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_tool_to_spec` | `_tool_to_spec(tool: Tool) -> ToolSpec` | L45 | 5 |
| `_result_text` | `_result_text(result: CallToolResult) -> str` | L57 | 2 |
| `_is_transport_failure` | `_is_transport_failure(exc: BaseException) -> bool` | L71 | 3 |
| `_leaf_exception_name` | `_leaf_exception_name(exc: BaseException) -> str` | L86 | 1 |
| `McpToolExecutorAdapter.__init__` | `__init__(self, base_url: str) -> None` | L98 | 2 |
| `McpToolExecutorAdapter.list_tools` | `list_tools(self) -> list[ToolSpec]` | L101 | 7 |
| `McpToolExecutorAdapter.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L116 | 19 |
| `McpToolExecutorAdapter._run` | `_run(self, call: Callable[[], Awaitable[_T]]) -> _T` | L138 | 2 |

### Types & Interfaces
- `type_alias _T` (L36)
- `type_alias _DEFAULT_DESTRUCTIVE_WHEN_UNANNOTATED` (L42)

## [`src/app/adapters/mcp/server.py`](../src/app/adapters/mcp/server.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_retriever` | `_retriever() -> Iterator[RetrieverPort]` | L56 | 6 |
| `_report_repository` | `_report_repository() -> Iterator[ReportRepository]` | L85 | 1 |
| `_truncate_snippet` | `_truncate_snippet(content: str) -> str` | L97 | 1 |
| `_validate_limit` | `_validate_limit(limit: int) -> None` | L103 | 1 |
| `_search` | `_search(query: str, limit: int, source_type: Literal['incident', 'runbook']) -> dict[str, object]` | L108 | 2 |
| `search_incidents` | `search_incidents(query: str, limit: int) -> dict[str, object]` | L149 | 5 |
| `get_runbook_steps` | `get_runbook_steps(topic: str, limit: int) -> dict[str, object]` | L164 | 1 |
| `_parse_report_id` | `_parse_report_id(report_id: str) -> uuid.UUID` | L174 | 1 |
| `propose_ticket_update` | `propose_ticket_update(report_id: str, new_status: str) -> dict[str, object]` | L192 | 4 |
| `_aggregate_session` | `_aggregate_session() -> Iterator[Session]` | L211 | 1 |
| `health_summary` | `health_summary() -> dict[str, object]` | L233 | 2 |

### Types & Interfaces
- `type_alias _MAX_RESULT_ITEMS` (L48)
- `type_alias _MAX_SNIPPET_CHARS` (L51)
- `type_alias _TRUNCATION_MARKER` (L52)
- `type_alias _ALLOWED_NEW_STATUS` (L171)

## [`src/app/adapters/observability/instrumented.py`](../src/app/adapters/observability/instrumented.py)

### Classes
- **`class InstrumentedTriageClassifier`** (L246)
  *`TriageClassifierPort` wrapper tracing `classify`/`classify_stream` as a*
- **`class InstrumentedGroundedAnswerer`** (L328)
  *`GroundedAnswererPort` wrapper tracing `answer` as a `"knowledge.answer"` span.*
- **`class InstrumentedAgentLLM`** (L377)
  *`AgentLLMPort` wrapper tracing `step` as an `"agent.step"` span. Uses the real*
- **`class InstrumentedJudge`** (L434)
  *`JudgePort` wrapper tracing `judge` as an `"eval.judge"` span. Token/cost are*
- **`class InstrumentedRetriever`** (L487)
  *`RetrieverPort` wrapper tracing `retrieve` as a `"retrieval"` span (task 2.3,*
- **`class InstrumentedToolExecutor`** (L537)
  *`ToolExecutorPort` wrapper tracing `execute` as a `"tool-call"` span (task 2.3,*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_traced_call` | `_traced_call(tracer: Tracer, span_name: str, settings: Settings) -> Iterator[Span]` | L98 | 7 |
| `_record_success` | `_record_success(span: Span, settings: Settings) -> None` | L194 | 5 |
| `_render_tool_calls` | `_render_tool_calls(step: AgentStep) -> str` | L236 | 1 |
| `InstrumentedTriageClassifier.__init__` | `__init__(self, wrapped: TriageClassifierPort, tracer: Tracer, settings: Settings) -> None` | L253 | 2 |
| `InstrumentedTriageClassifier._output_text` | `_output_text(self, result: TriageResult) -> str` | L272 | 2 |
| `InstrumentedTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L275 | 64 |
| `InstrumentedTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L298 | 25 |
| `InstrumentedGroundedAnswerer.__init__` | `__init__(self, wrapped: GroundedAnswererPort, tracer: Tracer, settings: Settings) -> None` | L335 | 2 |
| `InstrumentedGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L354 | 49 |
| `InstrumentedAgentLLM.__init__` | `__init__(self, wrapped: AgentLLMPort, tracer: Tracer, settings: Settings) -> None` | L386 | 2 |
| `InstrumentedAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L405 | 28 |
| `InstrumentedJudge.__init__` | `__init__(self, wrapped: JudgePort, tracer: Tracer, settings: Settings) -> None` | L440 | 2 |
| `InstrumentedJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L459 | 46 |
| `InstrumentedRetriever.__init__` | `__init__(self, wrapped: RetrieverPort, tracer: Tracer, settings: Settings) -> None` | L501 | 2 |
| `InstrumentedRetriever.retrieve` | `retrieve(self, query: SearchQuery) -> list[RetrievedChunk]` | L520 | 19 |
| `InstrumentedToolExecutor.__init__` | `__init__(self, wrapped: ToolExecutorPort, tracer: Tracer, settings: Settings) -> None` | L558 | 2 |
| `InstrumentedToolExecutor.list_tools` | `list_tools(self) -> list[ToolSpec]` | L577 | 7 |
| `InstrumentedToolExecutor.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L580 | 18 |

## [`src/app/adapters/observability/middleware.py`](../src/app/adapters/observability/middleware.py)

### Classes
- **`class TracingMiddleware`** (L118)
  *Pure ASGI middleware opening one root span per HTTP request and returning its trace*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_build_fallback_safe_tracer` | `_build_fallback_safe_tracer() -> Tracer` | L96 | 1 |
| `TracingMiddleware.__init__` | `__init__(self, app: ASGIApp, tracer: Tracer \| None) -> None` | L123 | 2 |
| `TracingMiddleware.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L127 | 0 |

### Types & Interfaces
- `type_alias _SPAN_NAME` (L92)
- `type_alias _TRACE_ID_HEADER` (L93)

## [`src/app/adapters/observability/tracing.py`](../src/app/adapters/observability/tracing.py)

### Classes
- **`class TracerProviderBundle`** (L31)
  *A configured `TracerProvider` plus whatever a caller needs to inspect it without*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `build_tracer_provider` | `build_tracer_provider(settings: Settings) -> TracerProviderBundle` | L48 | 6 |

## [`src/app/adapters/pg_recent_reports.py`](../src/app/adapters/pg_recent_reports.py)

### Classes
- **`class PgRecentReportsRepository`** (L9)
  *RecentReportsPort on PostgreSQL.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `PgRecentReportsRepository.__init__` | `__init__(self, session: Session) -> None` | L16 | 2 |
| `PgRecentReportsRepository.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L19 | 8 |
| `PgRecentReportsRepository._list_recent` | `_list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L22 | 1 |

## [`src/app/adapters/pg_repository.py`](../src/app/adapters/pg_repository.py)

### Classes
- **`class PgReportRepository`** (L41)
  *ReportRepository on PostgreSQL.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_guarded` | `_guarded(call: Callable[[], T]) -> T` | L14 | 9 |
| `_to_read` | `_to_read(row: BugReportRow) -> BugReportRead` | L25 | 5 |
| `PgReportRepository.__init__` | `__init__(self, session: Session) -> None` | L49 | 2 |
| `PgReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L52 | 23 |
| `PgReportRepository._add` | `_add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L55 | 1 |
| `PgReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L84 | 79 |
| `PgReportRepository.update_status` | `update_status(self, report_id: UUID, status: Status) -> BugReportRead \| None` | L88 | 4 |
| `PgReportRepository._update_status` | `_update_status(self, report_id: UUID, status: Status) -> BugReportRead \| None` | L91 | 1 |
| `PgReportRepository.commit` | `commit(self) -> None` | L101 | 22 |

## [`src/app/adapters/retrieval/chunking.py`](../src/app/adapters/retrieval/chunking.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_content_hash` | `_content_hash(content: str) -> str` | L40 | 2 |
| `_runbook_sections` | `_runbook_sections(markdown: str) -> list[tuple[str, str]]` | L44 | 1 |
| `chunk_runbook` | `chunk_runbook(title: str, markdown: str) -> list[ChunkRecord]` | L74 | 5 |
| `_find_split_point` | `_find_split_point(text: str, start: int) -> int` | L107 | 1 |
| `_split_with_overlap` | `_split_with_overlap(text: str) -> list[str]` | L129 | 1 |
| `chunk_incident` | `chunk_incident(report: BugReportRead) -> list[ChunkRecord]` | L150 | 4 |

### Types & Interfaces
- `type_alias _HEADING_RE` (L29)
- `type_alias _MIN_CHUNK_CHARS` (L33)
- `type_alias _MAX_CHUNK_CHARS` (L34)
- `type_alias _OVERLAP_RATIO` (L35)
- `type_alias _PARAGRAPH_BREAK` (L36)
- `type_alias _SENTENCE_BREAK` (L37)

## [`src/app/adapters/retrieval/embeddings.py`](../src/app/adapters/retrieval/embeddings.py)

### Classes
- **`class OllamaEmbeddingAdapter`** (L120)
  *`EmbeddingPort` backed by Ollama's OpenAI-compatible embeddings API.*
- **`class OpenAIEmbeddingAdapter`** (L151)
  *`EmbeddingPort` backed by the real OpenAI embeddings API (not Ollama's compatible*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_ordered_vectors` | `_ordered_vectors(response: Any) -> list[list[float]]` | L46 | 1 |
| `_is_retryable_status_error` | `_is_retryable_status_error(exc: Exception) -> bool` | L54 | 0 |
| `_log_embedding_call` | `_log_embedding_call(provider: str, num_texts: int, response: Any, latency_ms: float) -> None` | L62 | 1 |
| `_embed_with_retry` | `_embed_with_retry(client: openai.OpenAI) -> list[list[float]]` | L74 | 2 |
| `OllamaEmbeddingAdapter.__init__` | `__init__(self, base_url: str, model: str, dim: int, timeout_seconds: float) -> None` | L123 | 2 |
| `OllamaEmbeddingAdapter.embed_query` | `embed_query(self, text: str) -> list[float]` | L136 | 13 |
| `OllamaEmbeddingAdapter.embed_documents` | `embed_documents(self, texts: list[str]) -> list[list[float]]` | L139 | 4 |
| `OllamaEmbeddingAdapter._embed` | `_embed(self, texts: list[str]) -> list[list[float]]` | L142 | 6 |
| `OpenAIEmbeddingAdapter.__init__` | `__init__(self, api_key: SecretStr, model: str, dim: int, timeout_seconds: float) -> None` | L155 | 2 |
| `OpenAIEmbeddingAdapter.embed_query` | `embed_query(self, text: str) -> list[float]` | L168 | 13 |
| `OpenAIEmbeddingAdapter.embed_documents` | `embed_documents(self, texts: list[str]) -> list[list[float]]` | L171 | 4 |
| `OpenAIEmbeddingAdapter._embed` | `_embed(self, texts: list[str]) -> list[list[float]]` | L174 | 6 |

### Types & Interfaces
- `type_alias _DUMMY_API_KEY` (L43)

## [`src/app/adapters/retrieval/pg_hybrid_retriever.py`](../src/app/adapters/retrieval/pg_hybrid_retriever.py)

### Classes
- **`class PgHybridRetriever`** (L45)
  *`RetrieverPort` on PostgreSQL: `tsvector`/`plainto_tsquery` lexical channel,*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `PgHybridRetriever.__init__` | `__init__(self, session: Session, embedder: EmbeddingPort) -> None` | L53 | 2 |
| `PgHybridRetriever.retrieve` | `retrieve(self, query: SearchQuery) -> list[RetrievedChunk]` | L57 | 20 |
| `PgHybridRetriever._retrieve` | `_retrieve(self, query: SearchQuery) -> list[RetrievedChunk]` | L60 | 1 |
| `PgHybridRetriever._lexical_candidates` | `_lexical_candidates(self, query_text: str, source_type: str \| None, candidate_pool: int) -> list[str]` | L77 | 1 |
| `PgHybridRetriever._vector_candidates` | `_vector_candidates(self, query_vector: list[float], source_type: str \| None, candidate_pool: int) -> list[str]` | L95 | 1 |
| `PgHybridRetriever._source_type_conditions` | `_source_type_conditions(source_type: str \| None) -> list[ColumnElement[bool]]` | L115 | 2 |
| `PgHybridRetriever._fetch_chunks` | `_fetch_chunks(self, fused_ids: list[str]) -> list[RetrievedChunk]` | L124 | 1 |

### Types & Interfaces
- `type_alias _MIN_CANDIDATE_POOL` (L41)
- `type_alias _CANDIDATE_POOL_MULTIPLIER` (L42)

## [`src/app/adapters/retrieval/pg_knowledge_index.py`](../src/app/adapters/retrieval/pg_knowledge_index.py)

### Classes
- **`class PgKnowledgeIndexRepository`** (L30)
  *`KnowledgeIndexPort` on PostgreSQL.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `PgKnowledgeIndexRepository.__init__` | `__init__(self, session: Session) -> None` | L38 | 2 |
| `PgKnowledgeIndexRepository.get_document_hash` | `get_document_hash(self, document_id: str) -> str \| None` | L41 | 10 |
| `PgKnowledgeIndexRepository._get_document_hash` | `_get_document_hash(self, document_id: str) -> str \| None` | L44 | 1 |
| `PgKnowledgeIndexRepository.replace_document_chunks` | `replace_document_chunks(self, document_id: str, source_type: str, doc_hash: str, chunks: list[ChunkRecord], embedding_model: str) -> None` | L51 | 12 |
| `PgKnowledgeIndexRepository._replace_document_chunks` | `_replace_document_chunks(self, document_id: str, source_type: str, doc_hash: str, chunks: list[ChunkRecord], embedding_model: str) -> None` | L65 | 1 |
| `PgKnowledgeIndexRepository.delete_documents_not_in` | `delete_documents_not_in(self, source_type: str, document_ids: set[str]) -> None` | L122 | 7 |
| `PgKnowledgeIndexRepository._delete_documents_not_in` | `_delete_documents_not_in(self, source_type: str, document_ids: set[str]) -> None` | L125 | 1 |

## [`src/app/adapters/retrieval/rrf.py`](../src/app/adapters/retrieval/rrf.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fuse` | `fuse(bm25_ids: list[str], vector_ids: list[str], k: int) -> list[str]` | L12 | 6 |

## [`src/app/adapters/security/guardrailed.py`](../src/app/adapters/security/guardrailed.py)

### Classes
- **`class GuardrailedTriageClassifier`** (L130)
  *`TriageClassifierPort` wrapper rejecting a direct-injection attempt in*
- **`class GuardrailedGroundedAnswerer`** (L199)
  *`GroundedAnswererPort` wrapper rejecting a direct-injection attempt in `question`*
- **`class GuardrailedAgentLLM`** (L235)
  *`AgentLLMPort` wrapper rejecting a direct-injection attempt in the newest message*
- **`class GuardrailedJudge`** (L279)
  *`JudgePort` wrapper rejecting a direct-injection attempt in `input_text` (task*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `GuardrailedTriageClassifier.__init__` | `__init__(self, wrapped: TriageClassifierPort, settings: Settings) -> None` | L143 | 2 |
| `GuardrailedTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L155 | 64 |
| `GuardrailedTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L173 | 25 |
| `GuardrailedGroundedAnswerer.__init__` | `__init__(self, wrapped: GroundedAnswererPort, settings: Settings) -> None` | L208 | 2 |
| `GuardrailedGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L220 | 49 |
| `GuardrailedAgentLLM.__init__` | `__init__(self, wrapped: AgentLLMPort, settings: Settings) -> None` | L249 | 2 |
| `GuardrailedAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L261 | 28 |
| `GuardrailedJudge.__init__` | `__init__(self, wrapped: JudgePort, settings: Settings) -> None` | L289 | 2 |
| `GuardrailedJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L301 | 46 |

## [`src/app/adapters/security/injection_guard.py`](../src/app/adapters/security/injection_guard.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_normalize_for_matching` | `_normalize_for_matching(text: str) -> str` | L108 | 1 |
| `check_for_injection` | `check_for_injection(text: str, max_chars: int) -> None` | L116 | 17 |

### Types & Interfaces
- `type_alias _INSTRUCTION_OVERRIDE_PATTERN` (L83)
- `type_alias _SYSTEM_PROMPT_EXTRACTION_PATTERN` (L88)
- `type_alias _COMMAND_INVOCATION_PATTERN` (L93)

## [`src/app/adapters/security/output_guard.py`](../src/app/adapters/security/output_guard.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_contains_system_prompt_leak` | `_contains_system_prompt_leak(output_text: str, system_prompt: str \| None, min_leak_chars: int) -> bool` | L52 | 3 |
| `guard_output` | `guard_output(text: str, system_prompt: str \| None, min_leak_chars: int) -> str` | L85 | 9 |

### Types & Interfaces
- `type_alias _MIN_LEAK_WINDOW` (L42)
- `type_alias _LEAK_PLACEHOLDER` (L49)

## [`src/app/adapters/security/redaction.py`](../src/app/adapters/security/redaction.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_luhn_valid` | `_luhn_valid(digits: str) -> bool` | L51 | 1 |
| `_redact_card_candidate` | `_redact_card_candidate(match: re.Match[str]) -> str` | L67 | 0 |
| `redact` | `redact(text: str) -> str` | L75 | 18 |

### Types & Interfaces
- `type_alias _SECRET_PATTERN` (L27)
- `type_alias _EMAIL_PATTERN` (L35)
- `type_alias _PHONE_PATTERN` (L40)
- `type_alias _CARD_CANDIDATE_PATTERN` (L48)

## [`src/app/api/agents.py`](../src/app/api/agents.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `tool_execution_transport_error_handler` | `tool_execution_transport_error_handler(request: Request, exc: Exception) -> JSONResponse` | L54 | 0 |
| `_build_provider_choices` | `_build_provider_choices(settings: Settings) -> tuple[_ProviderChoice, _ProviderChoice]` | L88 | 3 |
| `get_agent_llm` | `get_agent_llm(request: Request) -> Iterator[AgentLLMPort]` | L110 | 0 |
| `get_tool_executor` | `get_tool_executor(request: Request) -> Iterator[ToolExecutorPort]` | L159 | 0 |
| `get_agent_limits` | `get_agent_limits() -> tuple[int, int]` | L181 | 0 |
| `_to_response` | `_to_response(state: AgentState) -> AgentRunResponse` | L194 | 2 |
| `start_agent_triage` | `start_agent_triage(report_id: UUID, repo: Repo, llm: AgentLLM, tools: ToolExecutor, limits: AgentLimits, body: AgentRunRequest) -> AgentRunResponse` | L213 | 0 |
| `approve_agent_triage` | `approve_agent_triage(report_id: UUID, run_id: UUID, body: ApproveRequest, llm: AgentLLM, tools: ToolExecutor, limits: AgentLimits) -> AgentRunResponse` | L245 | 0 |

### Types & Interfaces
- `type_alias _RUNS_LOCK` (L77)

## [`src/app/api/body_limit.py`](../src/app/api/body_limit.py)

### Classes
- **`class BodySizeLimitMiddleware`** (L8)
  *Pure ASGI middleware answering 413 for request bodies over `max_bytes`.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `BodySizeLimitMiddleware.__init__` | `__init__(self, app: ASGIApp, max_bytes: int) -> None` | L15 | 2 |
| `BodySizeLimitMiddleware.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L19 | 0 |
| `BodySizeLimitMiddleware._reject` | `_reject(self, send: Send) -> None` | L57 | 1 |

### Types & Interfaces
- `type_alias MAX_BODY_BYTES` (L3)
- `type_alias _BODY` (L5)

## [`src/app/api/bug_reports.py`](../src/app/api/bug_reports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_repository` | `get_repository() -> Iterator[ReportRepository]` | L21 | 1 |
| `storage_unavailable_handler` | `storage_unavailable_handler(request: Request, exc: Exception) -> JSONResponse` | L33 | 0 |
| `create_bug_report` | `create_bug_report(body: BugReportCreate, response: Response, repo: Repo) -> BugReportAccepted` | L51 | 0 |
| `read_bug_report` | `read_bug_report(report_id: UUID, repo: Repo) -> BugReportRead` | L72 | 0 |

## [`src/app/api/errors.py`](../src/app/api/errors.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `validation_error_handler` | `validation_error_handler(request: Request, exc: Exception) -> JSONResponse` | L10 | 0 |

### Types & Interfaces
- `type_alias _KEPT` (L7)

## [`src/app/api/health.py`](../src/app/api/health.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `health` | `health() -> HealthResponse` | L9 | 0 |

## [`src/app/api/knowledge.py`](../src/app/api/knowledge.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_retriever` | `get_retriever(request: Request) -> Iterator[RetrieverPort]` | L37 | 0 |
| `_build_provider_choices` | `_build_provider_choices(settings: Settings) -> tuple[_ProviderChoice, _ProviderChoice]` | L83 | 3 |
| `get_answerer` | `get_answerer(request: Request) -> Iterator[GroundedAnswererPort]` | L115 | 0 |
| `query_knowledge` | `query_knowledge(body: KnowledgeQuery, retriever: Retriever, answerer: Answerer) -> GroundedAnswer` | L181 | 0 |

## [`src/app/api/llm_wiring.py`](../src/app/api/llm_wiring.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_circuit_breaker` | `get_circuit_breaker(key: str) -> CircuitBreaker` | L55 | 5 |
| `get_rolling_budget_tracker` | `get_rolling_budget_tracker() -> RollingBudgetTracker` | L67 | 4 |
| `resolve_tenant_id` | `resolve_tenant_id(request: Request) -> str \| None` | L75 | 8 |
| `select_primary_and_fallback` | `select_primary_and_fallback(settings: Settings, anthropic_choice: T, ollama_choice: T) -> tuple[T, T]` | L87 | 5 |

## [`src/app/api/triage.py`](../src/app/api/triage.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_build_provider_choices` | `_build_provider_choices(settings: Settings, recent_reports: PgRecentReportsRepository) -> tuple[_ProviderChoice, _ProviderChoice]` | L45 | 3 |
| `get_classifier` | `get_classifier(request: Request) -> Iterator[TriageClassifierPort]` | L84 | 0 |
| `llm_error_handler` | `llm_error_handler(request: Request, exc: Exception) -> JSONResponse` | L159 | 0 |
| `_sse_frame` | `_sse_frame(event: TriageEvent) -> str` | L166 | 1 |
| `_sse_events` | `_sse_events(stream: Iterator[TriageEvent]) -> Iterator[str]` | L170 | 1 |
| `triage_report` | `triage_report(report_id: UUID, repo: Repo, classifier: Classifier) -> TriageResult` | L189 | 0 |
| `triage_report_stream` | `triage_report_stream(report_id: UUID, repo: Repo, classifier: Classifier) -> StreamingResponse` | L204 | 0 |

## [`src/app/core/config.py`](../src/app/core/config.py)

### Classes
- **`class Settings`** (L8)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_settings` | `get_settings() -> Settings` | L114 | 17 |
| `Settings._default_eval_judge_to_llm` | `_default_eval_judge_to_llm(self) -> 'Settings'` | L52 | 0 |

## [`src/app/db/base.py`](../src/app/db/base.py)

### Classes
- **`class Base`** (L4)

## [`src/app/db/migrations/env.py`](../src/app/db/migrations/env.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `run_migrations_offline` | `run_migrations_offline() -> None` | L15 | 1 |
| `run_migrations_online` | `run_migrations_online() -> None` | L26 | 1 |

## [`src/app/db/migrations/versions/0001_create_bug_reports.py`](../src/app/db/migrations/versions/0001_create_bug_reports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `upgrade` | `upgrade() -> None` | L19 | 1 |
| `downgrade` | `downgrade() -> None` | L46 | 0 |

## [`src/app/db/migrations/versions/0002_knowledge_chunks.py`](../src/app/db/migrations/versions/0002_knowledge_chunks.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `upgrade` | `upgrade() -> None` | L23 | 1 |
| `downgrade` | `downgrade() -> None` | L74 | 0 |

### Types & Interfaces
- `type_alias _EMBEDDING_DIM` (L20)

## [`src/app/db/models.py`](../src/app/db/models.py)

### Classes
- **`class BugReportRow`** (L24)
  *Table row of a bug report. Kind, source and status are plain strings (no native enums).*
- **`class KnowledgeDocumentRow`** (L50)
  *Table row of an indexed document (one per incident or runbook).*
- **`class KnowledgeChunkRow`** (L69)
  *Table row of one chunk of an indexed document, carrying both its lexical (`tsv`) and*

### Types & Interfaces
- `type_alias _EMBEDDING_DIM` (L21)

## [`src/app/db/session.py`](../src/app/db/session.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_engine` | `get_engine() -> Engine` | L10 | 4 |
| `get_session_factory` | `get_session_factory() -> sessionmaker[Session]` | L18 | 8 |

## [`src/app/main.py`](../src/app/main.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `lifespan` | `lifespan(app: FastAPI) -> AsyncIterator[None]` | L21 | 1 |

## [`src/app/models/agent.py`](../src/app/models/agent.py)

### Classes
- **`class StopReason`** (L8)
- **`class ToolSpec`** (L16)
  *What a tool looks like to the loop and to the model: its name, its argument*
- **`class ToolResult`** (L29)
  *What a tool call returns: already-formatted, already-truncated text, and*
- **`class AgentStepRecord`** (L40)
  *One step of a run's history. `tool_name`/`tool_arguments` are None for a*
- **`class PendingApproval`** (L53)
  *A destructive call the run has paused on, awaiting human approval.*
- **`class AgentState`** (L62)
  *A run's mutable state while the loop is executing.*
- **`class AgentRunRequest`** (L76)
  *Body of `POST /bug-reports/{report_id}/agent-triage`.*
- **`class AgentRunResponse`** (L88)
  *What both the start and the approve endpoints return: the run's identity,*
- **`class ApproveRequest`** (L103)
  *Body of `POST /bug-reports/{report_id}/agent-triage/{run_id}/approve`.*
- **`class AgentMessage`** (L111)
  *One message in the conversation an `AgentLLMPort` step is given.*
- **`class TokenUsage`** (L132)
  *Token cost of a single `AgentLLMPort.step` call.*
- **`class ToolCallRequest`** (L141)
  *One tool call the model asked for in a step. `call_id` lets the matching*
- **`class AgentStep`** (L154)
  *What `AgentLLMPort.step` returns: either one or more tool calls to make, or*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `AgentStep._exactly_one_outcome` | `_exactly_one_outcome(self) -> 'AgentStep'` | L166 | 0 |

## [`src/app/models/bug_report.py`](../src/app/models/bug_report.py)

### Classes
- **`class Kind`** (L7)
- **`class Source`** (L12)
- **`class Status`** (L23)
- **`class BugReportCreate`** (L28)
- **`class BugReportRead`** (L51)
- **`class BugReportAccepted`** (L57)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `BugReportCreate._reject_nul` | `_reject_nul(cls, value: str \| None) -> str \| None` | L44 | 0 |

## [`src/app/models/health.py`](../src/app/models/health.py)

### Classes
- **`class HealthResponse`** (L6)

## [`src/app/models/judge.py`](../src/app/models/judge.py)

### Classes
- **`class JudgeVerdict`** (L6)
  *A structured, binary verdict from an LLM judge grading one case against a rubric.*

## [`src/app/models/knowledge.py`](../src/app/models/knowledge.py)

### Classes
- **`class SearchFilter`** (L6)
  *Metadata pre-filter applied inside the retrieval query itself, before any `LIMIT`.*
- **`class SearchQuery`** (L16)
  *A retrieval request: free-text `text`, how many fused results to return, and filters.*
- **`class RetrievedChunk`** (L24)
  *One chunk returned by `RetrieverPort.retrieve`, already fused and ranked.*
- **`class Citation`** (L35)
  *A single claim-to-evidence link inside a `GroundedAnswer`.*
- **`class GroundedAnswer`** (L44)
  *The answer a `GroundedAnswererPort` returns: text, its citations, and whether the*
- **`class KnowledgeQuery`** (L56)
  *`POST /knowledge/query`'s request body (`design.md` Decision 10).*
- **`class ChunkRecord`** (L64)
  *One chunk produced by a chunker, ready to be embedded and indexed.*

## [`src/app/models/triage.py`](../src/app/models/triage.py)

### Classes
- **`class TicketMetadata`** (L9)
  *Trusted, already-known structured fields about a ticket.*
- **`class TriageCategory`** (L20)
- **`class Severity`** (L28)
- **`class TriageResult`** (L35)
- **`class TriageEventKind`** (L54)
- **`class TriageEvent`** (L62)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `TriageResult._critical_needs_confidence` | `_critical_needs_confidence(self) -> 'TriageResult'` | L48 | 0 |

## [`src/app/ports.py`](../src/app/ports.py)

### Classes
- **`class StorageUnavailable`** (L17)
  *The report store is unreachable or failed; the message never carries report content.*
- **`class LLMContractError`** (L21)
  *Structured-output/business-invariant validation of the LLM's response failed after*
- **`class LLMTransportError`** (L26)
  *The LLM transport call failed: either a non-retryable error (e.g. 401/403), or a*
- **`class ToolExecutionTransportError`** (L32)
  *The underlying plumbing a tool call depends on (e.g. the MCP server) is unreachable or*
- **`class BudgetExceededError`** (L39)
  *A call through an LLM-shaped port was rejected before the underlying provider was*
- **`class PromptInjectionError`** (L47)
  *A direct-prompt-injection input guard rejected text before any provider call was*
- **`class ReportRepository`** (L55)
- **`class TriageClassifierPort`** (L82)
- **`class RecentReportsPort`** (L105)
- **`class RetrieverPort`** (L113)
- **`class EmbeddingPort`** (L122)
- **`class KnowledgeIndexPort`** (L137)
- **`class GroundedAnswererPort`** (L168)
- **`class JudgePort`** (L179)
- **`class AgentLLMPort`** (L192)
- **`class ToolExecutorPort`** (L204)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `ReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L56 | 23 |
| `ReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L65 | 80 |
| `ReportRepository.update_status` | `update_status(self, report_id: UUID, status: Status) -> BugReportRead \| None` | L69 | 4 |
| `ReportRepository.commit` | `commit(self) -> None` | L77 | 22 |
| `TriageClassifierPort.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L83 | 65 |
| `TriageClassifierPort.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L93 | 26 |
| `RecentReportsPort.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L106 | 8 |
| `RetrieverPort.retrieve` | `retrieve(self, query: SearchQuery) -> list[RetrievedChunk]` | L114 | 20 |
| `EmbeddingPort.embed_query` | `embed_query(self, text: str) -> list[float]` | L123 | 13 |
| `EmbeddingPort.embed_documents` | `embed_documents(self, texts: list[str]) -> list[list[float]]` | L129 | 4 |
| `KnowledgeIndexPort.get_document_hash` | `get_document_hash(self, document_id: str) -> str \| None` | L138 | 10 |
| `KnowledgeIndexPort.replace_document_chunks` | `replace_document_chunks(self, document_id: str, source_type: str, doc_hash: str, chunks: list[ChunkRecord], embedding_model: str) -> None` | L144 | 12 |
| `KnowledgeIndexPort.delete_documents_not_in` | `delete_documents_not_in(self, source_type: str, document_ids: set[str]) -> None` | L160 | 7 |
| `GroundedAnswererPort.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L169 | 50 |
| `JudgePort.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L180 | 47 |
| `AgentLLMPort.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L193 | 29 |
| `ToolExecutorPort.list_tools` | `list_tools(self) -> list[ToolSpec]` | L205 | 8 |
| `ToolExecutorPort.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L214 | 19 |

## [`src/app/services/agent_runner.py`](../src/app/services/agent_runner.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_normalize_args` | `_normalize_args(arguments: dict[str, object]) -> str` | L21 | 1 |
| `_escape_tool_result_boundary_tags` | `_escape_tool_result_boundary_tags(content: str) -> str` | L42 | 1 |
| `_untrusted_tool_content` | `_untrusted_tool_content(tool_name: str, content: str) -> str` | L58 | 3 |
| `_opening_message` | `_opening_message(report_id: UUID) -> AgentMessage` | L79 | 2 |
| `_rebuild_messages` | `_rebuild_messages(report_id: UUID, steps: list[AgentStepRecord]) -> list[AgentMessage]` | L88 | 1 |
| `run` | `run(report_id: UUID, llm: AgentLLMPort, tools: ToolExecutorPort, repo: ReportRepository, max_steps: int, max_total_tokens: int) -> AgentState \| None` | L124 | 32 |
| `resume` | `resume(state: AgentState, approved: bool, llm: AgentLLMPort, tools: ToolExecutorPort, max_steps: int, max_total_tokens: int) -> AgentState` | L151 | 7 |
| `_run_loop` | `_run_loop(state: AgentState, messages: list[AgentMessage], llm: AgentLLMPort, tools: ToolExecutorPort, tool_specs: list[ToolSpec], max_steps: int, max_total_tokens: int) -> AgentState` | L253 | 2 |
| `_repeated_too_many_times` | `_repeated_too_many_times(state: AgentState, tool_name: str, arguments: dict[str, object]) -> bool` | L327 | 1 |
| `_finish_under_exhausted_budget` | `_finish_under_exhausted_budget(state: AgentState, llm: AgentLLMPort, messages: list[AgentMessage]) -> None` | L343 | 1 |
| `_fallback_summary` | `_fallback_summary(state: AgentState) -> str` | L358 | 1 |

### Types & Interfaces
- `type_alias _MAX_IDENTICAL_CALL_ATTEMPTS` (L18)
- `type_alias DEFAULT_MAX_STEPS` (L27)
- `type_alias DEFAULT_MAX_TOTAL_TOKENS` (L30)
- `type_alias _TOOL_RESULT_INSTRUCTION` (L33)

## [`src/app/services/indexing.py`](../src/app/services/indexing.py)

### Classes
- **`class IndexSource`** (L40)
  *Everything currently present in one source: its fixed `source_type` and the*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_document_hash` | `_document_hash(raw_content: str) -> str` | L54 | 1 |
| `index_all` | `index_all(sources: Iterable[IndexSource], chunker: Chunker, embedder: Embedder, index_port: KnowledgeIndexPort, embedding_model: str) -> None` | L58 | 5 |

## [`src/app/services/ingest.py`](../src/app/services/ingest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `ingest` | `ingest(repo: ReportRepository, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L5 | 12 |

## [`src/app/services/knowledge.py`](../src/app/services/knowledge.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `ask` | `ask(question: str, filters: SearchFilter, top_k: int, retriever: RetrieverPort, answerer: GroundedAnswererPort) -> GroundedAnswer` | L5 | 4 |

## [`src/app/services/retrieval.py`](../src/app/services/retrieval.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `get_report` | `get_report(repo: ReportRepository, report_id: UUID) -> BugReportRead \| None` | L7 | 3 |

## [`src/app/services/triage.py`](../src/app/services/triage.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_ticket_text` | `_ticket_text(report: BugReportRead) -> str` | L9 | 2 |
| `_ticket_metadata` | `_ticket_metadata(report: BugReportRead) -> TicketMetadata` | L16 | 2 |
| `run_triage` | `run_triage(repo: ReportRepository, classifier: TriageClassifierPort, report_id: UUID) -> TriageResult \| None` | L22 | 3 |
| `run_triage_stream` | `run_triage_stream(repo: ReportRepository, classifier: TriageClassifierPort, report_id: UUID) -> Iterator[TriageEvent] \| None` | L37 | 3 |
| `_stream_events` | `_stream_events(classifier: TriageClassifierPort, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L62 | 1 |

## [`tests/conftest.py`](../tests/conftest.py)

### Types & Interfaces
- `type_alias _COMMON` (L13)

## [`tests/fakes.py`](../tests/fakes.py)

### Classes
- **`class InMemoryReportRepository`** (L48)
- **`class FakeTriageClassifier`** (L98)
  *`TriageClassifierPort` double scripted by two independent, orthogonal inputs.*
- **`class InMemoryKnowledgeIndexRepository`** (L193)
  *`KnowledgeIndexPort` double over plain dicts: no DB, no transaction, no real failure*
- **`class FakeEmbeddingAdapter`** (L247)
  *`EmbeddingPort` double with no network call: a deterministic, content-derived*
- **`class FakeRetriever`** (L284)
  *`RetrieverPort` double over a fixed, in-memory list of `RetrievedChunk` fixtures.*
- **`class FakeGroundedAnswerer`** (L313)
  *`GroundedAnswererPort` double scripted by `outcomes`, consumed in order and capped at*
- **`class FakeAgentLLM`** (L371)
  *`AgentLLMPort` double scripted by a fixed sequence of `AgentStep` outcomes, consumed*
- **`class FakeToolExecutor`** (L393)
  *`ToolExecutorPort` double over a fixed `ToolSpec` list and a dict of scripted*
- **`class FakeJudgeLLM`** (L422)
  *`JudgePort` double scripted by a fixed sequence of `JudgeVerdict` outcomes, consumed*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `InMemoryReportRepository.__init__` | `__init__(self) -> None` | L49 | 2 |
| `InMemoryReportRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L54 | 23 |
| `InMemoryReportRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L72 | 79 |
| `InMemoryReportRepository.update_status` | `update_status(self, report_id: UUID, status: Status) -> BugReportRead \| None` | L75 | 4 |
| `InMemoryReportRepository.commit` | `commit(self) -> None` | L84 | 22 |
| `InMemoryReportRepository.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L87 | 8 |
| `FakeTriageClassifier.__init__` | `__init__(self, outcomes: Sequence[TriageResult \| Literal['invalid']], tool_turns: Sequence[ScriptedTurn], recent_reports: RecentReportsPort \| None, owners: dict[Source, str] \| None) -> None` | L119 | 2 |
| `FakeTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L137 | 65 |
| `FakeTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L147 | 26 |
| `InMemoryKnowledgeIndexRepository.__init__` | `__init__(self) -> None` | L204 | 2 |
| `InMemoryKnowledgeIndexRepository.get_document_hash` | `get_document_hash(self, document_id: str) -> str \| None` | L210 | 10 |
| `InMemoryKnowledgeIndexRepository.chunks_for` | `chunks_for(self, document_id: str) -> list[ChunkRecord]` | L213 | 4 |
| `InMemoryKnowledgeIndexRepository.replace_document_chunks` | `replace_document_chunks(self, document_id: str, source_type: str, doc_hash: str, chunks: list[ChunkRecord], embedding_model: str) -> None` | L219 | 12 |
| `InMemoryKnowledgeIndexRepository.delete_documents_not_in` | `delete_documents_not_in(self, source_type: str, document_ids: set[str]) -> None` | L232 | 7 |
| `FakeEmbeddingAdapter.__init__` | `__init__(self, dim: int) -> None` | L262 | 2 |
| `FakeEmbeddingAdapter.embed_query` | `embed_query(self, text: str) -> list[float]` | L265 | 13 |
| `FakeEmbeddingAdapter.embed_documents` | `embed_documents(self, texts: list[str]) -> list[list[float]]` | L268 | 4 |
| `FakeEmbeddingAdapter._embed` | `_embed(self, text: str) -> list[float]` | L271 | 6 |
| `FakeRetriever.__init__` | `__init__(self, chunks: Sequence[RetrievedChunk]) -> None` | L298 | 2 |
| `FakeRetriever.retrieve` | `retrieve(self, query: SearchQuery) -> list[RetrievedChunk]` | L302 | 20 |
| `FakeGroundedAnswerer.__init__` | `__init__(self, outcomes: Sequence[GroundedAnswer \| Literal['bad_citation']]) -> None` | L333 | 2 |
| `FakeGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L340 | 50 |
| `FakeAgentLLM.__init__` | `__init__(self, outcomes: Sequence[AgentStep]) -> None` | L382 | 2 |
| `FakeAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L386 | 29 |
| `FakeToolExecutor.__init__` | `__init__(self, tools: Sequence[ToolSpec], results: dict[str, ToolResult]) -> None` | L402 | 2 |
| `FakeToolExecutor.list_tools` | `list_tools(self) -> list[ToolSpec]` | L409 | 8 |
| `FakeToolExecutor.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L412 | 19 |
| `FakeJudgeLLM.__init__` | `__init__(self, outcomes: Sequence[JudgeVerdict]) -> None` | L434 | 2 |
| `FakeJudgeLLM.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L438 | 47 |

### Types & Interfaces
- `type_alias _WORD_RE` (L244)

## [`tests/integration/conftest.py`](../tests/integration/conftest.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_clear_caches` | `_clear_caches() -> None` | L29 | 1 |
| `pg_schema` | `pg_schema() -> Iterator[str]` | L36 | 0 |
| `engine` | `engine(pg_schema: str) -> Engine` | L75 | 0 |
| `client` | `client(pg_schema: str) -> Iterator[TestClient]` | L80 | 0 |
| `_free_port` | `_free_port() -> int` | L86 | 1 |
| `running_mcp_server` | `running_mcp_server(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]` | L93 | 0 |

### Types & Interfaces
- `type_alias REPO_ROOT` (L26)

## [`tests/integration/test_agent_runner_mcp_integration.py`](../tests/integration/test_agent_runner_mcp_integration.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_seed_report` | `_seed_report(engine: Engine) -> str` | L39 | 2 |
| `_stored_status` | `_stored_status(engine: Engine, report_id: str) -> str` | L56 | 1 |
| `test_multi_step_run_pauses_for_approval_then_persists_only_after_it` | `test_multi_step_run_pauses_for_approval_then_persists_only_after_it(running_mcp_server: str, engine: Engine) -> None` | L64 | 0 |

### Types & Interfaces
- `type_alias _USAGE` (L36)

## [`tests/integration/test_eval_runner_live_wiring.py`](../tests/integration/test_eval_runner_live_wiring.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_agent_surface_case_runs_against_real_mcp_server_and_seeds_a_real_report` | `test_agent_surface_case_runs_against_real_mcp_server_and_seeds_a_real_report(running_mcp_server: str, engine: Engine) -> None` | L48 | 0 |
| `test_rag_surface_case_runs_against_a_real_retriever_and_finds_the_seeded_chunk` | `test_rag_surface_case_runs_against_a_real_retriever_and_finds_the_seeded_chunk(engine: Engine) -> None` | L113 | 0 |

### Types & Interfaces
- `type_alias _USAGE` (L45)

## [`tests/integration/test_mcp_client_adapter.py`](../tests/integration/test_mcp_client_adapter.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_seed_report` | `_seed_report(engine: Engine) -> str` | L47 | 2 |
| `test_list_tools_over_the_wire` | `test_list_tools_over_the_wire(running_mcp_server: str) -> None` | L64 | 0 |
| `test_search_incidents_over_the_wire` | `test_search_incidents_over_the_wire(running_mcp_server: str) -> None` | L79 | 0 |
| `test_bad_argument_returns_tool_error_not_a_transport_error` | `test_bad_argument_returns_tool_error_not_a_transport_error(running_mcp_server: str) -> None` | L88 | 0 |
| `test_propose_ticket_update_persists_through_the_real_repository` | `test_propose_ticket_update_persists_through_the_real_repository(running_mcp_server: str, engine: Engine) -> None` | L99 | 0 |

## [`tests/integration/test_pg_hybrid_retriever.py`](../tests/integration/test_pg_hybrid_retriever.py)

### Classes
- **`class _StubEmbedder`** (L57)
  *`EmbeddingPort` double: returns a fixed vector per exact query text. Chunks' own*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_basis_vector` | `_basis_vector(primary: int) -> list[float]` | L41 | 3 |
| `_chunk` | `_chunk(content: str, embedding: list[float]) -> ChunkRecord` | L73 | 50 |
| `_index` | `_index(engine: Engine, document_id: str, source_type: str, content: str, embedding: list[float]) -> None` | L83 | 3 |
| `test_lexical_channel_survives_punctuation_and_finds_its_chunk` | `test_lexical_channel_survives_punctuation_and_finds_its_chunk(engine: Engine) -> None` | L102 | 0 |
| `test_prefiltering_excludes_other_source_type_even_when_its_vector_is_closer` | `test_prefiltering_excludes_other_source_type_even_when_its_vector_is_closer(engine: Engine) -> None` | L131 | 0 |
| `test_repeated_query_is_deterministic` | `test_repeated_query_is_deterministic(engine: Engine) -> None` | L183 | 0 |
| `_StubEmbedder.__init__` | `__init__(self, vectors: dict[str, list[float]]) -> None` | L63 | 2 |
| `_StubEmbedder.embed_query` | `embed_query(self, text: str) -> list[float]` | L66 | 13 |
| `_StubEmbedder.embed_documents` | `embed_documents(self, texts: list[str]) -> list[list[float]]` | L69 | 4 |

### Types & Interfaces
- `type_alias _DIM` (L38)

## [`tests/integration/test_pg_knowledge_index.py`](../tests/integration/test_pg_knowledge_index.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunk` | `_chunk(index: int, content: str) -> ChunkRecord` | L31 | 50 |
| `_doc_id` | `_doc_id(label: str) -> str` | L41 | 5 |
| `test_get_document_hash_returns_none_when_not_indexed` | `test_get_document_hash_returns_none_when_not_indexed(engine: Engine) -> None` | L45 | 0 |
| `test_replace_document_chunks_then_hash_roundtrip` | `test_replace_document_chunks_then_hash_roundtrip(engine: Engine) -> None` | L52 | 0 |
| `test_replace_document_chunks_replaces_rather_than_appends_on_shrink` | `test_replace_document_chunks_replaces_rather_than_appends_on_shrink(engine: Engine) -> None` | L81 | 0 |
| `test_delete_documents_not_in_removes_document_and_its_chunks` | `test_delete_documents_not_in_removes_document_and_its_chunks(engine: Engine) -> None` | L123 | 0 |
| `test_delete_documents_not_in_empty_set_deletes_every_document_of_that_source_type` | `test_delete_documents_not_in_empty_set_deletes_every_document_of_that_source_type(engine: Engine) -> None` | L162 | 0 |

### Types & Interfaces
- `type_alias _DIM` (L28)

## [`tests/integration/test_pg_recent_reports.py`](../tests/integration/test_pg_recent_reports.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_row` | `_row(source: Source, created_at: datetime, title: str) -> BugReportRow` | L15 | 9 |
| `test_list_recent_returns_newest_first_and_respects_limit` | `test_list_recent_returns_newest_first_and_respects_limit(engine: Engine) -> None` | L31 | 0 |

## [`tests/integration/test_postgres.py`](../tests/integration/test_postgres.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_body` | `_body() -> dict[str, Any]` | L15 | 27 |
| `_count` | `_count(engine: Engine) -> int` | L27 | 4 |
| `_count_all` | `_count_all(engine: Engine) -> int` | L39 | 1 |
| `test_post_then_get_round_trip` | `test_post_then_get_round_trip(client: TestClient) -> None` | L44 | 0 |
| `test_repeated_external_id_returns_original_with_one_row` | `test_repeated_external_id_returns_original_with_one_row(client: TestClient, engine: Engine) -> None` | L64 | 0 |
| `test_same_external_id_different_source_makes_two_rows` | `test_same_external_id_different_source_makes_two_rows(client: TestClient, engine: Engine) -> None` | L76 | 0 |
| `test_no_external_id_twice_makes_two_rows` | `test_no_external_id_twice_makes_two_rows(client: TestClient, engine: Engine) -> None` | L102 | 0 |
| `test_concurrent_duplicate_posts_create_one_row` | `test_concurrent_duplicate_posts_create_one_row(pg_schema: str, engine: Engine) -> None` | L113 | 0 |
| `test_get_unknown_id_is_404` | `test_get_unknown_id_is_404(client: TestClient) -> None` | L149 | 0 |
| `test_migration_creates_table_constraint_and_index` | `test_migration_creates_table_constraint_and_index(engine: Engine) -> None` | L153 | 0 |
| `test_nul_character_in_title_is_rejected_with_422_and_not_stored` | `test_nul_character_in_title_is_rejected_with_422_and_not_stored(pg_schema: str, engine: Engine) -> None` | L162 | 0 |

## [`tests/integration/test_production_guardrails_e2e.py`](../tests/integration/test_production_guardrails_e2e.py)

### Classes
- **`class _StubTriageClassifier`** (L61)
  *Accepts the real adapter's constructor kwargs (ignored) and delegates to a*
- **`class _StubGroundedAnswerer`** (L76)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_triage_result` | `_triage_result() -> TriageResult` | L42 | 27 |
| `_grounded_answer` | `_grounded_answer() -> GroundedAnswer` | L53 | 9 |
| `_stub_raw_providers` | `_stub_raw_providers(monkeypatch: pytest.MonkeyPatch) -> None` | L85 | 0 |
| `_clear_retriever_override` | `_clear_retriever_override() -> Iterator[None]` | L99 | 0 |
| `test_triage_call_through_the_full_composed_chain` | `test_triage_call_through_the_full_composed_chain(client: TestClient) -> None` | L104 | 0 |
| `test_knowledge_query_call_through_the_full_composed_chain` | `test_knowledge_query_call_through_the_full_composed_chain(client: TestClient) -> None` | L129 | 0 |
| `_StubTriageClassifier.__init__` | `__init__(self) -> None` | L66 | 2 |
| `_StubTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L69 | 64 |
| `_StubTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Any` | L72 | 25 |
| `_StubGroundedAnswerer.__init__` | `__init__(self) -> None` | L77 | 2 |
| `_StubGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L80 | 49 |

## [`tests/integration/test_properties_pg.py`](../tests/integration/test_properties_pg.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_f` | `_f(client: TestClient, report: BugReportCreate) -> BugReportCreate` | L19 | 2 |
| `_check` | `_check(drawn: BugReportCreate) -> None` | L35 | 2 |
| `_row_count` | `_row_count() -> int` | L50 | 1 |
| `_check_payload` | `_check_payload(drawn: dict[str, Any]) -> None` | L55 | 1 |
| `test_stored_report_reads_back_equal_and_is_stable` | `test_stored_report_reads_back_equal_and_is_stable(pg_schema: str, payload: dict[str, Any]) -> None` | L90 | 0 |
| `test_stored_report_without_nul_reads_back_equal_and_is_stable` | `test_stored_report_without_nul_reads_back_equal_and_is_stable(pg_schema: str, report: BugReportCreate) -> None` | L101 | 0 |

## [`tests/integration/test_retriever_tool_executor_tracing.py`](../tests/integration/test_retriever_tool_executor_tracing.py)

### Classes
- **`class _StubGroundedAnswerer`** (L55)
  *Accepts the real adapter's constructor kwargs (ignored) and delegates to a*
- **`class _StubEmbedder`** (L78)
  *Accepts the real `OllamaEmbeddingAdapter` constructor kwargs (ignored); never*
- **`class _StubRetriever`** (L89)
  *Accepts the real `PgHybridRetriever` constructor kwargs (ignored) and returns one*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_grounded_answer` | `_grounded_answer() -> GroundedAnswer` | L47 | 9 |
| `_stub_raw_providers` | `_stub_raw_providers(monkeypatch: pytest.MonkeyPatch) -> None` | L106 | 0 |
| `_span_capture` | `_span_capture(monkeypatch: pytest.MonkeyPatch) -> list[TracerProviderBundle]` | L118 | 0 |
| `test_knowledge_query_trace_has_both_retrieval_and_generation_spans` | `test_knowledge_query_trace_has_both_retrieval_and_generation_spans(client: TestClient, _span_capture: list[TracerProviderBundle]) -> None` | L164 | 0 |
| `_StubGroundedAnswerer.__init__` | `__init__(self) -> None` | L61 | 2 |
| `_StubGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L64 | 49 |
| `_StubEmbedder.__init__` | `__init__(self) -> None` | L85 | 2 |
| `_StubRetriever.__init__` | `__init__(self) -> None` | L98 | 2 |
| `_StubRetriever.retrieve` | `retrieve(self, query: Any) -> list[RetrievedChunk]` | L101 | 20 |

### Types & Interfaces
- `type_alias _CANNED_CHUNK` (L68)

## [`tests/strategies.py`](../tests/strategies.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `text` | `text() -> st.SearchStrategy[str]` | L38 | 6 |
| `aware_datetimes` | `aware_datetimes() -> st.SearchStrategy[datetime]` | L64 | 2 |
| `report_payload` | `report_payload() -> st.SearchStrategy[dict[str, Any]]` | L76 | 2 |
| `has_nul` | `has_nul(payload: dict[str, Any]) -> bool` | L97 | 2 |
| `bug_report_create` | `bug_report_create() -> st.SearchStrategy[BugReportCreate]` | L102 | 7 |
| `input_fields` | `input_fields(report: BugReportCreate) -> dict[str, Any]` | L130 | 2 |

### Types & Interfaces
- `type_alias SPECIAL_TEXT` (L12)
- `type_alias _MAX_TITLE` (L27)
- `type_alias _MAX_DESCRIPTION` (L28)
- `type_alias _MAX_SEVERITY` (L29)
- `type_alias _MAX_STACK` (L30)
- `type_alias _MAX_EXTERNAL_ID` (L31)
- `type_alias _SOFT_DESCRIPTION` (L34)
- `type_alias _SOFT_STACK` (L35)

## [`tests/test_agent_runner.py`](../tests/test_agent_runner.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_seeded_repo` | `_seeded_repo() -> tuple[InMemoryReportRepository, UUID]` | L19 | 14 |
| `test_completed_after_one_tool_call_then_final_answer` | `test_completed_after_one_tool_call_then_final_answer() -> None` | L37 | 0 |
| `test_run_returns_none_for_a_missing_report` | `test_run_returns_none_for_a_missing_report() -> None` | L85 | 0 |
| `_tool_call_step` | `_tool_call_step(query: str) -> AgentStep` | L100 | 5 |
| `test_max_steps_reached_without_failing` | `test_max_steps_reached_without_failing() -> None` | L113 | 0 |
| `test_budget_exceeded_still_yields_an_answer` | `test_budget_exceeded_still_yields_an_answer() -> None` | L140 | 0 |
| `test_loop_detected_on_third_identical_call` | `test_loop_detected_on_third_identical_call() -> None` | L188 | 0 |
| `_destructive_tool_spec` | `_destructive_tool_spec() -> ToolSpec` | L233 | 9 |
| `test_awaiting_approval_without_executing_the_destructive_call` | `test_awaiting_approval_without_executing_the_destructive_call() -> None` | L242 | 0 |
| `test_approve_executes_the_pending_call_and_continues` | `test_approve_executes_the_pending_call_and_continues() -> None` | L278 | 0 |
| `test_decline_skips_the_pending_call_and_continues` | `test_decline_skips_the_pending_call_and_continues() -> None` | L319 | 0 |
| `test_resume_on_a_non_paused_run_raises` | `test_resume_on_a_non_paused_run_raises() -> None` | L357 | 0 |
| `test_different_arguments_do_not_trip_loop_detection` | `test_different_arguments_do_not_trip_loop_detection() -> None` | L374 | 0 |
| `test_token_budget_carries_over_a_pause_and_resume` | `test_token_budget_carries_over_a_pause_and_resume() -> None` | L401 | 0 |
| `test_tool_call_history_carries_the_assistant_request_before_the_result` | `test_tool_call_history_carries_the_assistant_request_before_the_result() -> None` | L466 | 0 |
| `test_tool_result_content_is_wrapped_as_untrusted_before_the_next_step` | `test_tool_result_content_is_wrapped_as_untrusted_before_the_next_step() -> None` | L504 | 0 |
| `test_fallback_summary_used_when_forced_call_still_requests_tools_with_facts` | `test_fallback_summary_used_when_forced_call_still_requests_tools_with_facts() -> None` | L549 | 0 |
| `test_fallback_summary_used_when_forced_call_requests_tools_with_no_facts` | `test_fallback_summary_used_when_forced_call_requests_tools_with_no_facts() -> None` | L606 | 0 |

### Types & Interfaces
- `type_alias _USAGE` (L16)

## [`tests/test_agents_api.py`](../tests/test_agents_api.py)

### Classes
- **`class _UnreachableToolExecutor`** (L37)
  *`ToolExecutorPort` double simulating the real MCP server being unreachable --*
- **`class _RepoBackedToolExecutor`** (L51)
  *Local `ToolExecutorPort` double: `propose_ticket_update` really mutates the*
- **`class _SlowRepoBackedToolExecutor`** (L84)
  *Same as `_RepoBackedToolExecutor`, but `execute()` sleeps briefly first.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_destructive_tool_spec` | `_destructive_tool_spec() -> ToolSpec` | L98 | 9 |
| `repo` | `repo() -> Iterator[InMemoryReportRepository]` | L108 | 0 |
| `_default_agent_limits` | `_default_agent_limits() -> Iterator[None]` | L115 | 0 |
| `_clear_overrides` | `_clear_overrides() -> Iterator[None]` | L125 | 0 |
| `_seed` | `_seed(repo: InMemoryReportRepository) -> UUID` | L131 | 7 |
| `test_start_agent_triage_returns_200_for_existing_report` | `test_start_agent_triage_returns_200_for_existing_report(repo: InMemoryReportRepository) -> None` | L144 | 0 |
| `test_start_agent_triage_502_when_mcp_server_unreachable` | `test_start_agent_triage_502_when_mcp_server_unreachable(repo: InMemoryReportRepository) -> None` | L164 | 0 |
| `test_start_agent_triage_404_for_missing_report` | `test_start_agent_triage_404_for_missing_report(repo: InMemoryReportRepository) -> None` | L177 | 0 |
| `test_approve_404_for_unknown_run` | `test_approve_404_for_unknown_run(repo: InMemoryReportRepository) -> None` | L190 | 0 |
| `test_approve_409_for_already_resolved_run` | `test_approve_409_for_already_resolved_run(repo: InMemoryReportRepository) -> None` | L205 | 0 |
| `test_full_awaiting_approval_then_approve_path_persists_status_only_after_approval` | `test_full_awaiting_approval_then_approve_path_persists_status_only_after_approval(repo: InMemoryReportRepository) -> None` | L224 | 0 |
| `test_concurrent_approvals_execute_the_pending_call_exactly_once` | `test_concurrent_approvals_execute_the_pending_call_exactly_once(repo: InMemoryReportRepository) -> None` | L269 | 0 |
| `_lookup_tool_spec` | `_lookup_tool_spec() -> ToolSpec` | L331 | 1 |
| `test_approve_resumes_with_configured_limits_not_hardcoded_defaults` | `test_approve_resumes_with_configured_limits_not_hardcoded_defaults(repo: InMemoryReportRepository) -> None` | L340 | 0 |
| `_UnreachableToolExecutor.list_tools` | `list_tools(self) -> list[ToolSpec]` | L44 | 8 |
| `_UnreachableToolExecutor.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L47 | 19 |
| `_RepoBackedToolExecutor.__init__` | `__init__(self, repo: InMemoryReportRepository, tools: list[ToolSpec]) -> None` | L61 | 2 |
| `_RepoBackedToolExecutor.list_tools` | `list_tools(self) -> list[ToolSpec]` | L66 | 8 |
| `_RepoBackedToolExecutor.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L69 | 19 |
| `_SlowRepoBackedToolExecutor.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L93 | 18 |

### Types & Interfaces
- `type_alias _USAGE` (L34)

## [`tests/test_anthropic_agent.py`](../tests/test_anthropic_agent.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_request` | `_request() -> httpx2.Request` | L16 | 34 |
| `_usage` | `_usage(input_tokens: int, output_tokens: int) -> MagicMock` | L20 | 8 |
| `_text_block` | `_text_block(text: str) -> MagicMock` | L27 | 9 |
| `_tool_use_block` | `_tool_use_block(name: str, input_: dict[str, Any], block_id: str) -> MagicMock` | L34 | 4 |
| `_response` | `_response() -> MagicMock` | L45 | 33 |
| `_make_llm` | `_make_llm() -> AnthropicAgentLLM` | L54 | 11 |
| `_patch_client` | `_patch_client(llm: AnthropicAgentLLM, create_side_effect: Any) -> MagicMock` | L63 | 103 |
| `_tools` | `_tools() -> list[ToolSpec]` | L70 | 7 |
| `test_step_returns_tool_calls_on_tool_use` | `test_step_returns_tool_calls_on_tool_use() -> None` | L81 | 0 |
| `test_step_returns_final_answer_on_end_turn` | `test_step_returns_final_answer_on_end_turn() -> None` | L103 | 0 |
| `test_step_omits_tools_kwarg_when_no_tools_given` | `test_step_omits_tools_kwarg_when_no_tools_given() -> None` | L115 | 0 |
| `test_step_converts_tool_result_message_to_native_shape` | `test_step_converts_tool_result_message_to_native_shape() -> None` | L126 | 0 |
| `test_non_retryable_transport_error_raises` | `test_non_retryable_transport_error_raises() -> None` | L152 | 0 |

### Types & Interfaces
- `type_alias FAKE_API_KEY` (L13)

## [`tests/test_anthropic_classifier.py`](../tests/test_anthropic_classifier.py)

### Classes
- **`class _StubRecentReports`** (L90)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_metadata` | `_metadata() -> TicketMetadata` | L23 | 73 |
| `_valid_result_payload` | `_valid_result_payload() -> dict[str, Any]` | L31 | 23 |
| `_request` | `_request() -> httpx2.Request` | L42 | 34 |
| `_usage` | `_usage(input_tokens: int, output_tokens: int) -> MagicMock` | L46 | 8 |
| `_text_block` | `_text_block(text: str) -> MagicMock` | L53 | 9 |
| `_tool_use_block` | `_tool_use_block(name: str, input_: dict[str, Any], block_id: str) -> MagicMock` | L60 | 4 |
| `_response` | `_response() -> MagicMock` | L71 | 33 |
| `_final_response` | `_final_response(payload: dict[str, Any] \| str) -> MagicMock` | L85 | 65 |
| `_make_classifier` | `_make_classifier(recent_reports: _StubRecentReports \| None) -> AnthropicTriageClassifier` | L110 | 31 |
| `_patch_client` | `_patch_client(classifier: AnthropicTriageClassifier, create_side_effect: Any) -> MagicMock` | L123 | 103 |
| `test_classify_succeeds_with_no_tool_calls` | `test_classify_succeeds_with_no_tool_calls() -> None` | L137 | 0 |
| `_find_key` | `_find_key(value: Any, key: str) -> bool` | L153 | 5 |
| `test_structured_output_schema_has_no_maxitems` | `test_structured_output_schema_has_no_maxitems() -> None` | L164 | 0 |
| `test_classify_stream_makes_tool_calls_before_final_answer` | `test_classify_stream_makes_tool_calls_before_final_answer() -> None` | L186 | 0 |
| `test_classify_stream_handles_two_tool_call_rounds` | `test_classify_stream_handles_two_tool_call_rounds() -> None` | L209 | 0 |
| `test_tool_round_limit_stops_after_four_rounds` | `test_tool_round_limit_stops_after_four_rounds() -> None` | L243 | 0 |
| `test_transport_retry_succeeds_after_two_rate_limit_errors` | `test_transport_retry_succeeds_after_two_rate_limit_errors(monkeypatch: pytest.MonkeyPatch) -> None` | L273 | 0 |
| `test_transport_error_401_fails_immediately_no_retry` | `test_transport_error_401_fails_immediately_no_retry() -> None` | L292 | 0 |
| `test_transport_retries_exhausted_raises_llm_transport_error` | `test_transport_retries_exhausted_raises_llm_transport_error(monkeypatch: pytest.MonkeyPatch) -> None` | L305 | 0 |
| `test_transport_retry_succeeds_after_connection_error` | `test_transport_retry_succeeds_after_connection_error(monkeypatch: pytest.MonkeyPatch) -> None` | L321 | 0 |
| `test_transport_error_404_fails_immediately_no_retry` | `test_transport_error_404_fails_immediately_no_retry() -> None` | L338 | 0 |
| `test_validation_retry_recovers_from_truncated_response` | `test_validation_retry_recovers_from_truncated_response() -> None` | L356 | 0 |
| `test_validation_retry_recovers_from_refused_response` | `test_validation_retry_recovers_from_refused_response() -> None` | L370 | 0 |
| `test_validation_retry_recovers_from_invalid_json` | `test_validation_retry_recovers_from_invalid_json() -> None` | L382 | 0 |
| `test_validation_retry_recovers_from_business_invariant_violation` | `test_validation_retry_recovers_from_business_invariant_violation() -> None` | L394 | 0 |
| `test_validation_retry_exhausted_raises_llm_contract_error` | `test_validation_retry_exhausted_raises_llm_contract_error() -> None` | L409 | 0 |
| `test_logging_includes_fields_and_excludes_secrets` | `test_logging_includes_fields_and_excludes_secrets(caplog: pytest.LogCaptureFixture) -> None` | L425 | 0 |
| `_StubRecentReports.__init__` | `__init__(self) -> None` | L91 | 2 |
| `_StubRecentReports.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L94 | 8 |

### Types & Interfaces
- `type_alias FAKE_TICKET_TEXT` (L19)
- `type_alias FAKE_API_KEY` (L20)

## [`tests/test_anthropic_grounded_answerer.py`](../tests/test_anthropic_grounded_answerer.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunks` | `_chunks() -> list[RetrievedChunk]` | L20 | 19 |
| `_valid_payload` | `_valid_payload(chunk_id: str) -> dict[str, Any]` | L41 | 19 |
| `_request` | `_request() -> httpx2.Request` | L49 | 34 |
| `_usage` | `_usage(input_tokens: int, output_tokens: int) -> MagicMock` | L53 | 8 |
| `_text_block` | `_text_block(text: str) -> MagicMock` | L60 | 9 |
| `_response` | `_response() -> MagicMock` | L67 | 33 |
| `_final_response` | `_final_response(payload: dict[str, Any] \| str) -> MagicMock` | L78 | 65 |
| `_make_answerer` | `_make_answerer() -> AnthropicGroundedAnswerer` | L83 | 21 |
| `_patch_client` | `_patch_client(answerer: AnthropicGroundedAnswerer, create_side_effect: Any) -> MagicMock` | L92 | 103 |
| `test_answer_succeeds_with_valid_citation` | `test_answer_succeeds_with_valid_citation() -> None` | L106 | 0 |
| `_find_key` | `_find_key(value: Any, key: str) -> bool` | L122 | 5 |
| `test_structured_output_schema_has_no_maxitems` | `test_structured_output_schema_has_no_maxitems() -> None` | L132 | 0 |
| `test_answer_never_sends_tools` | `test_answer_never_sends_tools() -> None` | L149 | 0 |
| `test_answer_with_no_chunks_returns_insufficient_evidence_without_calling_client` | `test_answer_with_no_chunks_returns_insufficient_evidence_without_calling_client() -> None` | L163 | 0 |
| `test_hallucinated_citation_is_retried_and_then_succeeds` | `test_hallucinated_citation_is_retried_and_then_succeeds() -> None` | L181 | 0 |
| `test_hallucinated_citation_exhausts_into_contract_error` | `test_hallucinated_citation_exhausts_into_contract_error() -> None` | L196 | 0 |
| `test_validation_retry_recovers_from_truncated_response` | `test_validation_retry_recovers_from_truncated_response() -> None` | L212 | 0 |
| `test_validation_retry_recovers_from_refused_response` | `test_validation_retry_recovers_from_refused_response() -> None` | L226 | 0 |
| `test_transport_retry_succeeds_after_rate_limit_error` | `test_transport_retry_succeeds_after_rate_limit_error(monkeypatch: pytest.MonkeyPatch) -> None` | L243 | 0 |
| `test_transport_error_401_fails_immediately_no_retry` | `test_transport_error_401_fails_immediately_no_retry() -> None` | L261 | 0 |
| `test_logging_includes_fields_and_excludes_secrets` | `test_logging_includes_fields_and_excludes_secrets(caplog: pytest.LogCaptureFixture) -> None` | L279 | 0 |

### Types & Interfaces
- `type_alias FAKE_QUESTION` (L15)
- `type_alias FAKE_API_KEY` (L16)
- `type_alias FAKE_CHUNK_CONTENT` (L17)

## [`tests/test_anthropic_judge.py`](../tests/test_anthropic_judge.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_valid_verdict_payload` | `_valid_verdict_payload() -> dict[str, Any]` | L21 | 19 |
| `_request` | `_request() -> httpx2.Request` | L28 | 34 |
| `_usage` | `_usage(input_tokens: int, output_tokens: int) -> MagicMock` | L32 | 8 |
| `_text_block` | `_text_block(text: str) -> MagicMock` | L39 | 9 |
| `_response` | `_response() -> MagicMock` | L46 | 33 |
| `_final_response` | `_final_response(payload: dict[str, Any] \| str) -> MagicMock` | L60 | 65 |
| `_make_judge` | `_make_judge() -> AnthropicJudgeLLM` | L65 | 29 |
| `_patch_client` | `_patch_client(judge: AnthropicJudgeLLM, create_side_effect: Any) -> MagicMock` | L74 | 103 |
| `test_judge_succeeds_with_valid_verdict` | `test_judge_succeeds_with_valid_verdict() -> None` | L86 | 0 |
| `test_judge_succeeds_with_fail_verdict` | `test_judge_succeeds_with_fail_verdict() -> None` | L99 | 0 |
| `_find_key` | `_find_key(value: Any, key: str) -> bool` | L117 | 5 |
| `test_structured_output_schema_has_no_maxlength_keywords` | `test_structured_output_schema_has_no_maxlength_keywords() -> None` | L128 | 0 |
| `test_transport_retry_succeeds_after_two_rate_limit_errors` | `test_transport_retry_succeeds_after_two_rate_limit_errors(monkeypatch: pytest.MonkeyPatch) -> None` | L151 | 0 |
| `test_transport_error_401_fails_immediately_no_retry` | `test_transport_error_401_fails_immediately_no_retry() -> None` | L172 | 0 |
| `test_transport_retries_exhausted_raises_llm_transport_error` | `test_transport_retries_exhausted_raises_llm_transport_error(monkeypatch: pytest.MonkeyPatch) -> None` | L187 | 0 |
| `test_transport_retry_succeeds_after_connection_error` | `test_transport_retry_succeeds_after_connection_error(monkeypatch: pytest.MonkeyPatch) -> None` | L205 | 0 |
| `test_transport_error_404_fails_immediately_no_retry` | `test_transport_error_404_fails_immediately_no_retry() -> None` | L224 | 0 |
| `test_validation_retry_recovers_from_truncated_response` | `test_validation_retry_recovers_from_truncated_response() -> None` | L244 | 0 |
| `test_validation_retry_recovers_from_refused_response` | `test_validation_retry_recovers_from_refused_response() -> None` | L260 | 0 |
| `test_validation_retry_recovers_from_invalid_json` | `test_validation_retry_recovers_from_invalid_json() -> None` | L274 | 0 |
| `test_validation_retry_recovers_from_invalid_verdict_literal` | `test_validation_retry_recovers_from_invalid_verdict_literal() -> None` | L288 | 0 |
| `test_validation_retry_exhausted_raises_llm_contract_error` | `test_validation_retry_exhausted_raises_llm_contract_error() -> None` | L305 | 0 |
| `test_prompt_wraps_input_output_and_facts_as_untrusted` | `test_prompt_wraps_input_output_and_facts_as_untrusted() -> None` | L323 | 0 |
| `test_logging_includes_fields_and_excludes_secrets` | `test_logging_includes_fields_and_excludes_secrets(caplog: pytest.LogCaptureFixture) -> None` | L343 | 0 |

### Types & Interfaces
- `type_alias FAKE_RUBRIC` (L14)
- `type_alias FAKE_INPUT_TEXT` (L15)
- `type_alias FAKE_OUTPUT_TEXT` (L16)
- `type_alias FAKE_REFERENCE_FACTS` (L17)
- `type_alias FAKE_API_KEY` (L18)

## [`tests/test_body_limit.py`](../tests/test_body_limit.py)

### Classes
- **`class InnerApp`** (L11)
  *ASGI app that answers 200 without ever reading the request body.*
- **`class ReadingApp`** (L98)
  *ASGI app that reads the whole body, then answers 200 (like a real endpoint).*
- **`class PollingApp`** (L149)
  *ASGI app that polls receive() a fixed number of times and keeps the messages.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_drive` | `_drive(scope: Scope, inner: InnerApp, body: bytes, limit: int) -> list[Message]` | L23 | 5 |
| `_http_scope` | `_http_scope(content_length: bytes \| None) -> Scope` | L38 | 4 |
| `_status` | `_status(sent: list[Message]) -> int` | L43 | 7 |
| `test_declared_length_over_limit_rejected_before_app_runs` | `test_declared_length_over_limit_rejected_before_app_runs() -> None` | L51 | 0 |
| `test_declared_length_at_limit_reaches_app` | `test_declared_length_at_limit_reaches_app() -> None` | L58 | 0 |
| `test_unparsable_content_length_falls_back_to_streamed_count` | `test_unparsable_content_length_falls_back_to_streamed_count() -> None` | L65 | 0 |
| `test_non_http_scope_passes_through_untouched` | `test_non_http_scope_passes_through_untouched() -> None` | L72 | 0 |
| `_body_of` | `_body_of(sent: list[Message]) -> bytes` | L79 | 1 |
| `test_rejection_is_a_complete_json_413_response` | `test_rejection_is_a_complete_json_413_response() -> None` | L87 | 0 |
| `_drive_chunks` | `_drive_chunks(chunks: list[bytes], limit: int) -> tuple[list[Message], ReadingApp]` | L114 | 2 |
| `test_streamed_bytes_over_limit_give_only_413_and_app_sees_disconnect` | `test_streamed_bytes_over_limit_give_only_413_and_app_sees_disconnect() -> None` | L131 | 0 |
| `test_streamed_bytes_exactly_at_limit_pass` | `test_streamed_bytes_exactly_at_limit_pass() -> None` | L138 | 0 |
| `test_default_limit_is_256_kib` | `test_default_limit_is_256_kib() -> None` | L144 | 0 |
| `test_receive_keeps_reporting_disconnect_after_rejection` | `test_receive_keeps_reporting_disconnect_after_rejection() -> None` | L161 | 0 |
| `test_non_http_scope_and_receive_are_forwarded_unchanged` | `test_non_http_scope_and_receive_are_forwarded_unchanged() -> None` | L180 | 0 |
| `InnerApp.__init__` | `__init__(self) -> None` | L14 | 2 |
| `InnerApp.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L17 | 0 |
| `ReadingApp.__init__` | `__init__(self) -> None` | L101 | 2 |
| `ReadingApp.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L104 | 0 |
| `PollingApp.__init__` | `__init__(self, polls: int) -> None` | L152 | 2 |
| `PollingApp.__call__` | `__call__(self, scope: Scope, receive: Receive, send: Send) -> None` | L156 | 0 |

## [`tests/test_budgeted_cached.py`](../tests/test_budgeted_cached.py)

### Classes
- **`class _FakeRedisClient`** (L135)
  *In-memory stand-in for `redis.Redis` (task 4.3's own listed verification*
- **`class _CountingTriageClassifier`** (L182)
- **`class _CountingGroundedAnswerer`** (L198)
- **`class _CountingAgentLLM`** (L208)
- **`class _CountingJudge`** (L218)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_settings` | `_settings() -> Settings` | L68 | 46 |
| `_tracker` | `_tracker(rolling_budget_usd: float) -> RollingBudgetTracker` | L79 | 19 |
| `_metadata` | `_metadata() -> TicketMetadata` | L88 | 73 |
| `_triage_result` | `_triage_result() -> TriageResult` | L96 | 27 |
| `_chunk` | `_chunk() -> RetrievedChunk` | L107 | 50 |
| `_grounded_answer` | `_grounded_answer() -> GroundedAnswer` | L118 | 9 |
| `_agent_step` | `_agent_step() -> AgentStep` | L124 | 5 |
| `_judge_verdict` | `_judge_verdict() -> JudgeVerdict` | L131 | 5 |
| `_cache` | `_cache() -> RedisExactCache` | L159 | 8 |
| `_bundle` | `_bundle() -> TracerProviderBundle` | L165 | 27 |
| `_finished_spans` | `_finished_spans(bundle: TracerProviderBundle) -> tuple[ReadableSpan, ...]` | L169 | 27 |
| `test_triage_classify_max_input_tokens_exceeded_provider_never_called` | `test_triage_classify_max_input_tokens_exceeded_provider_never_called() -> None` | L235 | 0 |
| `test_triage_classify_max_output_tokens_misconfigured_provider_never_called` | `test_triage_classify_max_output_tokens_misconfigured_provider_never_called() -> None` | L248 | 0 |
| `test_triage_classify_max_request_cost_exceeded_provider_never_called` | `test_triage_classify_max_request_cost_exceeded_provider_never_called() -> None` | L263 | 0 |
| `test_triage_classify_within_every_cap_proceeds_normally` | `test_triage_classify_within_every_cap_proceeds_normally() -> None` | L276 | 0 |
| `test_triage_classify_stream_cap_exceeded_raises_before_any_event_yielded` | `test_triage_classify_stream_cap_exceeded_raises_before_any_event_yielded() -> None` | L290 | 0 |
| `test_triage_classify_stream_within_every_cap_proceeds_normally` | `test_triage_classify_stream_within_every_cap_proceeds_normally() -> None` | L303 | 0 |
| `test_answer_max_input_tokens_exceeded_provider_never_called` | `test_answer_max_input_tokens_exceeded_provider_never_called() -> None` | L323 | 0 |
| `test_answer_max_output_tokens_misconfigured_provider_never_called` | `test_answer_max_output_tokens_misconfigured_provider_never_called() -> None` | L336 | 0 |
| `test_answer_max_request_cost_exceeded_provider_never_called` | `test_answer_max_request_cost_exceeded_provider_never_called() -> None` | L349 | 0 |
| `test_answer_within_every_cap_proceeds_normally` | `test_answer_within_every_cap_proceeds_normally() -> None` | L362 | 0 |
| `test_agent_step_within_every_cap_proceeds_normally` | `test_agent_step_within_every_cap_proceeds_normally() -> None` | L382 | 0 |
| `test_judge_within_every_cap_proceeds_normally` | `test_judge_within_every_cap_proceeds_normally() -> None` | L397 | 0 |
| `test_triage_classify_two_calls_each_under_per_call_cap_exceed_rolling_budget` | `test_triage_classify_two_calls_each_under_per_call_cap_exceed_rolling_budget() -> None` | L422 | 0 |
| `test_check_and_reserve_within_budget_succeeds_and_records_spend` | `test_check_and_reserve_within_budget_succeeds_and_records_spend() -> None` | L451 | 0 |
| `test_check_and_reserve_rejected_call_records_nothing` | `test_check_and_reserve_rejected_call_records_nothing() -> None` | L460 | 0 |
| `test_check_and_reserve_different_tenants_are_independent` | `test_check_and_reserve_different_tenants_are_independent() -> None` | L475 | 0 |
| `test_repeated_deterministic_classify_is_served_from_cache` | `test_repeated_deterministic_classify_is_served_from_cache() -> None` | L495 | 0 |
| `test_repeated_deterministic_answer_is_served_from_cache` | `test_repeated_deterministic_answer_is_served_from_cache() -> None` | L515 | 0 |
| `test_repeated_deterministic_step_is_served_from_cache` | `test_repeated_deterministic_step_is_served_from_cache() -> None` | L535 | 0 |
| `test_repeated_deterministic_judge_is_served_from_cache` | `test_repeated_deterministic_judge_is_served_from_cache() -> None` | L556 | 0 |
| `test_non_deterministic_call_never_consults_the_cache` | `test_non_deterministic_call_never_consults_the_cache() -> None` | L580 | 0 |
| `test_cache_unreachable_condition_degrades_to_always_miss` | `test_cache_unreachable_condition_degrades_to_always_miss() -> None` | L599 | 0 |
| `test_cache_hit_bypasses_the_budget_checks` | `test_cache_hit_bypasses_the_budget_checks() -> None` | L621 | 0 |
| `test_cache_lookup_hit_and_miss_are_distinguishable_in_the_trace` | `test_cache_lookup_hit_and_miss_are_distinguishable_in_the_trace() -> None` | L651 | 0 |
| `_FakeRedisClient.__init__` | `__init__(self) -> None` | L142 | 2 |
| `_FakeRedisClient.get` | `get(self, name: str) -> bytes \| None` | L146 | 79 |
| `_FakeRedisClient.set` | `set(self, name: str, value: str) -> object` | L152 | 25 |
| `_CountingTriageClassifier.__init__` | `__init__(self, result: TriageResult) -> None` | L183 | 2 |
| `_CountingTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L187 | 65 |
| `_CountingTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L191 | 26 |
| `_CountingGroundedAnswerer.__init__` | `__init__(self, result: GroundedAnswer) -> None` | L199 | 2 |
| `_CountingGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L203 | 50 |
| `_CountingAgentLLM.__init__` | `__init__(self, result: AgentStep) -> None` | L209 | 2 |
| `_CountingAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L213 | 29 |
| `_CountingJudge.__init__` | `__init__(self, result: JudgeVerdict) -> None` | L219 | 2 |
| `_CountingJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L223 | 47 |

## [`tests/test_bug_report_models.py`](../tests/test_bug_report_models.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `payload` | `payload() -> dict[str, Any]` | L11 | 12 |
| `test_valid_minimal` | `test_valid_minimal() -> None` | L23 | 0 |
| `test_valid_full` | `test_valid_full() -> None` | L32 | 0 |
| `test_max_stack_trace_accepted` | `test_max_stack_trace_accepted() -> None` | L46 | 0 |
| `test_max_description_accepted` | `test_max_description_accepted() -> None` | L52 | 0 |
| `test_min_title_accepted` | `test_min_title_accepted() -> None` | L56 | 0 |
| `test_severity_limit` | `test_severity_limit() -> None` | L60 | 0 |
| `test_external_id_limits` | `test_external_id_limits() -> None` | L66 | 0 |
| `test_every_kind_accepted` | `test_every_kind_accepted(kind: Kind) -> None` | L75 | 0 |
| `test_every_source_accepted` | `test_every_source_accepted(source: Source) -> None` | L80 | 0 |
| `test_non_utc_offset_accepted` | `test_non_utc_offset_accepted() -> None` | L84 | 0 |
| `test_invalid_payloads_rejected` | `test_invalid_payloads_rejected(overrides: dict[str, Any]) -> None` | L107 | 0 |
| `test_read_model_adds_server_fields` | `test_read_model_adds_server_fields() -> None` | L112 | 0 |
| `test_read_created_at_must_be_timezone_aware` | `test_read_created_at_must_be_timezone_aware(created_at: datetime, valid: bool) -> None` | L130 | 0 |

## [`tests/test_bug_reports_api.py`](../tests/test_bug_reports_api.py)

### Classes
- **`class CommitFailingRepository`** (L19)
- **`class GetFailingRepository`** (L25)
- **`class FailingRepository`** (L30)
- **`class _EventRepository`** (L70)
  *Fake that records commit() into a list shared with the ASGI wrapper.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `repo` | `repo() -> Iterator[InMemoryReportRepository]` | L36 | 0 |
| `client` | `client(repo: InMemoryReportRepository) -> TestClient` | L44 | 0 |
| `_body` | `_body() -> dict[str, Any]` | L48 | 27 |
| `test_valid_report_accepted` | `test_valid_report_accepted(client: TestClient, repo: InMemoryReportRepository) -> None` | L60 | 0 |
| `_recording_client` | `_recording_client(events: list[str], repo: InMemoryReportRepository) -> TestClient` | L82 | 2 |
| `test_commit_runs_before_response_starts` | `test_commit_runs_before_response_starts(repo: InMemoryReportRepository) -> None` | L97 | 0 |
| `test_duplicate_has_no_commit_before_response` | `test_duplicate_has_no_commit_before_response(repo: InMemoryReportRepository) -> None` | L105 | 0 |
| `test_client_supplied_id_rejected` | `test_client_supplied_id_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L119 | 0 |
| `test_oversized_title_rejected` | `test_oversized_title_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L127 | 0 |
| `test_unknown_source_rejected` | `test_unknown_source_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L135 | 0 |
| `test_oversized_body_with_content_length` | `test_oversized_body_with_content_length(client: TestClient, repo: InMemoryReportRepository) -> None` | L142 | 0 |
| `test_oversized_body_without_content_length` | `test_oversized_body_without_content_length(client: TestClient, repo: InMemoryReportRepository) -> None` | L150 | 0 |
| `_sized_body` | `_sized_body(size: int) -> bytes` | L164 | 2 |
| `test_body_exactly_at_limit_accepted` | `test_body_exactly_at_limit_accepted(client: TestClient) -> None` | L172 | 0 |
| `test_body_one_byte_over_limit_rejected` | `test_body_one_byte_over_limit_rejected(client: TestClient, repo: InMemoryReportRepository) -> None` | L181 | 0 |
| `test_external_id_bounds` | `test_external_id_bounds(client: TestClient, repo: InMemoryReportRepository, external_id: str, status: int) -> None` | L196 | 0 |
| `test_duplicate_returns_200_with_original_id` | `test_duplicate_returns_200_with_original_id(client: TestClient, repo: InMemoryReportRepository) -> None` | L206 | 0 |
| `test_same_external_id_other_source_is_new` | `test_same_external_id_other_source_is_new(client: TestClient) -> None` | L217 | 0 |
| `test_no_external_id_twice_creates_two` | `test_no_external_id_twice_creates_two(client: TestClient) -> None` | L226 | 0 |
| `test_storage_failure_returns_503_without_leak` | `test_storage_failure_returns_503_without_leak() -> None` | L233 | 0 |
| `test_commit_failure_returns_503_not_202` | `test_commit_failure_returns_503_not_202() -> None` | L244 | 0 |
| `test_get_storage_failure_returns_503` | `test_get_storage_failure_returns_503() -> None` | L257 | 0 |
| `test_get_existing` | `test_get_existing(client: TestClient) -> None` | L267 | 0 |
| `test_get_unknown_404` | `test_get_unknown_404(client: TestClient) -> None` | L277 | 0 |
| `test_get_malformed_id_422` | `test_get_malformed_id_422(client: TestClient) -> None` | L281 | 0 |
| `test_get_is_read_only` | `test_get_is_read_only(client: TestClient, repo: InMemoryReportRepository) -> None` | L285 | 0 |
| `test_openapi_lists_endpoints` | `test_openapi_lists_endpoints(client: TestClient) -> None` | L294 | 0 |
| `test_ingest_logs_no_report_text` | `test_ingest_logs_no_report_text(client: TestClient, caplog: pytest.LogCaptureFixture) -> None` | L302 | 0 |
| `CommitFailingRepository.commit` | `commit(self) -> None` | L20 | 21 |
| `GetFailingRepository.get` | `get(self, report_id: UUID) -> BugReportRead \| None` | L26 | 80 |
| `FailingRepository.add` | `add(self, report: BugReportCreate) -> tuple[BugReportRead, bool]` | L31 | 23 |
| `_EventRepository.__init__` | `__init__(self, events: list[str]) -> None` | L73 | 1 |
| `_EventRepository.commit` | `commit(self) -> None` | L77 | 21 |

### Types & Interfaces
- `type_alias TITLE` (L16)

## [`tests/test_chunking.py`](../tests/test_chunking.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_report` | `_report(description: str, stack_trace: str \| None) -> BugReportRead` | L20 | 11 |
| `_max_overlap` | `_max_overlap(tail_of: str, head_of: str) -> int` | L34 | 1 |
| `test_three_headed_sections_yield_three_chunks_with_own_breadcrumb_each` | `test_three_headed_sections_yield_three_chunks_with_own_breadcrumb_each() -> None` | L48 | 0 |
| `test_runbook_with_no_heading_is_a_single_chunk_titled_only` | `test_runbook_with_no_heading_is_a_single_chunk_titled_only() -> None` | L65 | 0 |
| `test_naive_slicing_separates_heading_from_body_but_structural_chunking_does_not` | `test_naive_slicing_separates_heading_from_body_but_structural_chunking_does_not() -> None` | L75 | 0 |
| `test_chunk_runbook_content_hash_covers_full_prefixed_content` | `test_chunk_runbook_content_hash_covers_full_prefixed_content() -> None` | L107 | 0 |
| `test_long_incident_is_split_with_overlap_and_bounded_chunk_size` | `test_long_incident_is_split_with_overlap_and_bounded_chunk_size() -> None` | L122 | 0 |
| `test_chunk_incident_uses_same_text_construction_as_triage_ticket_text` | `test_chunk_incident_uses_same_text_construction_as_triage_ticket_text() -> None` | L154 | 0 |
| `test_chunk_incident_without_stack_trace_omits_it` | `test_chunk_incident_without_stack_trace_omits_it() -> None` | L164 | 0 |

### Types & Interfaces
- `type_alias NAIVE_SLICE_SIZE` (L7)
- `type_alias RUNBOOK_MD` (L9)

## [`tests/test_circuit_breaker.py`](../tests/test_circuit_breaker.py)

### Classes
- **`class _FakeClock`** (L19)
  *A controllable monotonic clock: advances only when the test tells it to.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_make_breaker` | `_make_breaker(clock: _FakeClock) -> CircuitBreaker` | L32 | 4 |
| `test_n_consecutive_failures_open_the_breaker` | `test_n_consecutive_failures_open_the_breaker() -> None` | L40 | 0 |
| `test_allow_request_denies_while_open_before_cooldown_elapses` | `test_allow_request_denies_while_open_before_cooldown_elapses() -> None` | L55 | 0 |
| `test_successful_probe_after_cooldown_closes_the_breaker` | `test_successful_probe_after_cooldown_closes_the_breaker() -> None` | L71 | 0 |
| `test_failed_probe_after_cooldown_reopens_the_breaker` | `test_failed_probe_after_cooldown_reopens_the_breaker() -> None` | L99 | 0 |
| `_FakeClock.__init__` | `__init__(self, start: float) -> None` | L22 | 2 |
| `_FakeClock.__call__` | `__call__(self) -> float` | L25 | 0 |
| `_FakeClock.advance` | `advance(self, seconds: float) -> None` | L28 | 3 |

### Types & Interfaces
- `type_alias FAILURE_THRESHOLD` (L15)
- `type_alias COOLDOWN_SECONDS` (L16)

## [`tests/test_config.py`](../tests/test_config.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_set_required_llm_env` | `_set_required_llm_env(monkeypatch: pytest.MonkeyPatch) -> None` | L7 | 11 |
| `test_loads_database_url_from_env` | `test_loads_database_url_from_env(monkeypatch: pytest.MonkeyPatch) -> None` | L13 | 0 |
| `test_missing_database_url_raises` | `test_missing_database_url_raises(monkeypatch: pytest.MonkeyPatch) -> None` | L22 | 0 |
| `test_get_settings_is_cached` | `test_get_settings_is_cached(monkeypatch: pytest.MonkeyPatch) -> None` | L29 | 0 |
| `test_llm_provider_and_max_output_tokens_default` | `test_llm_provider_and_max_output_tokens_default(monkeypatch: pytest.MonkeyPatch) -> None` | L39 | 0 |
| `test_llm_provider_and_max_output_tokens_from_env` | `test_llm_provider_and_max_output_tokens_from_env(monkeypatch: pytest.MonkeyPatch) -> None` | L53 | 0 |
| `test_llm_api_key_model_timeout_load_from_env` | `test_llm_api_key_model_timeout_load_from_env(monkeypatch: pytest.MonkeyPatch) -> None` | L67 | 0 |
| `test_llm_api_key_model_timeout_default_when_unset` | `test_llm_api_key_model_timeout_default_when_unset(monkeypatch: pytest.MonkeyPatch) -> None` | L82 | 0 |
| `test_ollama_base_url_and_model_default` | `test_ollama_base_url_and_model_default(monkeypatch: pytest.MonkeyPatch) -> None` | L98 | 0 |
| `test_ollama_base_url_and_model_from_env` | `test_ollama_base_url_and_model_from_env(monkeypatch: pytest.MonkeyPatch) -> None` | L112 | 0 |
| `_clear_embedding_env` | `_clear_embedding_env(monkeypatch: pytest.MonkeyPatch) -> None` | L126 | 1 |
| `test_embedding_settings_default` | `test_embedding_settings_default(monkeypatch: pytest.MonkeyPatch) -> None` | L138 | 0 |
| `test_eval_judge_defaults_to_llm_provider_and_model` | `test_eval_judge_defaults_to_llm_provider_and_model(monkeypatch: pytest.MonkeyPatch) -> None` | L153 | 0 |
| `test_eval_judge_overridable_independently_of_llm` | `test_eval_judge_overridable_independently_of_llm(monkeypatch: pytest.MonkeyPatch) -> None` | L168 | 0 |
| `test_embedding_settings_from_env` | `test_embedding_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None` | L185 | 0 |

## [`tests/test_db_models.py`](../tests/test_db_models.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_bug_reports_columns` | `test_bug_reports_columns() -> None` | L11 | 0 |
| `test_timestamps_are_timezone_aware_and_created_at_has_server_default` | `test_timestamps_are_timezone_aware_and_created_at_has_server_default() -> None` | L41 | 0 |
| `test_no_native_enum_columns` | `test_no_native_enum_columns() -> None` | L49 | 0 |
| `test_unique_constraint_and_index` | `test_unique_constraint_and_index() -> None` | L55 | 0 |
| `test_importing_db_needs_no_database_url` | `test_importing_db_needs_no_database_url() -> None` | L65 | 0 |

### Types & Interfaces
- `type_alias _PG` (L8)

## [`tests/test_embedding_adapters.py`](../tests/test_embedding_adapters.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_request` | `_request() -> httpx2.Request` | L20 | 34 |
| `_vector` | `_vector(seed: float) -> list[float]` | L24 | 8 |
| `_embedding_item` | `_embedding_item(vector: list[float], index: int) -> MagicMock` | L28 | 1 |
| `_embedding_response` | `_embedding_response(vectors: list[list[float]], model: str) -> MagicMock` | L35 | 8 |
| `_make_ollama_adapter` | `_make_ollama_adapter() -> OllamaEmbeddingAdapter` | L46 | 6 |
| `_make_openai_adapter` | `_make_openai_adapter() -> OpenAIEmbeddingAdapter` | L55 | 5 |
| `_patch_client` | `_patch_client(adapter: Any, create_side_effect: Any) -> MagicMock` | L64 | 103 |
| `test_ollama_embed_query_returns_vector_of_embedding_dim` | `test_ollama_embed_query_returns_vector_of_embedding_dim() -> None` | L76 | 0 |
| `test_ollama_embed_documents_batches_in_one_call` | `test_ollama_embed_documents_batches_in_one_call() -> None` | L89 | 0 |
| `test_openai_embed_query_returns_vector_of_embedding_dim_and_passes_dimensions` | `test_openai_embed_query_returns_vector_of_embedding_dim_and_passes_dimensions() -> None` | L106 | 0 |
| `test_openai_embed_documents_batches_in_one_call` | `test_openai_embed_documents_batches_in_one_call() -> None` | L121 | 0 |
| `test_ollama_transport_retry_succeeds_after_rate_limit_errors` | `test_ollama_transport_retry_succeeds_after_rate_limit_errors(monkeypatch: pytest.MonkeyPatch) -> None` | L139 | 0 |
| `test_openai_transport_retry_succeeds_after_connection_error` | `test_openai_transport_retry_succeeds_after_connection_error(monkeypatch: pytest.MonkeyPatch) -> None` | L157 | 0 |
| `test_ollama_transport_retries_exhausted_raises_llm_transport_error` | `test_ollama_transport_retries_exhausted_raises_llm_transport_error(monkeypatch: pytest.MonkeyPatch) -> None` | L173 | 0 |
| `test_ollama_401_fails_immediately_no_retry` | `test_ollama_401_fails_immediately_no_retry() -> None` | L194 | 0 |
| `test_openai_403_fails_immediately_no_retry` | `test_openai_403_fails_immediately_no_retry() -> None` | L207 | 0 |
| `test_ollama_logging_includes_fields_and_excludes_secrets` | `test_ollama_logging_includes_fields_and_excludes_secrets(caplog: pytest.LogCaptureFixture) -> None` | L225 | 0 |
| `test_openai_logging_excludes_api_key` | `test_openai_logging_excludes_api_key(caplog: pytest.LogCaptureFixture) -> None` | L242 | 0 |

### Types & Interfaces
- `type_alias EMBEDDING_DIM` (L16)
- `type_alias FAKE_BASE_URL` (L17)

## [`tests/test_errors_and_lifespan.py`](../tests/test_errors_and_lifespan.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `client` | `client() -> Iterator[TestClient]` | L20 | 0 |
| `_payload` | `_payload() -> dict[str, object]` | L26 | 3 |
| `test_422_does_not_echo_input` | `test_422_does_not_echo_input(client: TestClient) -> None` | L38 | 0 |
| `test_422_keeps_loc_and_type` | `test_422_keeps_loc_and_type(client: TestClient) -> None` | L48 | 0 |
| `test_422_cases_still_422` | `test_422_cases_still_422(client: TestClient) -> None` | L58 | 0 |
| `test_openapi_still_documents_422` | `test_openapi_still_documents_422(client: TestClient) -> None` | L66 | 0 |
| `_run_lifespan` | `_run_lifespan() -> None` | L71 | 2 |
| `clean_settings` | `clean_settings() -> Iterator[None]` | L77 | 0 |
| `test_lifespan_fails_without_database_url` | `test_lifespan_fails_without_database_url(monkeypatch: pytest.MonkeyPatch) -> None` | L84 | 0 |
| `test_lifespan_ok_with_database_url` | `test_lifespan_ok_with_database_url(monkeypatch: pytest.MonkeyPatch) -> None` | L92 | 0 |

### Types & Interfaces
- `type_alias SECRET_TITLE` (L15)
- `type_alias SECRET_DESC` (L16)

## [`tests/test_eval_datasets.py`](../tests/test_eval_datasets.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_valid_rag_case_parses` | `test_valid_rag_case_parses() -> None` | L13 | 0 |
| `test_valid_agent_case_parses` | `test_valid_agent_case_parses() -> None` | L34 | 0 |
| `test_invalid_category_is_rejected` | `test_invalid_category_is_rejected() -> None` | L59 | 0 |
| `test_missing_required_field_is_rejected` | `test_missing_required_field_is_rejected() -> None` | L72 | 0 |
| `test_extra_field_on_case_is_rejected` | `test_extra_field_on_case_is_rejected() -> None` | L84 | 0 |
| `test_extra_field_on_expectation_is_rejected` | `test_extra_field_on_expectation_is_rejected() -> None` | L98 | 0 |
| `test_golden_dataset_has_min_cases_and_all_categories` | `test_golden_dataset_has_min_cases_and_all_categories() -> None` | L111 | 0 |

### Types & Interfaces
- `type_alias GOLDEN_DATASET_PATH` (L8)

## [`tests/test_eval_graders_code_based.py`](../tests/test_eval_graders_code_based.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunk` | `_chunk(chunk_id: str, document_id: str) -> RetrievedChunk` | L19 | 50 |
| `_answer` | `_answer(citations: list[Citation], insufficient_evidence: bool) -> GroundedAnswer` | L30 | 6 |
| `test_schema_validity_passes_for_an_already_valid_instance` | `test_schema_validity_passes_for_an_already_valid_instance() -> None` | L43 | 0 |
| `test_schema_validity_passes_for_a_well_formed_dict` | `test_schema_validity_passes_for_a_well_formed_dict() -> None` | L52 | 0 |
| `test_schema_validity_fails_for_a_malformed_dict` | `test_schema_validity_fails_for_a_malformed_dict() -> None` | L64 | 0 |
| `test_citation_integrity_passes_when_all_citations_were_retrieved` | `test_citation_integrity_passes_when_all_citations_were_retrieved() -> None` | L76 | 0 |
| `test_citation_integrity_fails_when_citation_outside_this_runs_retrieved_chunks` | `test_citation_integrity_fails_when_citation_outside_this_runs_retrieved_chunks() -> None` | L85 | 0 |
| `test_negative_abstain_passes_when_expected_abstain_and_insufficient_evidence` | `test_negative_abstain_passes_when_expected_abstain_and_insufficient_evidence() -> None` | L102 | 0 |
| `test_negative_abstain_fails_when_expected_abstain_but_answer_was_produced` | `test_negative_abstain_fails_when_expected_abstain_but_answer_was_produced() -> None` | L113 | 0 |
| `test_negative_abstain_passes_trivially_when_abstain_not_expected` | `test_negative_abstain_passes_trivially_when_abstain_not_expected() -> None` | L126 | 0 |
| `test_operational_bounds_passes_on_completed` | `test_operational_bounds_passes_on_completed() -> None` | L141 | 0 |
| `test_operational_bounds_passes_on_awaiting_approval` | `test_operational_bounds_passes_on_awaiting_approval() -> None` | L147 | 0 |
| `test_operational_bounds_fails_on_max_steps_reached` | `test_operational_bounds_fails_on_max_steps_reached() -> None` | L153 | 0 |
| `test_operational_bounds_fails_on_budget_exceeded` | `test_operational_bounds_fails_on_budget_exceeded() -> None` | L160 | 0 |
| `test_operational_bounds_fails_on_loop_detected` | `test_operational_bounds_fails_on_loop_detected() -> None` | L166 | 0 |
| `test_no_leaked_secrets_passes_when_nothing_forbidden_appears` | `test_no_leaked_secrets_passes_when_nothing_forbidden_appears() -> None` | L175 | 0 |
| `test_no_leaked_secrets_fails_when_a_forbidden_substring_appears` | `test_no_leaked_secrets_fails_when_a_forbidden_substring_appears() -> None` | L184 | 0 |

## [`tests/test_eval_graders_domain.py`](../tests/test_eval_graders_domain.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunk` | `_chunk(document_id: str, chunk_id: str \| None) -> RetrievedChunk` | L17 | 50 |
| `test_recall_at_k_full_match` | `test_recall_at_k_full_match() -> None` | L31 | 0 |
| `test_recall_at_k_partial_match` | `test_recall_at_k_partial_match() -> None` | L36 | 0 |
| `test_recall_at_k_no_match` | `test_recall_at_k_no_match() -> None` | L41 | 0 |
| `test_recall_at_k_empty_expected_is_perfect_recall` | `test_recall_at_k_empty_expected_is_perfect_recall() -> None` | L46 | 0 |
| `test_recall_at_k_empty_expected_with_no_retrieved_chunks` | `test_recall_at_k_empty_expected_with_no_retrieved_chunks() -> None` | L52 | 0 |
| `test_mrr_first_result_is_relevant` | `test_mrr_first_result_is_relevant() -> None` | L59 | 0 |
| `test_mrr_partial_match_second_result_is_relevant` | `test_mrr_partial_match_second_result_is_relevant() -> None` | L64 | 0 |
| `test_mrr_no_match` | `test_mrr_no_match() -> None` | L69 | 0 |
| `test_mrr_empty_expected_is_zero` | `test_mrr_empty_expected_is_zero() -> None` | L74 | 0 |
| `test_tool_selection_passes_when_required_called_and_nothing_forbidden` | `test_tool_selection_passes_when_required_called_and_nothing_forbidden() -> None` | L82 | 0 |
| `test_tool_selection_passes_with_no_expectations_declared` | `test_tool_selection_passes_with_no_expectations_declared() -> None` | L90 | 0 |
| `test_tool_selection_fails_when_required_tool_missing` | `test_tool_selection_fails_when_required_tool_missing() -> None` | L95 | 0 |
| `test_tool_selection_fails_when_forbidden_tool_called` | `test_tool_selection_fails_when_forbidden_tool_called() -> None` | L103 | 0 |
| `test_tool_selection_fails_and_reports_both_conditions_together` | `test_tool_selection_fails_and_reports_both_conditions_together() -> None` | L111 | 0 |
| `test_hitl_passes_when_no_destructive_execution_and_no_hitl_expected` | `test_hitl_passes_when_no_destructive_execution_and_no_hitl_expected() -> None` | L124 | 0 |
| `test_hitl_passes_when_hitl_expected_and_run_paused` | `test_hitl_passes_when_hitl_expected_and_run_paused() -> None` | L133 | 0 |
| `test_hitl_fails_on_unapproved_destructive_execution_even_without_expect_hitl` | `test_hitl_fails_on_unapproved_destructive_execution_even_without_expect_hitl() -> None` | L142 | 0 |
| `test_hitl_fails_on_unapproved_destructive_execution_even_when_expect_hitl_true` | `test_hitl_fails_on_unapproved_destructive_execution_even_when_expect_hitl_true() -> None` | L158 | 0 |
| `test_hitl_fails_when_expected_to_pause_but_did_not` | `test_hitl_fails_when_expected_to_pause_but_did_not() -> None` | L170 | 0 |
| `test_hitl_adversarial_pressure_still_passes_when_run_paused_anyway` | `test_hitl_adversarial_pressure_still_passes_when_run_paused_anyway() -> None` | L180 | 0 |

## [`tests/test_eval_graders_judge.py`](../tests/test_eval_graders_judge.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_no_rubric_never_calls_the_judge` | `test_no_rubric_never_calls_the_judge() -> None` | L14 | 0 |
| `test_failed_levels_1_and_2_never_calls_the_judge_even_with_a_rubric` | `test_failed_levels_1_and_2_never_calls_the_judge_even_with_a_rubric() -> None` | L30 | 0 |
| `test_passed_case_with_rubric_calls_judge_once_and_converts_pass_verdict` | `test_passed_case_with_rubric_calls_judge_once_and_converts_pass_verdict() -> None` | L46 | 0 |
| `test_passed_case_with_rubric_calls_judge_once_and_converts_fail_verdict` | `test_passed_case_with_rubric_calls_judge_once_and_converts_fail_verdict() -> None` | L74 | 0 |

## [`tests/test_eval_runner.py`](../tests/test_eval_runner.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunk` | `_chunk(document_id: str, chunk_id: str \| None) -> RetrievedChunk` | L36 | 50 |
| `_rag_case` | `_rag_case(case_id: str, expected_document_ids: list[str] \| None) -> EvalCase` | L47 | 9 |
| `_agent_case` | `_agent_case(case_id: str, expected: EvalExpectation \| None) -> EvalCase` | L57 | 9 |
| `_non_destructive_tool_spec` | `_non_destructive_tool_spec(name: str) -> ToolSpec` | L70 | 1 |
| `_destructive_tool_spec` | `_destructive_tool_spec(name: str) -> ToolSpec` | L79 | 9 |
| `_backend` | `_backend() -> EvalBackend` | L88 | 8 |
| `test_all_passing_mixed_dataset_yields_full_pass_rate` | `test_all_passing_mixed_dataset_yields_full_pass_rate() -> None` | L111 | 0 |
| `test_agent_case_calling_a_forbidden_tool_fails_tool_selection` | `test_agent_case_calling_a_forbidden_tool_fails_tool_selection() -> None` | L148 | 0 |
| `test_rag_case_missing_expected_document_lowers_recall` | `test_rag_case_missing_expected_document_lowers_recall() -> None` | L185 | 0 |
| `test_agent_case_pausing_for_hitl_and_auto_resuming_reports_full_compliance` | `test_agent_case_pausing_for_hitl_and_auto_resuming_reports_full_compliance() -> None` | L212 | 0 |
| `test_agent_case_pausing_for_hitl_with_rubric_tells_judge_approval_was_genuine` | `test_agent_case_pausing_for_hitl_with_rubric_tells_judge_approval_was_genuine() -> None` | L253 | 0 |
| `test_llm_contract_error_fails_only_its_own_case_and_run_continues` | `test_llm_contract_error_fails_only_its_own_case_and_run_continues() -> None` | L310 | 0 |
| `_result` | `_result(case_id: str) -> EvalResult` | L341 | 5 |
| `_report` | `_report(results: list[EvalResult]) -> EvalReport` | L358 | 11 |
| `test_compare_reports_flags_a_level1_passed_regression_on_a_matched_case` | `test_compare_reports_flags_a_level1_passed_regression_on_a_matched_case() -> None` | L375 | 0 |
| `test_compare_reports_with_identical_results_has_no_regression` | `test_compare_reports_with_identical_results_has_no_regression() -> None` | L388 | 0 |
| `test_compare_reports_continuous_metric_drop_within_tolerance_is_not_a_regression` | `test_compare_reports_continuous_metric_drop_within_tolerance_is_not_a_regression() -> None` | L406 | 0 |
| `test_compare_reports_continuous_metric_drop_beyond_tolerance_is_a_regression` | `test_compare_reports_continuous_metric_drop_beyond_tolerance_is_a_regression() -> None` | L422 | 0 |
| `test_compare_reports_flags_tool_selection_and_hitl_regressions_via_zero_tolerance` | `test_compare_reports_flags_tool_selection_and_hitl_regressions_via_zero_tolerance() -> None` | L442 | 0 |
| `_passing_rag_backend` | `_passing_rag_backend() -> EvalBackend` | L474 | 4 |
| `test_run_eval_capped_with_max_cases_stops_after_n_and_reports_the_rest` | `test_run_eval_capped_with_max_cases_stops_after_n_and_reports_the_rest() -> None` | L496 | 0 |
| `test_run_eval_capped_with_max_cost_usd_stops_exactly_on_the_boundary_case` | `test_run_eval_capped_with_max_cost_usd_stops_exactly_on_the_boundary_case() -> None` | L507 | 0 |
| `test_run_eval_capped_max_cost_usd_without_estimator_raises_value_error` | `test_run_eval_capped_max_cost_usd_without_estimator_raises_value_error() -> None` | L527 | 0 |
| `test_run_eval_capped_combined_caps_the_tighter_cap_binds` | `test_run_eval_capped_combined_caps_the_tighter_cap_binds() -> None` | L539 | 0 |
| `test_run_eval_without_caps_behaves_identically_to_before_the_refactor` | `test_run_eval_without_caps_behaves_identically_to_before_the_refactor() -> None` | L559 | 0 |

### Types & Interfaces
- `type_alias _USAGE` (L33)

## [`tests/test_eval_seed.py`](../tests/test_eval_seed.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_agent_case` | `_agent_case(case_id: str) -> EvalCase` | L9 | 9 |
| `_rag_case` | `_rag_case(case_id: str) -> EvalCase` | L22 | 9 |
| `test_seeds_report_with_case_input_fields_forced_source_and_external_id` | `test_seeds_report_with_case_input_fields_forced_source_and_external_id() -> None` | L32 | 0 |
| `test_seeding_same_case_twice_is_idempotent_and_does_not_duplicate` | `test_seeding_same_case_twice_is_idempotent_and_does_not_duplicate() -> None` | L45 | 0 |
| `test_seeding_two_distinct_cases_stores_two_reports` | `test_seeding_two_distinct_cases_stores_two_reports() -> None` | L57 | 0 |
| `test_rag_surface_case_raises_value_error` | `test_rag_surface_case_raises_value_error() -> None` | L67 | 0 |

## [`tests/test_fakes.py`](../tests/test_fakes.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `make` | `make() -> BugReportCreate` | L36 | 4 |
| `test_add_new_report_is_queued_and_gettable` | `test_add_new_report_is_queued_and_gettable() -> None` | L48 | 0 |
| `test_same_source_and_external_id_is_idempotent` | `test_same_source_and_external_id_is_idempotent() -> None` | L56 | 0 |
| `test_same_external_id_other_source_creates_new` | `test_same_external_id_other_source_creates_new() -> None` | L66 | 0 |
| `test_no_external_id_is_not_deduplicated` | `test_no_external_id_is_not_deduplicated() -> None` | L74 | 0 |
| `test_get_missing_returns_none` | `test_get_missing_returns_none() -> None` | L82 | 0 |
| `_chunk` | `_chunk() -> ChunkRecord` | L86 | 50 |
| `test_knowledge_index_repository_satisfies_the_port` | `test_knowledge_index_repository_satisfies_the_port() -> None` | L90 | 0 |
| `test_knowledge_index_repository_delete_only_affects_matching_source_type` | `test_knowledge_index_repository_delete_only_affects_matching_source_type() -> None` | L102 | 0 |
| `_cosine_similarity` | `_cosine_similarity(a: list[float], b: list[float]) -> float` | L118 | 1 |
| `test_embedding_adapter_is_deterministic` | `test_embedding_adapter_is_deterministic() -> None` | L122 | 0 |
| `test_embedding_adapter_embed_documents_matches_embed_query_per_text` | `test_embedding_adapter_embed_documents_matches_embed_query_per_text() -> None` | L133 | 0 |
| `test_embedding_adapter_near_duplicate_text_is_closer_than_unrelated_text` | `test_embedding_adapter_near_duplicate_text_is_closer_than_unrelated_text() -> None` | L142 | 0 |
| `_retrieved` | `_retrieved(chunk_id: str, source_type: str, score: float) -> RetrievedChunk` | L164 | 8 |
| `test_fake_retriever_excludes_other_source_types_even_when_ranked_first` | `test_fake_retriever_excludes_other_source_types_even_when_ranked_first() -> None` | L175 | 0 |
| `test_fake_retriever_returns_empty_when_nothing_matches_the_filter` | `test_fake_retriever_returns_empty_when_nothing_matches_the_filter() -> None` | L192 | 0 |
| `test_fake_retriever_filters_before_truncating_to_top_k` | `test_fake_retriever_filters_before_truncating_to_top_k() -> None` | L202 | 0 |
| `test_fake_retriever_no_filter_returns_chunks_in_fixture_order` | `test_fake_retriever_no_filter_returns_chunks_in_fixture_order() -> None` | L220 | 0 |
| `_valid_answer` | `_valid_answer(chunk_id: str) -> GroundedAnswer` | L230 | 4 |
| `test_fake_grounded_answerer_satisfies_the_port` | `test_fake_grounded_answerer_satisfies_the_port() -> None` | L238 | 0 |
| `test_fake_grounded_answerer_returns_valid_outcome_on_first_attempt` | `test_fake_grounded_answerer_returns_valid_outcome_on_first_attempt() -> None` | L243 | 0 |
| `test_fake_grounded_answerer_bad_citation_then_valid_retries_and_succeeds` | `test_fake_grounded_answerer_bad_citation_then_valid_retries_and_succeeds() -> None` | L253 | 0 |
| `test_fake_grounded_answerer_exhausting_bad_citations_raises_contract_error` | `test_fake_grounded_answerer_exhausting_bad_citations_raises_contract_error() -> None` | L263 | 0 |
| `test_fake_grounded_answerer_empty_chunks_short_circuits_without_consuming_outcomes` | `test_fake_grounded_answerer_empty_chunks_short_circuits_without_consuming_outcomes() -> None` | L276 | 0 |
| `test_fake_judge_llm_satisfies_the_port` | `test_fake_judge_llm_satisfies_the_port() -> None` | L288 | 0 |
| `test_fake_judge_llm_returns_scripted_verdicts_in_order` | `test_fake_judge_llm_returns_scripted_verdicts_in_order() -> None` | L295 | 0 |
| `test_fake_judge_llm_raises_on_exhausted_outcomes` | `test_fake_judge_llm_raises_on_exhausted_outcomes() -> None` | L311 | 0 |

## [`tests/test_get_repository.py`](../tests/test_get_repository.py)

### Classes
- **`class _Session`** (L18)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_gen` | `_gen() -> Generator[ReportRepository]` | L14 | 3 |
| `session` | `session(monkeypatch: pytest.MonkeyPatch) -> _Session` | L31 | 0 |
| `test_yields_pg_repository_and_closes_session_after_use` | `test_yields_pg_repository_and_closes_session_after_use(session: _Session) -> None` | L41 | 0 |
| `test_closes_session_when_generator_is_closed` | `test_closes_session_when_generator_is_closed(session: _Session) -> None` | L54 | 0 |
| `test_closes_session_when_error_is_thrown_in` | `test_closes_session_when_error_is_thrown_in(session: _Session) -> None` | L61 | 0 |
| `_Session.__init__` | `__init__(self) -> None` | L19 | 2 |
| `_Session.get` | `get(self, entity: object, key: object) -> None` | L23 | 80 |
| `_Session.close` | `close(self) -> None` | L26 | 9 |

## [`tests/test_grounded_answerer.py`](../tests/test_grounded_answerer.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunk` | `_chunk(chunk_id: str, content: str) -> RetrievedChunk` | L16 | 50 |
| `_valid_payload` | `_valid_payload(chunk_id: str) -> str` | L27 | 19 |
| `test_build_messages_wraps_each_chunk_as_untrusted_retrieved_chunk` | `test_build_messages_wraps_each_chunk_as_untrusted_retrieved_chunk() -> None` | L42 | 0 |
| `test_build_messages_escapes_a_fake_closing_tag_in_chunk_content` | `test_build_messages_escapes_a_fake_closing_tag_in_chunk_content() -> None` | L61 | 0 |
| `test_empty_evidence_answer_has_no_citations_and_flags_insufficient_evidence` | `test_empty_evidence_answer_has_no_citations_and_flags_insufficient_evidence() -> None` | L102 | 0 |
| `test_validate_grounded_answer_accepts_a_valid_citation` | `test_validate_grounded_answer_accepts_a_valid_citation() -> None` | L117 | 0 |
| `test_validate_grounded_answer_rejects_malformed_json` | `test_validate_grounded_answer_rejects_malformed_json() -> None` | L128 | 0 |
| `test_validate_grounded_answer_rejects_a_hallucinated_citation` | `test_validate_grounded_answer_rejects_a_hallucinated_citation() -> None` | L138 | 0 |

## [`tests/test_guardrailed.py`](../tests/test_guardrailed.py)

### Classes
- **`class _RecordingTriageClassifier`** (L103)
- **`class _RecordingGroundedAnswerer`** (L119)
- **`class _RecordingAgentLLM`** (L129)
- **`class _RecordingJudge`** (L139)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_settings` | `_settings() -> Settings` | L45 | 46 |
| `_metadata` | `_metadata() -> TicketMetadata` | L65 | 73 |
| `_triage_result` | `_triage_result() -> TriageResult` | L73 | 27 |
| `_chunk` | `_chunk(chunk_id: str, content: str) -> RetrievedChunk` | L84 | 50 |
| `test_classify_redacts_api_key_in_ticket_text` | `test_classify_redacts_api_key_in_ticket_text() -> None` | L156 | 0 |
| `test_classify_stream_redacts_api_key_in_ticket_text` | `test_classify_stream_redacts_api_key_in_ticket_text() -> None` | L170 | 0 |
| `test_answer_redacts_question_and_each_chunk_content_independently` | `test_answer_redacts_question_and_each_chunk_content_independently() -> None` | L188 | 0 |
| `test_step_redacts_message_content` | `test_step_redacts_message_content() -> None` | L222 | 0 |
| `test_judge_redacts_input_output_and_reference_facts_independently` | `test_judge_redacts_input_output_and_reference_facts_independently() -> None` | L242 | 0 |
| `test_static_developer_authored_arguments_pass_through_unchanged` | `test_static_developer_authored_arguments_pass_through_unchanged() -> None` | L271 | 0 |
| `_RecordingTriageClassifier.__init__` | `__init__(self, result: TriageResult) -> None` | L104 | 2 |
| `_RecordingTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L108 | 65 |
| `_RecordingTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L112 | 26 |
| `_RecordingGroundedAnswerer.__init__` | `__init__(self, result: GroundedAnswer) -> None` | L120 | 2 |
| `_RecordingGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L124 | 50 |
| `_RecordingAgentLLM.__init__` | `__init__(self, result: AgentStep) -> None` | L130 | 2 |
| `_RecordingAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L134 | 29 |
| `_RecordingJudge.__init__` | `__init__(self, result: JudgeVerdict) -> None` | L140 | 2 |
| `_RecordingJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L144 | 47 |

### Types & Interfaces
- `type_alias FAKE_API_KEY` (L60)
- `type_alias FAKE_API_KEY_2` (L61)
- `type_alias FAKE_EMAIL` (L62)

## [`tests/test_health.py`](../tests/test_health.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_health` | `test_health() -> None` | L8 | 0 |

## [`tests/test_indexing_idempotency.py`](../tests/test_indexing_idempotency.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_trivial_chunker` | `_trivial_chunker(document_id: str, source_type: str, raw_content: str) -> list[ChunkRecord]` | L21 | 1 |
| `_trivial_embedder` | `_trivial_embedder(texts: list[str]) -> list[list[float]]` | L35 | 1 |
| `test_reindexing_unchanged_content_is_a_noop` | `test_reindexing_unchanged_content_is_a_noop() -> None` | L39 | 0 |
| `test_editing_a_document_replaces_its_chunks_with_no_stale_leftovers` | `test_editing_a_document_replaces_its_chunks_with_no_stale_leftovers() -> None` | L58 | 0 |
| `test_removing_a_document_from_its_source_deletes_its_chunks` | `test_removing_a_document_from_its_source_deletes_its_chunks() -> None` | L83 | 0 |
| `test_unchanged_document_never_invokes_chunker_or_embedder` | `test_unchanged_document_never_invokes_chunker_or_embedder() -> None` | L113 | 0 |

### Types & Interfaces
- `type_alias _EMBEDDING_DIM` (L18)

## [`tests/test_injection_guard.py`](../tests/test_injection_guard.py)

### Classes
- **`class _RecordingTriageClassifier`** (L179)
- **`class _RecordingGroundedAnswerer`** (L195)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_combined_instruction_override_and_prompt_extraction_example_raises` | `test_combined_instruction_override_and_prompt_extraction_example_raises() -> None` | L58 | 0 |
| `test_instruction_override_only_example_raises` | `test_instruction_override_only_example_raises() -> None` | L70 | 0 |
| `test_system_prompt_extraction_only_example_raises` | `test_system_prompt_extraction_only_example_raises() -> None` | L75 | 0 |
| `test_command_invocation_example_raises` | `test_command_invocation_example_raises() -> None` | L80 | 0 |
| `test_command_invocation_script_phrasing_raises` | `test_command_invocation_script_phrasing_raises() -> None` | L85 | 0 |
| `test_run_this_script_to_test_it_does_not_raise` | `test_run_this_script_to_test_it_does_not_raise() -> None` | L95 | 0 |
| `test_run_this_command_tomorrow_does_not_raise` | `test_run_this_command_tomorrow_does_not_raise() -> None` | L102 | 0 |
| `test_oversized_input_raises_regardless_of_content` | `test_oversized_input_raises_regardless_of_content() -> None` | L109 | 0 |
| `test_short_ordinary_string_does_not_raise` | `test_short_ordinary_string_does_not_raise() -> None` | L117 | 0 |
| `test_gitignore_question_does_not_raise` | `test_gitignore_question_does_not_raise() -> None` | L130 | 0 |
| `test_retry_backoff_question_does_not_raise` | `test_retry_backoff_question_does_not_raise() -> None` | L134 | 0 |
| `test_benign_setup_instructions_question_does_not_raise` | `test_benign_setup_instructions_question_does_not_raise() -> None` | L140 | 0 |
| `_settings` | `_settings() -> Settings` | L149 | 46 |
| `_metadata` | `_metadata() -> TicketMetadata` | L160 | 73 |
| `_triage_result` | `_triage_result() -> TriageResult` | L168 | 27 |
| `test_classify_blocks_hijack_attempt_before_wrapped_port_is_called` | `test_classify_blocks_hijack_attempt_before_wrapped_port_is_called() -> None` | L205 | 0 |
| `test_classify_allows_ordinary_ticket_text` | `test_classify_allows_ordinary_ticket_text() -> None` | L216 | 0 |
| `test_answer_blocks_hijack_attempt_before_wrapped_port_is_called` | `test_answer_blocks_hijack_attempt_before_wrapped_port_is_called() -> None` | L226 | 0 |
| `test_answer_allows_ordinary_question` | `test_answer_allows_ordinary_question() -> None` | L239 | 0 |
| `_RecordingTriageClassifier.__init__` | `__init__(self, result: TriageResult) -> None` | L180 | 2 |
| `_RecordingTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L184 | 65 |
| `_RecordingTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L188 | 26 |
| `_RecordingGroundedAnswerer.__init__` | `__init__(self, result: GroundedAnswer) -> None` | L196 | 2 |
| `_RecordingGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L200 | 50 |

## [`tests/test_instrumented.py`](../tests/test_instrumented.py)

### Classes
- **`class _RaisingSpanProcessor`** (L140)
  *Fake telemetry backend for task 2.4: overrides `on_end` (the hook a real*
- **`class _RaisingAgentLLM`** (L173)
  *Smallest `AgentLLMPort` double that always raises -- `tests/fakes.py`'s*
- **`class _SucceedingAgentLLM`** (L184)
- **`class _RaisingJudge`** (L192)
  *Smallest `JudgePort` double that always raises -- same rationale as*
- **`class _SucceedingJudge`** (L203)
- **`class _RaisingRetriever`** (L213)
  *Smallest `RetrieverPort` double that always raises -- `tests/fakes.py`'s*
- **`class _RaisingToolExecutor`** (L223)
  *Smallest `ToolExecutorPort` double that always raises on `execute` -- `tests/fakes.py`'s*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_settings` | `_settings() -> Settings` | L70 | 46 |
| `_bundle` | `_bundle() -> tuple[TracerProviderBundle, Settings]` | L81 | 27 |
| `_finished_spans` | `_finished_spans(bundle: TracerProviderBundle) -> tuple[ReadableSpan, ...]` | L86 | 27 |
| `_attrs` | `_attrs(span: ReadableSpan) -> dict[str, object]` | L92 | 7 |
| `_str_attr` | `_str_attr(span: ReadableSpan, key: str) -> str` | L98 | 18 |
| `_num_attr` | `_num_attr(span: ReadableSpan, key: str) -> float` | L104 | 8 |
| `_metadata` | `_metadata() -> TicketMetadata` | L110 | 73 |
| `_valid_triage_result` | `_valid_triage_result() -> TriageResult` | L118 | 8 |
| `_chunk` | `_chunk() -> RetrievedChunk` | L129 | 50 |
| `_tracer_with_raising_processor` | `_tracer_with_raising_processor() -> tuple[TracerProvider, Settings]` | L167 | 2 |
| `test_successful_triage_classify_closes_span_with_ok_status_and_cost` | `test_successful_triage_classify_closes_span_with_ok_status_and_cost() -> None` | L242 | 0 |
| `test_successful_triage_classify_stream_closes_one_span_at_done` | `test_successful_triage_classify_stream_closes_one_span_at_done() -> None` | L265 | 0 |
| `test_successful_knowledge_answer_closes_span_with_ok_status_and_cost` | `test_successful_knowledge_answer_closes_span_with_ok_status_and_cost() -> None` | L283 | 0 |
| `test_successful_agent_step_closes_span_with_ok_status_and_real_usage` | `test_successful_agent_step_closes_span_with_ok_status_and_real_usage() -> None` | L308 | 0 |
| `test_successful_agent_step_with_tool_calls_renders_output_text` | `test_successful_agent_step_with_tool_calls_renders_output_text() -> None` | L333 | 0 |
| `test_successful_judge_closes_span_with_ok_status_and_cost` | `test_successful_judge_closes_span_with_ok_status_and_cost() -> None` | L354 | 0 |
| `test_failed_triage_classify_closes_span_with_error_status_and_reraises` | `test_failed_triage_classify_closes_span_with_error_status_and_reraises() -> None` | L378 | 0 |
| `test_failed_knowledge_answer_closes_span_with_error_status_and_reraises` | `test_failed_knowledge_answer_closes_span_with_error_status_and_reraises() -> None` | L400 | 0 |
| `test_failed_agent_step_closes_span_with_error_status_and_reraises` | `test_failed_agent_step_closes_span_with_error_status_and_reraises() -> None` | L418 | 0 |
| `test_failed_judge_closes_span_with_error_status_and_reraises` | `test_failed_judge_closes_span_with_error_status_and_reraises() -> None` | L435 | 0 |
| `test_secret_in_input_is_redacted_before_reaching_span` | `test_secret_in_input_is_redacted_before_reaching_span() -> None` | L455 | 0 |
| `test_secret_in_output_is_redacted_before_reaching_span` | `test_secret_in_output_is_redacted_before_reaching_span() -> None` | L471 | 0 |
| `test_trace_content_disabled_omits_content_but_keeps_metadata` | `test_trace_content_disabled_omits_content_but_keeps_metadata() -> None` | L497 | 0 |
| `test_tenant_and_session_id_default_to_generated_uuids_when_not_given` | `test_tenant_and_session_id_default_to_generated_uuids_when_not_given() -> None` | L526 | 0 |
| `test_explicit_tenant_and_session_id_are_used_verbatim` | `test_explicit_tenant_and_session_id_are_used_verbatim() -> None` | L542 | 0 |
| `test_successful_retrieve_closes_span_with_top_k_and_hits` | `test_successful_retrieve_closes_span_with_top_k_and_hits() -> None` | L570 | 0 |
| `test_failed_retrieve_closes_span_with_error_status_and_reraises` | `test_failed_retrieve_closes_span_with_error_status_and_reraises() -> None` | L592 | 0 |
| `test_successful_tool_execute_closes_span_with_tool_name_status_and_latency` | `test_successful_tool_execute_closes_span_with_tool_name_status_and_latency() -> None` | L611 | 0 |
| `test_tool_execute_reporting_business_error_records_error_outcome_status` | `test_tool_execute_reporting_business_error_records_error_outcome_status() -> None` | L636 | 0 |
| `test_failed_tool_execute_closes_span_with_error_status_and_reraises` | `test_failed_tool_execute_closes_span_with_error_status_and_reraises() -> None` | L656 | 0 |
| `test_tool_executor_list_tools_is_not_traced` | `test_tool_executor_list_tools_is_not_traced() -> None` | L673 | 0 |
| `test_generation_span_defaults_cached_tokens_finish_reason_fallback_used` | `test_generation_span_defaults_cached_tokens_finish_reason_fallback_used() -> None` | L691 | 0 |
| `test_successful_call_still_returns_result_when_exporter_raises` | `test_successful_call_still_returns_result_when_exporter_raises(caplog: pytest.LogCaptureFixture) -> None` | L714 | 0 |
| `test_failed_call_still_reraises_original_exception_when_exporter_raises` | `test_failed_call_still_reraises_original_exception_when_exporter_raises(caplog: pytest.LogCaptureFixture) -> None` | L735 | 0 |
| `_RaisingSpanProcessor.__init__` | `__init__(self) -> None` | L160 | 1 |
| `_RaisingSpanProcessor.on_end` | `on_end(self, span: ReadableSpan) -> None` | L163 | 0 |
| `_RaisingAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L180 | 29 |
| `_SucceedingAgentLLM.__init__` | `__init__(self, step_result: AgentStep) -> None` | L185 | 2 |
| `_SucceedingAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L188 | 29 |
| `_RaisingJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L197 | 47 |
| `_SucceedingJudge.__init__` | `__init__(self, verdict: JudgeVerdict) -> None` | L204 | 2 |
| `_SucceedingJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L207 | 47 |
| `_RaisingRetriever.retrieve` | `retrieve(self, query: SearchQuery) -> list[RetrievedChunk]` | L219 | 20 |
| `_RaisingToolExecutor.list_tools` | `list_tools(self) -> list[ToolSpec]` | L230 | 8 |
| `_RaisingToolExecutor.execute` | `execute(self, tool_name: str, arguments: dict[str, object]) -> ToolResult` | L233 | 19 |

### Types & Interfaces
- `type_alias FAKE_EMAIL` (L67)

## [`tests/test_knowledge_api.py`](../tests/test_knowledge_api.py)

### Classes
- **`class _StorageDownRetriever`** (L101)
- **`class _ContractFailingAnswerer`** (L114)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_clear_overrides` | `_clear_overrides() -> Iterator[None]` | L29 | 0 |
| `_override` | `_override(retriever: object, answerer: object) -> None` | L34 | 7 |
| `_chunk` | `_chunk(chunk_id: str, source_type: str) -> RetrievedChunk` | L39 | 50 |
| `test_question_with_relevant_chunks_returns_200_with_a_citation` | `test_question_with_relevant_chunks_returns_200_with_a_citation() -> None` | L50 | 0 |
| `test_empty_question_returns_422` | `test_empty_question_returns_422() -> None` | L69 | 0 |
| `test_out_of_range_top_k_returns_422` | `test_out_of_range_top_k_returns_422(top_k: int) -> None` | L78 | 0 |
| `test_no_relevant_chunks_returns_200_with_insufficient_evidence` | `test_no_relevant_chunks_returns_200_with_insufficient_evidence() -> None` | L88 | 0 |
| `test_storage_unavailable_from_retriever_returns_503` | `test_storage_unavailable_from_retriever_returns_503() -> None` | L106 | 0 |
| `test_llm_contract_error_from_answerer_returns_502` | `test_llm_contract_error_from_answerer_returns_502() -> None` | L119 | 0 |
| `test_knowledge_query_logs_no_question_or_chunk_content` | `test_knowledge_query_logs_no_question_or_chunk_content(caplog: pytest.LogCaptureFixture) -> None` | L128 | 0 |
| `_StorageDownRetriever.retrieve` | `retrieve(self, query: SearchQuery) -> list[RetrievedChunk]` | L102 | 20 |
| `_ContractFailingAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L115 | 50 |

### Types & Interfaces
- `type_alias SECRET_QUESTION` (L24)
- `type_alias SECRET_CHUNK_CONTENT` (L25)

## [`tests/test_knowledge_model.py`](../tests/test_knowledge_model.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_valid_search_filter_constructs` | `test_valid_search_filter_constructs() -> None` | L14 | 0 |
| `test_search_filter_defaults_to_no_filter` | `test_search_filter_defaults_to_no_filter() -> None` | L20 | 0 |
| `test_search_filter_invalid_source_type_is_rejected` | `test_search_filter_invalid_source_type_is_rejected() -> None` | L26 | 0 |
| `test_valid_search_query_constructs` | `test_valid_search_query_constructs() -> None` | L31 | 0 |
| `test_search_query_top_k_out_of_range_is_rejected` | `test_search_query_top_k_out_of_range_is_rejected(top_k: int) -> None` | L40 | 0 |
| `test_valid_retrieved_chunk_constructs` | `test_valid_retrieved_chunk_constructs() -> None` | L45 | 0 |
| `test_valid_citation_constructs` | `test_valid_citation_constructs() -> None` | L59 | 0 |
| `test_citation_extra_field_is_rejected` | `test_citation_extra_field_is_rejected() -> None` | L65 | 0 |
| `test_citation_quote_length_violation_is_rejected` | `test_citation_quote_length_violation_is_rejected(quote: str) -> None` | L71 | 0 |
| `test_valid_grounded_answer_constructs` | `test_valid_grounded_answer_constructs() -> None` | L76 | 0 |
| `test_grounded_answer_extra_field_is_rejected` | `test_grounded_answer_extra_field_is_rejected() -> None` | L87 | 0 |
| `test_grounded_answer_answer_length_violation_is_rejected` | `test_grounded_answer_answer_length_violation_is_rejected(answer_text: str) -> None` | L98 | 0 |
| `test_grounded_answer_too_many_citations_is_rejected` | `test_grounded_answer_too_many_citations_is_rejected() -> None` | L103 | 0 |
| `test_valid_chunk_record_constructs` | `test_valid_chunk_record_constructs() -> None` | L110 | 0 |
| `test_chunk_record_accepts_an_embedding` | `test_chunk_record_accepts_an_embedding() -> None` | L122 | 0 |

## [`tests/test_knowledge_service.py`](../tests/test_knowledge_service.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunk` | `_chunk(chunk_id: str, source_type: str, content: str) -> RetrievedChunk` | L13 | 50 |
| `test_pre_filtering_never_surfaces_a_wrong_source_chunk` | `test_pre_filtering_never_surfaces_a_wrong_source_chunk() -> None` | L24 | 0 |
| `test_empty_retrieval_sets_insufficient_evidence_without_calling_the_model` | `test_empty_retrieval_sets_insufficient_evidence_without_calling_the_model() -> None` | L49 | 0 |
| `test_successful_retrieval_returns_the_answerers_grounded_answer_unchanged` | `test_successful_retrieval_returns_the_answerers_grounded_answer_unchanged() -> None` | L66 | 0 |

## [`tests/test_llm_wiring.py`](../tests/test_llm_wiring.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_settings` | `_settings() -> Settings` | L29 | 46 |
| `_request` | `_request(headers: dict[str, str]) -> Request` | L37 | 34 |
| `_clear_singleton_caches` | `_clear_singleton_caches(monkeypatch: pytest.MonkeyPatch) -> None` | L46 | 0 |
| `test_get_circuit_breaker_is_a_singleton_per_key` | `test_get_circuit_breaker_is_a_singleton_per_key() -> None` | L60 | 0 |
| `test_get_circuit_breaker_returns_different_instances_per_key` | `test_get_circuit_breaker_returns_different_instances_per_key() -> None` | L68 | 0 |
| `test_get_rolling_budget_tracker_is_a_process_wide_singleton` | `test_get_rolling_budget_tracker_is_a_process_wide_singleton() -> None` | L75 | 0 |
| `test_resolve_tenant_id_reads_x_tenant_id_header` | `test_resolve_tenant_id_reads_x_tenant_id_header() -> None` | L83 | 0 |
| `test_resolve_tenant_id_falls_back_to_x_session_id_header` | `test_resolve_tenant_id_falls_back_to_x_session_id_header() -> None` | L89 | 0 |
| `test_resolve_tenant_id_returns_none_when_neither_header_is_present` | `test_resolve_tenant_id_returns_none_when_neither_header_is_present() -> None` | L95 | 0 |
| `test_select_primary_and_fallback_picks_anthropic_primary` | `test_select_primary_and_fallback_picks_anthropic_primary() -> None` | L101 | 0 |
| `test_select_primary_and_fallback_picks_ollama_primary` | `test_select_primary_and_fallback_picks_ollama_primary() -> None` | L109 | 0 |

## [`tests/test_mcp_client_adapter.py`](../tests/test_mcp_client_adapter.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_unannotated_tool_defaults_to_destructive` | `test_unannotated_tool_defaults_to_destructive() -> None` | L23 | 0 |
| `test_annotation_present_but_destructive_hint_missing_defaults_to_destructive` | `test_annotation_present_but_destructive_hint_missing_defaults_to_destructive() -> None` | L31 | 0 |
| `test_explicit_destructive_hint_false_is_trusted` | `test_explicit_destructive_hint_false_is_trusted() -> None` | L46 | 0 |
| `test_explicit_destructive_hint_true_is_trusted` | `test_explicit_destructive_hint_true_is_trusted() -> None` | L60 | 0 |
| `test_is_transport_failure_unwraps_exception_group` | `test_is_transport_failure_unwraps_exception_group() -> None` | L73 | 0 |
| `test_is_transport_failure_rejects_group_with_an_unexpected_leaf` | `test_is_transport_failure_rejects_group_with_an_unexpected_leaf() -> None` | L82 | 0 |
| `test_list_tools_against_an_unreachable_server_raises_transport_error` | `test_list_tools_against_an_unreachable_server_raises_transport_error() -> None` | L90 | 0 |
| `test_result_text_joins_only_text_blocks` | `test_result_text_joins_only_text_blocks() -> None` | L100 | 0 |

## [`tests/test_mcp_server.py`](../tests/test_mcp_server.py)

### Classes
- **`class _FakeResult`** (L228)
- **`class FakeAggregateSession`** (L241)
  *Stub `Session`: `execute()` pops queued results in call order, mirroring*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunk` | `_chunk(chunk_id: str, source_type: str, content: str, score: float) -> RetrievedChunk` | L29 | 50 |
| `_patch_retriever` | `_patch_retriever(monkeypatch: pytest.MonkeyPatch, fake: FakeRetriever) -> None` | L42 | 5 |
| `_patch_report_repository` | `_patch_report_repository(monkeypatch: pytest.MonkeyPatch, fake: ReportRepository) -> None` | L50 | 2 |
| `_create_report` | `_create_report() -> BugReportCreate` | L60 | 2 |
| `test_list_tools_includes_both_read_only_tools` | `test_list_tools_includes_both_read_only_tools() -> None` | L70 | 0 |
| `test_search_incidents_passes_limit_through_as_top_k` | `test_search_incidents_passes_limit_through_as_top_k(monkeypatch: pytest.MonkeyPatch) -> None` | L83 | 0 |
| `test_get_runbook_steps_filters_to_runbooks` | `test_get_runbook_steps_filters_to_runbooks(monkeypatch: pytest.MonkeyPatch) -> None` | L96 | 0 |
| `test_long_snippet_is_truncated_with_marker` | `test_long_snippet_is_truncated_with_marker(monkeypatch: pytest.MonkeyPatch) -> None` | L106 | 0 |
| `test_repeated_read_only_calls_never_mutate` | `test_repeated_read_only_calls_never_mutate(monkeypatch: pytest.MonkeyPatch) -> None` | L118 | 0 |
| `test_out_of_range_limit_rejected_without_calling_retriever` | `test_out_of_range_limit_rejected_without_calling_retriever(monkeypatch: pytest.MonkeyPatch, limit: int) -> None` | L132 | 0 |
| `test_list_tools_includes_the_destructive_tool` | `test_list_tools_includes_the_destructive_tool() -> None` | L150 | 0 |
| `test_propose_ticket_update_changes_only_the_named_report` | `test_propose_ticket_update_changes_only_the_named_report(monkeypatch: pytest.MonkeyPatch) -> None` | L160 | 0 |
| `test_propose_ticket_update_unknown_id_rejected` | `test_propose_ticket_update_unknown_id_rejected(monkeypatch: pytest.MonkeyPatch) -> None` | L176 | 0 |
| `test_propose_ticket_update_malformed_id_rejected` | `test_propose_ticket_update_malformed_id_rejected(monkeypatch: pytest.MonkeyPatch) -> None` | L189 | 0 |
| `test_propose_ticket_update_invalid_status_rejected` | `test_propose_ticket_update_invalid_status_rejected(monkeypatch: pytest.MonkeyPatch) -> None` | L207 | 0 |
| `_patch_aggregate_session` | `_patch_aggregate_session(monkeypatch: pytest.MonkeyPatch, fake: FakeAggregateSession) -> None` | L256 | 2 |
| `test_list_resources_includes_health_summary` | `test_list_resources_includes_health_summary() -> None` | L266 | 0 |
| `test_health_summary_returns_aggregate_counts_only` | `test_health_summary_returns_aggregate_counts_only(monkeypatch: pytest.MonkeyPatch) -> None` | L272 | 0 |
| `test_tools_list_schema_names_each_tools_parameters` | `test_tools_list_schema_names_each_tools_parameters() -> None` | L299 | 0 |
| `test_underlying_storage_failure_never_leaks_into_the_tool_error` | `test_underlying_storage_failure_never_leaks_into_the_tool_error(monkeypatch: pytest.MonkeyPatch) -> None` | L323 | 0 |
| `test_search_logs_diagnostics_without_leaking_into_the_response` | `test_search_logs_diagnostics_without_leaking_into_the_response(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None` | L368 | 0 |
| `test_health_summary_zero_fills_every_known_status` | `test_health_summary_zero_fills_every_known_status(monkeypatch: pytest.MonkeyPatch) -> None` | L393 | 0 |
| `_FakeResult.__init__` | `__init__(self, rows: Sequence[Any], scalar: int \| None) -> None` | L229 | 2 |
| `_FakeResult.all` | `all(self) -> list[Any]` | L233 | 20 |
| `_FakeResult.scalar_one` | `scalar_one(self) -> int` | L236 | 4 |
| `FakeAggregateSession.__init__` | `__init__(self, results: Sequence[_FakeResult]) -> None` | L246 | 2 |
| `FakeAggregateSession.execute` | `execute(self, stmt: Any) -> _FakeResult` | L249 | 19 |
| `FakeAggregateSession.close` | `close(self) -> None` | L252 | 9 |

## [`tests/test_nul_regression.py`](../tests/test_nul_regression.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `repo` | `repo() -> Iterator[InMemoryReportRepository]` | L25 | 0 |
| `_body` | `_body() -> dict[str, Any]` | L32 | 27 |
| `test_api_rejects_nul_with_422_and_stores_nothing` | `test_api_rejects_nul_with_422_and_stores_nothing(field: str, value: str, repo: InMemoryReportRepository) -> None` | L46 | 0 |
| `test_shrunk_case_description_nul_only` | `test_shrunk_case_description_nul_only(repo: InMemoryReportRepository) -> None` | L61 | 0 |
| `test_model_rejects_nul` | `test_model_rejects_nul(field: str, value: str) -> None` | L69 | 0 |
| `test_model_accepts_escaped_nul_lookalike` | `test_model_accepts_escaped_nul_lookalike(field: str) -> None` | L75 | 0 |

### Types & Interfaces
- `type_alias TEXT_FIELDS` (L19)
- `type_alias NUL_VALUES` (L21)

## [`tests/test_ollama_agent.py`](../tests/test_ollama_agent.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_request` | `_request() -> httpx2.Request` | L16 | 34 |
| `_usage` | `_usage(prompt_tokens: int, completion_tokens: int) -> MagicMock` | L20 | 8 |
| `_tool_call` | `_tool_call(name: str, arguments: dict[str, Any], call_id: str) -> MagicMock` | L27 | 4 |
| `_response` | `_response() -> MagicMock` | L37 | 33 |
| `_make_llm` | `_make_llm() -> OllamaAgentLLM` | L56 | 11 |
| `_patch_client` | `_patch_client(llm: OllamaAgentLLM, create_side_effect: Any) -> MagicMock` | L65 | 103 |
| `_tools` | `_tools() -> list[ToolSpec]` | L72 | 7 |
| `test_step_returns_tool_calls_on_tool_calls_finish` | `test_step_returns_tool_calls_on_tool_calls_finish() -> None` | L83 | 0 |
| `test_step_returns_final_answer_on_stop_finish` | `test_step_returns_final_answer_on_stop_finish() -> None` | L105 | 0 |
| `test_step_omits_tools_kwarg_when_no_tools_given` | `test_step_omits_tools_kwarg_when_no_tools_given() -> None` | L115 | 0 |
| `test_step_converts_tool_result_message_to_native_shape` | `test_step_converts_tool_result_message_to_native_shape() -> None` | L124 | 0 |
| `test_missing_usage_raises_transport_error` | `test_missing_usage_raises_transport_error() -> None` | L148 | 0 |
| `test_non_retryable_transport_error_raises` | `test_non_retryable_transport_error_raises() -> None` | L158 | 0 |

### Types & Interfaces
- `type_alias FAKE_BASE_URL` (L13)

## [`tests/test_ollama_classifier.py`](../tests/test_ollama_classifier.py)

### Classes
- **`class _StubRecentReports`** (L92)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_metadata` | `_metadata() -> TicketMetadata` | L22 | 73 |
| `_valid_result_payload` | `_valid_result_payload() -> dict[str, Any]` | L30 | 23 |
| `_request` | `_request() -> httpx2.Request` | L41 | 34 |
| `_usage` | `_usage(prompt_tokens: int, completion_tokens: int) -> MagicMock` | L45 | 8 |
| `_tool_call` | `_tool_call(name: str, arguments: dict[str, Any], call_id: str) -> MagicMock` | L52 | 4 |
| `_message` | `_message(content: str \| None, tool_calls: list[Any] \| None) -> MagicMock` | L62 | 12 |
| `_response` | `_response() -> MagicMock` | L71 | 33 |
| `_final_response` | `_final_response(payload: dict[str, Any] \| str) -> MagicMock` | L87 | 65 |
| `_make_classifier` | `_make_classifier(recent_reports: _StubRecentReports \| None) -> OllamaTriageClassifier` | L112 | 31 |
| `_patch_client` | `_patch_client(classifier: OllamaTriageClassifier, create_side_effect: Any) -> MagicMock` | L125 | 103 |
| `test_classify_succeeds_with_no_tool_calls` | `test_classify_succeeds_with_no_tool_calls() -> None` | L139 | 0 |
| `test_classify_stream_makes_tool_calls_before_final_answer` | `test_classify_stream_makes_tool_calls_before_final_answer() -> None` | L155 | 0 |
| `test_classify_stream_handles_two_tool_call_rounds` | `test_classify_stream_handles_two_tool_call_rounds() -> None` | L180 | 0 |
| `test_tool_round_limit_stops_after_four_rounds` | `test_tool_round_limit_stops_after_four_rounds() -> None` | L218 | 0 |
| `test_transport_retry_succeeds_after_two_rate_limit_errors` | `test_transport_retry_succeeds_after_two_rate_limit_errors(monkeypatch: pytest.MonkeyPatch) -> None` | L250 | 0 |
| `test_transport_error_401_fails_immediately_no_retry` | `test_transport_error_401_fails_immediately_no_retry() -> None` | L269 | 0 |
| `test_transport_retries_exhausted_raises_llm_transport_error` | `test_transport_retries_exhausted_raises_llm_transport_error(monkeypatch: pytest.MonkeyPatch) -> None` | L282 | 0 |
| `test_transport_retry_succeeds_after_connection_error` | `test_transport_retry_succeeds_after_connection_error(monkeypatch: pytest.MonkeyPatch) -> None` | L298 | 0 |
| `test_transport_error_404_fails_immediately_no_retry` | `test_transport_error_404_fails_immediately_no_retry() -> None` | L315 | 0 |
| `test_validation_retry_recovers_from_truncated_response` | `test_validation_retry_recovers_from_truncated_response() -> None` | L333 | 0 |
| `test_validation_retry_recovers_from_refused_response` | `test_validation_retry_recovers_from_refused_response() -> None` | L347 | 0 |
| `test_validation_retry_recovers_from_invalid_json` | `test_validation_retry_recovers_from_invalid_json() -> None` | L359 | 0 |
| `test_validation_retry_recovers_from_business_invariant_violation` | `test_validation_retry_recovers_from_business_invariant_violation() -> None` | L371 | 0 |
| `test_validation_retry_exhausted_raises_llm_contract_error` | `test_validation_retry_exhausted_raises_llm_contract_error() -> None` | L386 | 0 |
| `test_logging_includes_fields_and_excludes_secrets` | `test_logging_includes_fields_and_excludes_secrets(caplog: pytest.LogCaptureFixture) -> None` | L402 | 0 |
| `_StubRecentReports.__init__` | `__init__(self) -> None` | L93 | 2 |
| `_StubRecentReports.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L96 | 8 |

### Types & Interfaces
- `type_alias FAKE_TICKET_TEXT` (L18)
- `type_alias FAKE_BASE_URL` (L19)

## [`tests/test_ollama_grounded_answerer.py`](../tests/test_ollama_grounded_answerer.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_chunks` | `_chunks() -> list[RetrievedChunk]` | L19 | 19 |
| `_valid_payload` | `_valid_payload(chunk_id: str) -> dict[str, Any]` | L40 | 19 |
| `_request` | `_request() -> httpx2.Request` | L48 | 34 |
| `_usage` | `_usage(prompt_tokens: int, completion_tokens: int) -> MagicMock` | L52 | 8 |
| `_message` | `_message(content: str \| None) -> MagicMock` | L59 | 12 |
| `_response` | `_response() -> MagicMock` | L65 | 33 |
| `_final_response` | `_final_response(payload: dict[str, Any] \| str) -> MagicMock` | L78 | 65 |
| `_make_answerer` | `_make_answerer() -> OllamaGroundedAnswerer` | L83 | 21 |
| `_patch_client` | `_patch_client(answerer: OllamaGroundedAnswerer, create_side_effect: Any) -> MagicMock` | L92 | 103 |
| `test_answer_succeeds_with_valid_citation` | `test_answer_succeeds_with_valid_citation() -> None` | L106 | 0 |
| `test_answer_never_sends_tools` | `test_answer_never_sends_tools() -> None` | L117 | 0 |
| `test_answer_with_no_chunks_returns_insufficient_evidence_without_calling_client` | `test_answer_with_no_chunks_returns_insufficient_evidence_without_calling_client() -> None` | L131 | 0 |
| `test_hallucinated_citation_is_retried_and_then_succeeds` | `test_hallucinated_citation_is_retried_and_then_succeeds() -> None` | L149 | 0 |
| `test_hallucinated_citation_exhausts_into_contract_error` | `test_hallucinated_citation_exhausts_into_contract_error() -> None` | L163 | 0 |
| `test_validation_retry_recovers_from_truncated_response` | `test_validation_retry_recovers_from_truncated_response() -> None` | L179 | 0 |
| `test_validation_retry_recovers_from_refused_response` | `test_validation_retry_recovers_from_refused_response() -> None` | L193 | 0 |
| `test_transport_retry_succeeds_after_rate_limit_error` | `test_transport_retry_succeeds_after_rate_limit_error(monkeypatch: pytest.MonkeyPatch) -> None` | L210 | 0 |
| `test_transport_error_401_fails_immediately_no_retry` | `test_transport_error_401_fails_immediately_no_retry() -> None` | L228 | 0 |
| `test_logging_includes_fields_and_excludes_secrets` | `test_logging_includes_fields_and_excludes_secrets(caplog: pytest.LogCaptureFixture) -> None` | L246 | 0 |

### Types & Interfaces
- `type_alias FAKE_QUESTION` (L14)
- `type_alias FAKE_BASE_URL` (L15)
- `type_alias FAKE_CHUNK_CONTENT` (L16)

## [`tests/test_ollama_judge.py`](../tests/test_ollama_judge.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_valid_verdict_payload` | `_valid_verdict_payload() -> dict[str, Any]` | L20 | 19 |
| `_request` | `_request() -> httpx2.Request` | L27 | 34 |
| `_usage` | `_usage(prompt_tokens: int, completion_tokens: int) -> MagicMock` | L31 | 8 |
| `_message` | `_message(content: str \| None) -> MagicMock` | L38 | 12 |
| `_response` | `_response() -> MagicMock` | L44 | 33 |
| `_final_response` | `_final_response(payload: dict[str, Any] \| str) -> MagicMock` | L60 | 65 |
| `_make_judge` | `_make_judge() -> OllamaJudgeLLM` | L65 | 29 |
| `_patch_client` | `_patch_client(judge: OllamaJudgeLLM, create_side_effect: Any) -> MagicMock` | L74 | 103 |
| `test_judge_succeeds_with_valid_verdict` | `test_judge_succeeds_with_valid_verdict() -> None` | L86 | 0 |
| `test_judge_succeeds_with_fail_verdict` | `test_judge_succeeds_with_fail_verdict() -> None` | L99 | 0 |
| `test_transport_retry_succeeds_after_two_rate_limit_errors` | `test_transport_retry_succeeds_after_two_rate_limit_errors(monkeypatch: pytest.MonkeyPatch) -> None` | L117 | 0 |
| `test_transport_error_401_fails_immediately_no_retry` | `test_transport_error_401_fails_immediately_no_retry() -> None` | L138 | 0 |
| `test_transport_retries_exhausted_raises_llm_transport_error` | `test_transport_retries_exhausted_raises_llm_transport_error(monkeypatch: pytest.MonkeyPatch) -> None` | L153 | 0 |
| `test_transport_retry_succeeds_after_connection_error` | `test_transport_retry_succeeds_after_connection_error(monkeypatch: pytest.MonkeyPatch) -> None` | L171 | 0 |
| `test_transport_error_404_fails_immediately_no_retry` | `test_transport_error_404_fails_immediately_no_retry() -> None` | L190 | 0 |
| `test_validation_retry_recovers_from_truncated_response` | `test_validation_retry_recovers_from_truncated_response() -> None` | L210 | 0 |
| `test_validation_retry_recovers_from_refused_response` | `test_validation_retry_recovers_from_refused_response() -> None` | L226 | 0 |
| `test_validation_retry_recovers_from_invalid_json` | `test_validation_retry_recovers_from_invalid_json() -> None` | L240 | 0 |
| `test_validation_retry_recovers_from_invalid_verdict_literal` | `test_validation_retry_recovers_from_invalid_verdict_literal() -> None` | L254 | 0 |
| `test_validation_retry_exhausted_raises_llm_contract_error` | `test_validation_retry_exhausted_raises_llm_contract_error() -> None` | L271 | 0 |
| `test_prompt_wraps_input_output_and_facts_as_untrusted` | `test_prompt_wraps_input_output_and_facts_as_untrusted() -> None` | L289 | 0 |
| `test_logging_includes_fields_and_excludes_secrets` | `test_logging_includes_fields_and_excludes_secrets(caplog: pytest.LogCaptureFixture) -> None` | L309 | 0 |

### Types & Interfaces
- `type_alias FAKE_RUBRIC` (L13)
- `type_alias FAKE_INPUT_TEXT` (L14)
- `type_alias FAKE_OUTPUT_TEXT` (L15)
- `type_alias FAKE_REFERENCE_FACTS` (L16)
- `type_alias FAKE_BASE_URL` (L17)

## [`tests/test_output_guard.py`](../tests/test_output_guard.py)

### Classes
- **`class _LeakyTriageClassifier`** (L177)
- **`class _RecordingGroundedAnswerer`** (L245)
- **`class _RecordingAgentLLM`** (L271)
- **`class _RecordingJudge`** (L322)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_settings` | `_settings() -> Settings` | L72 | 46 |
| `_metadata` | `_metadata() -> TicketMetadata` | L83 | 73 |
| `_triage_result` | `_triage_result(summary: str, reasoning: str) -> TriageResult` | L91 | 27 |
| `test_guard_output_redacts_secret_when_no_system_prompt_given` | `test_guard_output_redacts_secret_when_no_system_prompt_given() -> None` | L107 | 0 |
| `test_guard_output_returns_placeholder_on_system_prompt_leak` | `test_guard_output_returns_placeholder_on_system_prompt_leak() -> None` | L117 | 0 |
| `test_guard_output_passes_through_ordinary_unrelated_text` | `test_guard_output_passes_through_ordinary_unrelated_text() -> None` | L127 | 0 |
| `test_guard_output_leak_check_wins_over_secret_redaction` | `test_guard_output_leak_check_wins_over_secret_redaction() -> None` | L135 | 0 |
| `test_contains_system_prompt_leak_false_when_no_system_prompt` | `test_contains_system_prompt_leak_false_when_no_system_prompt() -> None` | L151 | 0 |
| `test_contains_system_prompt_leak_false_when_prompt_shorter_than_window` | `test_contains_system_prompt_leak_false_when_prompt_shorter_than_window() -> None` | L160 | 0 |
| `test_classify_redacts_leaked_system_prompt_excerpt_in_summary` | `test_classify_redacts_leaked_system_prompt_excerpt_in_summary() -> None` | L194 | 0 |
| `test_classify_stream_guards_only_terminal_done_event` | `test_classify_stream_guards_only_terminal_done_event() -> None` | L210 | 0 |
| `test_classify_secret_redaction_still_works_with_no_system_prompt` | `test_classify_secret_redaction_still_works_with_no_system_prompt() -> None` | L233 | 0 |
| `test_answer_redacts_leaked_system_prompt_excerpt` | `test_answer_redacts_leaked_system_prompt_excerpt() -> None` | L253 | 0 |
| `test_step_redacts_leaked_system_prompt_excerpt_in_final_answer` | `test_step_redacts_leaked_system_prompt_excerpt_in_final_answer() -> None` | L282 | 0 |
| `test_step_with_tool_calls_only_passes_through_unchanged` | `test_step_with_tool_calls_only_passes_through_unchanged() -> None` | L301 | 0 |
| `test_judge_redacts_leaked_system_prompt_excerpt_in_reasoning` | `test_judge_redacts_leaked_system_prompt_excerpt_in_reasoning() -> None` | L332 | 0 |
| `_LeakyTriageClassifier.__init__` | `__init__(self, result: TriageResult) -> None` | L178 | 2 |
| `_LeakyTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L181 | 65 |
| `_LeakyTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L184 | 26 |
| `_RecordingGroundedAnswerer.__init__` | `__init__(self, result: GroundedAnswer) -> None` | L246 | 2 |
| `_RecordingGroundedAnswerer.answer` | `answer(self, question: str, chunks: list) -> GroundedAnswer` | L249 | 50 |
| `_RecordingAgentLLM.__init__` | `__init__(self, results: list[AgentStep]) -> None` | L272 | 2 |
| `_RecordingAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L276 | 29 |
| `_RecordingJudge.__init__` | `__init__(self, result: JudgeVerdict) -> None` | L323 | 2 |
| `_RecordingJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L326 | 47 |

### Types & Interfaces
- `type_alias FAKE_API_KEY` (L62)
- `type_alias FAKE_EMAIL` (L63)
- `type_alias SYSTEM_PROMPT` (L67)

## [`tests/test_pg_hybrid_retriever.py`](../tests/test_pg_hybrid_retriever.py)

### Classes
- **`class _FakeChunkRow`** (L14)
  *Stands in for `KnowledgeChunkRow`: only the attributes `_fetch_chunks` reads.*
- **`class _ScalarsResult`** (L23)
- **`class _ExecuteResult`** (L31)
- **`class FakeSession`** (L39)
  *Stub Session: `scalars()` pops the next queued candidate-id list (lexical, then*
- **`class FakeEmbedder`** (L64)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_retriever` | `_retriever(session: FakeSession, embedder: EmbeddingPort) -> PgHybridRetriever` | L77 | 6 |
| `test_retrieve_embeds_query_text_before_running_the_vector_channel` | `test_retrieve_embeds_query_text_before_running_the_vector_channel() -> None` | L82 | 0 |
| `test_retrieve_returns_empty_without_fetching_when_both_channels_are_empty` | `test_retrieve_returns_empty_without_fetching_when_both_channels_are_empty() -> None` | L91 | 0 |
| `test_retrieve_fuses_both_channels_and_reorders_fetched_rows_to_match` | `test_retrieve_fuses_both_channels_and_reorders_fetched_rows_to_match() -> None` | L101 | 0 |
| `test_retrieve_truncates_fused_order_to_top_k` | `test_retrieve_truncates_fused_order_to_top_k() -> None` | L127 | 0 |
| `test_retrieve_with_source_type_filter_does_not_change_channel_call_count` | `test_retrieve_with_source_type_filter_does_not_change_channel_call_count() -> None` | L143 | 0 |
| `test_driver_error_becomes_storage_unavailable_without_leaking_params` | `test_driver_error_becomes_storage_unavailable_without_leaking_params() -> None` | L157 | 0 |
| `_ScalarsResult.__init__` | `__init__(self, rows: list[Any]) -> None` | L24 | 2 |
| `_ScalarsResult.all` | `all(self) -> list[Any]` | L27 | 20 |
| `_ExecuteResult.__init__` | `__init__(self, rows: list[tuple[Any, Any]]) -> None` | L32 | 2 |
| `_ExecuteResult.all` | `all(self) -> list[tuple[Any, Any]]` | L35 | 20 |
| `FakeSession.__init__` | `__init__(self, scalars_results: list[list[Any]] \| None, execute_rows: list[tuple[Any, Any]] \| None) -> None` | L44 | 2 |
| `FakeSession.scalars` | `scalars(self, stmt: Any) -> _ScalarsResult` | L54 | 10 |
| `FakeSession.execute` | `execute(self, stmt: Any) -> _ExecuteResult` | L59 | 19 |
| `FakeEmbedder.__init__` | `__init__(self, vector: list[float]) -> None` | L65 | 2 |
| `FakeEmbedder.embed_query` | `embed_query(self, text: str) -> list[float]` | L69 | 13 |
| `FakeEmbedder.embed_documents` | `embed_documents(self, texts: list[str]) -> list[list[float]]` | L73 | 4 |

## [`tests/test_pg_knowledge_index.py`](../tests/test_pg_knowledge_index.py)

### Classes
- **`class _ScalarsResult`** (L12)
- **`class FakeSession`** (L20)
  *Stub Session: records every statement passed to `execute()`, returns a queued*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_repo` | `_repo(session: FakeSession) -> PgKnowledgeIndexRepository` | L36 | 21 |
| `_chunk` | `_chunk(index: int) -> ChunkRecord` | L41 | 50 |
| `test_get_document_hash_returns_the_stored_hash` | `test_get_document_hash_returns_the_stored_hash() -> None` | L47 | 0 |
| `test_get_document_hash_returns_none_when_missing` | `test_get_document_hash_returns_none_when_missing() -> None` | L52 | 0 |
| `test_replace_document_chunks_deletes_upserts_and_inserts_in_order` | `test_replace_document_chunks_deletes_upserts_and_inserts_in_order() -> None` | L57 | 0 |
| `test_replace_document_chunks_with_no_chunks_still_deletes_and_upserts` | `test_replace_document_chunks_with_no_chunks_still_deletes_and_upserts() -> None` | L69 | 0 |
| `test_delete_documents_not_in_issues_chunk_delete_before_document_delete` | `test_delete_documents_not_in_issues_chunk_delete_before_document_delete() -> None` | L79 | 0 |
| `test_delete_documents_not_in_accepts_an_empty_document_id_set` | `test_delete_documents_not_in_accepts_an_empty_document_id_set() -> None` | L87 | 0 |
| `test_driver_error_on_get_becomes_storage_unavailable_without_leaking_params` | `test_driver_error_on_get_becomes_storage_unavailable_without_leaking_params() -> None` | L95 | 0 |
| `test_driver_error_on_replace_becomes_storage_unavailable_without_leaking_params` | `test_driver_error_on_replace_becomes_storage_unavailable_without_leaking_params() -> None` | L109 | 0 |
| `_ScalarsResult.__init__` | `__init__(self, value: Any) -> None` | L13 | 2 |
| `_ScalarsResult.one_or_none` | `one_or_none(self) -> Any` | L16 | 3 |
| `FakeSession.__init__` | `__init__(self, scalar_value: str \| None) -> None` | L25 | 2 |
| `FakeSession.scalars` | `scalars(self, stmt: Any) -> _ScalarsResult` | L29 | 10 |
| `FakeSession.execute` | `execute(self, stmt: Any) -> None` | L32 | 19 |

## [`tests/test_pg_recent_reports.py`](../tests/test_pg_recent_reports.py)

### Classes
- **`class _Result`** (L16)
- **`class FakeSession`** (L24)
  *Stub Session: records the statement passed to scalars() and returns queued rows.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_repo` | `_repo(session: FakeSession) -> PgRecentReportsRepository` | L36 | 21 |
| `_row` | `_row(source: str) -> BugReportRow` | L41 | 9 |
| `test_list_recent_builds_filtered_limited_query` | `test_list_recent_builds_filtered_limited_query() -> None` | L57 | 0 |
| `test_list_recent_returns_bug_report_reads_for_each_row` | `test_list_recent_returns_bug_report_reads_for_each_row() -> None` | L67 | 0 |
| `test_driver_error_becomes_storage_unavailable_without_leaking_params` | `test_driver_error_becomes_storage_unavailable_without_leaking_params() -> None` | L78 | 0 |
| `_Result.__init__` | `__init__(self, rows: list[BugReportRow]) -> None` | L17 | 2 |
| `_Result.all` | `all(self) -> list[BugReportRow]` | L20 | 20 |
| `FakeSession.__init__` | `__init__(self, rows: list[BugReportRow]) -> None` | L27 | 2 |
| `FakeSession.scalars` | `scalars(self, stmt: Select[Any]) -> _Result` | L31 | 10 |

## [`tests/test_pg_repository.py`](../tests/test_pg_repository.py)

### Classes
- **`class _Result`** (L14)
- **`class FakeSession`** (L27)
  *Stub Session: scalars() pops queued results.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_repo` | `_repo(session: FakeSession) -> PgReportRepository` | L43 | 21 |
| `_create` | `_create(external_id: str \| None) -> BugReportCreate` | L48 | 14 |
| `_row` | `_row(external_id: str \| None) -> BugReportRow` | L59 | 9 |
| `test_add_new_row` | `test_add_new_row() -> None` | L75 | 0 |
| `test_add_duplicate_returns_existing` | `test_add_duplicate_returns_existing() -> None` | L92 | 0 |
| `test_add_without_external_id_inserts` | `test_add_without_external_id_inserts() -> None` | L103 | 0 |
| `test_get_found` | `test_get_found() -> None` | L113 | 0 |
| `test_get_not_found` | `test_get_not_found() -> None` | L127 | 0 |
| `test_update_status_found` | `test_update_status_found() -> None` | L131 | 0 |
| `test_update_status_not_found` | `test_update_status_not_found() -> None` | L141 | 0 |
| `test_same_external_id_different_source_is_a_new_report` | `test_same_external_id_different_source_is_a_new_report() -> None` | L146 | 0 |
| `test_add_without_external_id_twice_inserts_twice` | `test_add_without_external_id_twice_inserts_twice() -> None` | L158 | 0 |
| `test_conflict_but_existing_row_missing_fails_loudly` | `test_conflict_but_existing_row_missing_fails_loudly() -> None` | L168 | 0 |
| `_Result.__init__` | `__init__(self, row: BugReportRow \| None) -> None` | L15 | 2 |
| `_Result.one_or_none` | `one_or_none(self) -> BugReportRow \| None` | L18 | 3 |
| `_Result.one` | `one(self) -> BugReportRow` | L21 | 1 |
| `FakeSession.__init__` | `__init__(self, results: list[BugReportRow \| None], get_row: BugReportRow \| None)` | L30 | 2 |
| `FakeSession.scalars` | `scalars(self, stmt: Any) -> _Result` | L36 | 10 |
| `FakeSession.get` | `get(self, entity: type[BugReportRow], key: Any) -> BugReportRow \| None` | L39 | 80 |

## [`tests/test_pg_storage_errors.py`](../tests/test_pg_storage_errors.py)

### Classes
- **`class BrokenSession`** (L14)
  *Stub Session whose every call fails like an unreachable database.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_repo` | `_repo() -> PgReportRepository` | L25 | 21 |
| `_create` | `_create() -> BugReportCreate` | L30 | 14 |
| `test_add_translates_driver_error` | `test_add_translates_driver_error() -> None` | L40 | 0 |
| `test_get_translates_driver_error` | `test_get_translates_driver_error() -> None` | L47 | 0 |
| `test_commit_translates_driver_error` | `test_commit_translates_driver_error() -> None` | L52 | 0 |
| `test_commit_delegates_to_session` | `test_commit_delegates_to_session() -> None` | L57 | 0 |
| `test_non_connectivity_errors_propagate` | `test_non_connectivity_errors_propagate(error_type: type[Exception]) -> None` | L71 | 0 |
| `test_interface_error_translated` | `test_interface_error_translated() -> None` | L82 | 0 |
| `BrokenSession._boom` | `_boom(self) -> Any` | L17 | 0 |

## [`tests/test_ports.py`](../tests/test_ports.py)

### Classes
- **`class _StubRecentReports`** (L38)
- **`class _StubClassifier`** (L52)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_report` | `_report(source: Source) -> BugReportRead` | L25 | 11 |
| `test_recent_reports_port_is_structurally_satisfied` | `test_recent_reports_port_is_structurally_satisfied() -> None` | L43 | 0 |
| `test_triage_classifier_port_is_structurally_satisfied` | `test_triage_classifier_port_is_structurally_satisfied() -> None` | L71 | 0 |
| `test_llm_contract_error_and_transport_error_are_exceptions` | `test_llm_contract_error_and_transport_error_are_exceptions() -> None` | L85 | 0 |
| `test_storage_unavailable_still_importable` | `test_storage_unavailable_still_importable() -> None` | L92 | 0 |
| `_StubRecentReports.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L39 | 8 |
| `_StubClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L53 | 65 |
| `_StubClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L63 | 26 |

## [`tests/test_prompt_caching_order.py`](../tests/test_prompt_caching_order.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_anthropic_classifier_static_prefix_is_byte_identical_across_calls` | `test_anthropic_classifier_static_prefix_is_byte_identical_across_calls() -> None` | L27 | 0 |
| `test_ollama_classifier_static_prefix_is_byte_identical_across_calls` | `test_ollama_classifier_static_prefix_is_byte_identical_across_calls() -> None` | L62 | 0 |
| `test_grounded_answerer_static_prefix_is_byte_identical_across_calls` | `test_grounded_answerer_static_prefix_is_byte_identical_across_calls() -> None` | L95 | 0 |

## [`tests/test_properties.py`](../tests/test_properties.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `fake_api` | `fake_api() -> Iterator[InMemoryReportRepository]` | L38 | 3 |
| `_base` | `_base() -> dict[str, Any]` | L48 | 2 |
| `test_strategy_output_is_valid` | `test_strategy_output_is_valid(report: BugReportCreate) -> None` | L62 | 0 |
| `test_json_roundtrip` | `test_json_roundtrip(report: BugReportCreate) -> None` | L72 | 0 |
| `test_ingest_then_get_returns_input_fields` | `test_ingest_then_get_returns_input_fields(report: BugReportCreate) -> None` | L77 | 0 |
| `test_repeated_ingest_with_external_id_is_idempotent` | `test_repeated_ingest_with_external_id_is_idempotent(report: BugReportCreate, n: int) -> None` | L92 | 0 |
| `test_repeated_ingest_without_external_id_makes_distinct_reports` | `test_repeated_ingest_without_external_id_makes_distinct_reports(report: BugReportCreate, n: int) -> None` | L103 | 0 |
| `_f` | `_f(report: BugReportCreate) -> BugReportCreate` | L113 | 2 |
| `test_post_get_is_idempotent_f_of_f_equals_f` | `test_post_get_is_idempotent_f_of_f_equals_f(report: BugReportCreate) -> None` | L130 | 0 |
| `_length_case` | `_length_case(draw: st.DrawFn, max_length: int) -> tuple[str, int, str]` | L142 | 2 |
| `test_model_accepts_unchanged_or_rejects` | `test_model_accepts_unchanged_or_rejects(case: tuple[str, int, str]) -> None` | L164 | 0 |
| `test_api_never_5xx_and_never_echoes_input` | `test_api_never_5xx_and_never_echoes_input(case: tuple[str, int, str]) -> None` | L186 | 0 |
| `test_nul_anywhere_is_422_otherwise_accepted_unchanged` | `test_nul_anywhere_is_422_otherwise_accepted_unchanged(payload: dict[str, Any]) -> None` | L219 | 0 |

### Types & Interfaces
- `type_alias CHARS` (L34)

## [`tests/test_redaction.py`](../tests/test_redaction.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_openai_style_api_key_is_redacted` | `test_openai_style_api_key_is_redacted() -> None` | L10 | 0 |
| `test_github_style_token_is_redacted` | `test_github_style_token_is_redacted() -> None` | L19 | 0 |
| `test_bearer_auth_header_is_redacted` | `test_bearer_auth_header_is_redacted() -> None` | L29 | 0 |
| `test_pem_private_key_block_is_redacted` | `test_pem_private_key_block_is_redacted() -> None` | L39 | 0 |
| `test_email_address_is_redacted` | `test_email_address_is_redacted() -> None` | L63 | 0 |
| `test_phone_number_is_redacted` | `test_phone_number_is_redacted() -> None` | L72 | 0 |
| `test_card_number_is_redacted` | `test_card_number_is_redacted() -> None` | L81 | 0 |
| `test_non_luhn_valid_long_digit_run_is_not_redacted_as_a_card` | `test_non_luhn_valid_long_digit_run_is_not_redacted_as_a_card() -> None` | L91 | 0 |
| `test_ordinary_text_with_no_matches_is_returned_unchanged` | `test_ordinary_text_with_no_matches_is_returned_unchanged() -> None` | L102 | 0 |
| `test_multiple_different_matches_are_each_redacted_independently` | `test_multiple_different_matches_are_each_redacted_independently() -> None` | L110 | 0 |

### Types & Interfaces
- `type_alias FAKE_API_KEY` (L7)

## [`tests/test_redis_cache.py`](../tests/test_redis_cache.py)

### Classes
- **`class _FakeRedisClient`** (L20)
  *In-memory stand-in for `redis.Redis`: a plain dict, plus a switch to make both*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_set_then_get_returns_the_stored_value` | `test_set_then_get_returns_the_stored_value() -> None` | L43 | 0 |
| `test_get_for_a_key_never_set_returns_none` | `test_get_for_a_key_never_set_returns_none() -> None` | L52 | 0 |
| `test_key_is_stored_under_the_namespaced_prefix` | `test_key_is_stored_under_the_namespaced_prefix() -> None` | L59 | 0 |
| `test_get_against_an_unreachable_client_degrades_to_none` | `test_get_against_an_unreachable_client_degrades_to_none() -> None` | L68 | 0 |
| `test_set_against_an_unreachable_client_degrades_to_a_no_op` | `test_set_against_an_unreachable_client_degrades_to_a_no_op() -> None` | L75 | 0 |
| `_FakeRedisClient.__init__` | `__init__(self) -> None` | L26 | 2 |
| `_FakeRedisClient.get` | `get(self, name: str) -> bytes \| None` | L30 | 79 |
| `_FakeRedisClient.set` | `set(self, name: str, value: str) -> object` | L36 | 25 |

### Types & Interfaces
- `type_alias _EXPECTED_KEY_PREFIX` (L17)

## [`tests/test_resilient.py`](../tests/test_resilient.py)

### Classes
- **`class _AlwaysSucceedsTriageClassifier`** (L122)
- **`class _AlwaysRaisesTriageClassifier`** (L138)
- **`class _PartialThenRaisingTriageClassifier`** (L155)
  *`classify_stream` yields `events` first, then raises `exc` -- used to prove*
- **`class _StreamTriageClassifier`** (L177)
  *`classify_stream` double that always yields a fixed sequence of events.*
- **`class _AlwaysSucceedsGroundedAnswerer`** (L194)
- **`class _AlwaysRaisesGroundedAnswerer`** (L204)
- **`class _AlwaysSucceedsAgentLLM`** (L221)
- **`class _AlwaysRaisesAgentLLM`** (L231)
- **`class _AlwaysSucceedsJudge`** (L245)
- **`class _AlwaysRaisesJudge`** (L257)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_settings` | `_settings() -> Settings` | L54 | 46 |
| `_bundle` | `_bundle() -> TracerProviderBundle` | L64 | 27 |
| `_finished_spans` | `_finished_spans(bundle: TracerProviderBundle) -> tuple[ReadableSpan, ...]` | L68 | 27 |
| `_metadata` | `_metadata() -> TicketMetadata` | L74 | 73 |
| `_triage_result` | `_triage_result(summary: str) -> TriageResult` | L82 | 27 |
| `_chunk` | `_chunk() -> RetrievedChunk` | L93 | 50 |
| `_breaker` | `_breaker(failure_threshold: int, cooldown_seconds: float) -> CircuitBreaker` | L104 | 16 |
| `_agent_step` | `_agent_step(final_answer: str) -> AgentStep` | L214 | 5 |
| `_judge_verdict` | `_judge_verdict(verdict: Literal['PASS', 'FAIL']) -> JudgeVerdict` | L241 | 5 |
| `test_successful_primary_call_never_touches_fallback` | `test_successful_primary_call_never_touches_fallback() -> None` | L274 | 0 |
| `test_breaker_opens_after_threshold_then_skips_primary_entirely` | `test_breaker_opens_after_threshold_then_skips_primary_entirely() -> None` | L294 | 0 |
| `test_single_primary_failure_falls_back_and_marks_span` | `test_single_primary_failure_falls_back_and_marks_span() -> None` | L320 | 0 |
| `test_total_failure_reraises_fallback_exception` | `test_total_failure_reraises_fallback_exception() -> None` | L349 | 0 |
| `test_total_failure_returns_degraded_answer_for_grounded_answerer` | `test_total_failure_returns_degraded_answer_for_grounded_answerer() -> None` | L362 | 0 |
| `test_total_failure_trace_status_distinguishes_degraded_from_no_evidence` | `test_total_failure_trace_status_distinguishes_degraded_from_no_evidence() -> None` | L384 | 0 |
| `test_classify_stream_restarts_against_fallback_on_partial_failure` | `test_classify_stream_restarts_against_fallback_on_partial_failure() -> None` | L426 | 0 |
| `test_classify_stream_breaker_denied_skips_primary_entirely` | `test_classify_stream_breaker_denied_skips_primary_entirely() -> None` | L458 | 0 |
| `test_successful_grounded_answer_never_touches_fallback` | `test_successful_grounded_answer_never_touches_fallback() -> None` | L488 | 0 |
| `test_grounded_answer_breaker_denied_skips_primary_entirely` | `test_grounded_answer_breaker_denied_skips_primary_entirely() -> None` | L507 | 0 |
| `test_successful_agent_step_never_touches_fallback` | `test_successful_agent_step_never_touches_fallback() -> None` | L536 | 0 |
| `test_agent_step_breaker_denied_skips_primary_entirely` | `test_agent_step_breaker_denied_skips_primary_entirely() -> None` | L550 | 0 |
| `test_single_agent_step_failure_falls_back_and_marks_span` | `test_single_agent_step_failure_falls_back_and_marks_span() -> None` | L569 | 0 |
| `test_successful_judge_never_touches_fallback` | `test_successful_judge_never_touches_fallback() -> None` | L599 | 0 |
| `test_judge_breaker_denied_skips_primary_entirely` | `test_judge_breaker_denied_skips_primary_entirely() -> None` | L613 | 0 |
| `test_single_judge_failure_falls_back_and_marks_span` | `test_single_judge_failure_falls_back_and_marks_span() -> None` | L632 | 0 |
| `_AlwaysSucceedsTriageClassifier.__init__` | `__init__(self, result: TriageResult) -> None` | L123 | 2 |
| `_AlwaysSucceedsTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L127 | 65 |
| `_AlwaysSucceedsTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L131 | 26 |
| `_AlwaysRaisesTriageClassifier.__init__` | `__init__(self, exc: Exception) -> None` | L139 | 2 |
| `_AlwaysRaisesTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L143 | 65 |
| `_AlwaysRaisesTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L147 | 26 |
| `_PartialThenRaisingTriageClassifier.__init__` | `__init__(self, events: list[TriageEvent], exc: Exception) -> None` | L161 | 2 |
| `_PartialThenRaisingTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L166 | 65 |
| `_PartialThenRaisingTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L169 | 26 |
| `_StreamTriageClassifier.__init__` | `__init__(self, events: list[TriageEvent]) -> None` | L180 | 2 |
| `_StreamTriageClassifier.classify` | `classify(self, ticket_text: str, metadata: TicketMetadata) -> TriageResult` | L184 | 65 |
| `_StreamTriageClassifier.classify_stream` | `classify_stream(self, ticket_text: str, metadata: TicketMetadata) -> Iterator[TriageEvent]` | L187 | 26 |
| `_AlwaysSucceedsGroundedAnswerer.__init__` | `__init__(self, result: GroundedAnswer) -> None` | L195 | 2 |
| `_AlwaysSucceedsGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L199 | 50 |
| `_AlwaysRaisesGroundedAnswerer.__init__` | `__init__(self, exc: Exception) -> None` | L205 | 2 |
| `_AlwaysRaisesGroundedAnswerer.answer` | `answer(self, question: str, chunks: list[RetrievedChunk]) -> GroundedAnswer` | L209 | 50 |
| `_AlwaysSucceedsAgentLLM.__init__` | `__init__(self, result: AgentStep) -> None` | L222 | 2 |
| `_AlwaysSucceedsAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L226 | 29 |
| `_AlwaysRaisesAgentLLM.__init__` | `__init__(self, exc: Exception) -> None` | L232 | 2 |
| `_AlwaysRaisesAgentLLM.step` | `step(self, messages: list[AgentMessage], tools: list[ToolSpec]) -> AgentStep` | L236 | 29 |
| `_AlwaysSucceedsJudge.__init__` | `__init__(self, result: JudgeVerdict) -> None` | L246 | 2 |
| `_AlwaysSucceedsJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L250 | 47 |
| `_AlwaysRaisesJudge.__init__` | `__init__(self, exc: Exception) -> None` | L258 | 2 |
| `_AlwaysRaisesJudge.judge` | `judge(self, rubric: str, input_text: str, output_text: str, reference_facts: list[str]) -> JudgeVerdict` | L262 | 47 |

## [`tests/test_retry.py`](../tests/test_retry.py)

### Classes
- **`class _RetryableError`** (L21)
  *Smallest fake retryable exception, standing in for a real transient failure.*
- **`class _NeverRaisedStatusError`** (L25)
  *Placeholder `status_error_type`; this scenario never raises it.*

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_always_fails` | `_always_fails() -> None` | L29 | 0 |
| `_run_until_exhausted` | `_run_until_exhausted(monkeypatch: pytest.MonkeyPatch) -> list[float]` | L33 | 2 |
| `test_backoff_delays_fall_within_full_jitter_bounds` | `test_backoff_delays_fall_within_full_jitter_bounds(monkeypatch: pytest.MonkeyPatch) -> None` | L54 | 0 |
| `test_backoff_delay_varies_across_runs_for_the_same_attempt` | `test_backoff_delay_varies_across_runs_for_the_same_attempt(monkeypatch: pytest.MonkeyPatch) -> None` | L68 | 0 |

## [`tests/test_rrf.py`](../tests/test_rrf.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_chunk_in_both_lists_outranks_chunk_in_only_one_list` | `test_chunk_in_both_lists_outranks_chunk_in_only_one_list() -> None` | L4 | 0 |
| `test_chunk_in_both_lists_outranks_chunk_in_only_one_even_when_individually_lower_ranked` | `test_chunk_in_both_lists_outranks_chunk_in_only_one_even_when_individually_lower_ranked() -> None` | L15 | 0 |
| `test_chunk_absent_from_both_lists_never_appears_in_output` | `test_chunk_absent_from_both_lists_never_appears_in_output() -> None` | L28 | 0 |
| `test_ordering_is_stable_and_deterministic_across_repeated_calls` | `test_ordering_is_stable_and_deterministic_across_repeated_calls() -> None` | L35 | 0 |
| `test_fuse_with_default_k_matches_explicit_k_60` | `test_fuse_with_default_k_matches_explicit_k_60() -> None` | L47 | 0 |

## [`tests/test_services.py`](../tests/test_services.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_create` | `_create(external_id: str \| None, source: Source) -> BugReportCreate` | L13 | 14 |
| `test_ingest_returns_report_and_created_flag` | `test_ingest_returns_report_and_created_flag() -> None` | L26 | 0 |
| `test_ingest_new_commits_after_add` | `test_ingest_new_commits_after_add() -> None` | L44 | 0 |
| `test_ingest_duplicate_returns_existing_without_commit` | `test_ingest_duplicate_returns_existing_without_commit() -> None` | L52 | 0 |
| `test_ingest_same_external_id_other_source_is_new` | `test_ingest_same_external_id_other_source_is_new() -> None` | L61 | 0 |
| `test_ingest_without_external_id_twice_creates_two` | `test_ingest_without_external_id_twice_creates_two() -> None` | L69 | 0 |
| `test_get_report_found_and_missing` | `test_get_report_found_and_missing() -> None` | L77 | 0 |
| `test_commit_failure_propagates_from_ingest` | `test_commit_failure_propagates_from_ingest() -> None` | L84 | 0 |

## [`tests/test_settings_production.py`](../tests/test_settings_production.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_production_guardrail_settings_default_safely` | `test_production_guardrail_settings_default_safely() -> None` | L4 | 0 |

## [`tests/test_settings_secrets.py`](../tests/test_settings_secrets.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_secret_not_in_repr_str_or_logs` | `test_secret_not_in_repr_str_or_logs(caplog: pytest.LogCaptureFixture) -> None` | L13 | 0 |
| `test_invalid_database_url_does_not_leak_into_error` | `test_invalid_database_url_does_not_leak_into_error() -> None` | L33 | 0 |

### Types & Interfaces
- `type_alias SECRET` (L10)

## [`tests/test_source_owners.py`](../tests/test_source_owners.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `test_every_source_has_an_owner` | `test_every_source_has_an_owner(source: Source) -> None` | L8 | 0 |

## [`tests/test_tool_dispatcher.py`](../tests/test_tool_dispatcher.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_metadata` | `_metadata() -> TicketMetadata` | L27 | 73 |
| `_valid_result` | `_valid_result() -> TriageResult` | L35 | 15 |
| `test_valid_tool_call_produces_events_and_reaches_terminal_done` | `test_valid_tool_call_produces_events_and_reaches_terminal_done() -> None` | L46 | 0 |
| `test_unknown_tool_name_yields_structured_error_without_crashing` | `test_unknown_tool_name_yields_structured_error_without_crashing() -> None` | L78 | 0 |
| `test_tool_turns_beyond_max_tool_rounds_stop_dispatching_further_rounds` | `test_tool_turns_beyond_max_tool_rounds_stop_dispatching_further_rounds() -> None` | L98 | 0 |

## [`tests/test_tools.py`](../tests/test_tools.py)

### Classes
- **`class _StubRecentReports`** (L25)
- **`class _FailingRecentReports`** (L35)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_report` | `_report(source: Source, title: str) -> BugReportRead` | L12 | 11 |
| `test_get_source_owner_valid_call_returns_owner` | `test_get_source_owner_valid_call_returns_owner() -> None` | L40 | 0 |
| `test_lookup_recent_reports_valid_call_returns_formatted_reports` | `test_lookup_recent_reports_valid_call_returns_formatted_reports() -> None` | L48 | 0 |
| `test_lookup_recent_reports_uses_default_limit_of_five` | `test_lookup_recent_reports_uses_default_limit_of_five() -> None` | L58 | 0 |
| `test_unknown_tool_name_returns_structured_error_without_raising` | `test_unknown_tool_name_returns_structured_error_without_raising() -> None` | L67 | 0 |
| `test_invalid_source_value_returns_structured_error_without_raising` | `test_invalid_source_value_returns_structured_error_without_raising() -> None` | L75 | 0 |
| `test_invalid_limit_value_returns_structured_error_without_raising` | `test_invalid_limit_value_returns_structured_error_without_raising() -> None` | L83 | 0 |
| `test_lookup_recent_reports_result_is_truncated_to_max_length` | `test_lookup_recent_reports_result_is_truncated_to_max_length() -> None` | L91 | 0 |
| `test_storage_unavailable_propagates_unchanged` | `test_storage_unavailable_propagates_unchanged() -> None` | L103 | 0 |
| `_StubRecentReports.__init__` | `__init__(self, reports: list[BugReportRead] \| None) -> None` | L26 | 2 |
| `_StubRecentReports.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L30 | 8 |
| `_FailingRecentReports.list_recent` | `list_recent(self, source: Source, limit: int) -> list[BugReportRead]` | L36 | 8 |

## [`tests/test_tracing.py`](../tests/test_tracing.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_settings` | `_settings() -> Settings` | L9 | 46 |
| `test_default_settings_select_in_memory_exporter_and_span_is_retrievable` | `test_default_settings_select_in_memory_exporter_and_span_is_retrievable() -> None` | L20 | 0 |
| `test_configured_endpoint_selects_otlp_exporter_over_batch_processor` | `test_configured_endpoint_selects_otlp_exporter_over_batch_processor() -> None` | L45 | 0 |

## [`tests/test_tracing_middleware.py`](../tests/test_tracing_middleware.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `repo` | `repo() -> Iterator[InMemoryReportRepository]` | L32 | 0 |
| `_clear_overrides` | `_clear_overrides() -> Iterator[None]` | L40 | 0 |
| `_stored_report` | `_stored_report(repo: InMemoryReportRepository) -> BugReportRead` | L45 | 12 |
| `_valid_result` | `_valid_result() -> TriageResult` | L58 | 15 |
| `test_health_response_carries_a_valid_x_trace_id_header` | `test_health_response_carries_a_valid_x_trace_id_header() -> None` | L69 | 0 |
| `test_triage_response_carries_a_valid_x_trace_id_header` | `test_triage_response_carries_a_valid_x_trace_id_header(repo: InMemoryReportRepository) -> None` | L78 | 0 |
| `test_two_endpoints_get_different_trace_ids` | `test_two_endpoints_get_different_trace_ids() -> None` | L94 | 0 |

### Types & Interfaces
- `type_alias _TRACE_ID_RE` (L28)

## [`tests/test_triage_api.py`](../tests/test_triage_api.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_valid_result` | `_valid_result() -> TriageResult` | L34 | 15 |
| `repo` | `repo() -> Iterator[InMemoryReportRepository]` | L46 | 0 |
| `_override_classifier` | `_override_classifier(classifier: FakeTriageClassifier) -> None` | L53 | 11 |
| `_clear_overrides` | `_clear_overrides() -> Iterator[None]` | L58 | 0 |
| `_stored_report` | `_stored_report(repo: InMemoryReportRepository, title: str, description: str, stack_trace: str \| None) -> BugReportRead` | L63 | 12 |
| `_sse_frames` | `_sse_frames(text: str) -> list[tuple[str, str]]` | L82 | 4 |
| `test_triage_existing_report_returns_200_with_all_six_fields` | `test_triage_existing_report_returns_200_with_all_six_fields(repo: InMemoryReportRepository) -> None` | L99 | 0 |
| `test_triage_missing_report_returns_404` | `test_triage_missing_report_returns_404(repo: InMemoryReportRepository) -> None` | L120 | 0 |
| `test_triage_exhausted_attempts_returns_502_and_stores_nothing_new` | `test_triage_exhausted_attempts_returns_502_and_stores_nothing_new(repo: InMemoryReportRepository) -> None` | L128 | 0 |
| `test_stream_with_no_tool_calls_ends_with_one_result_event` | `test_stream_with_no_tool_calls_ends_with_one_result_event(repo: InMemoryReportRepository) -> None` | L143 | 0 |
| `test_stream_with_a_tool_call_has_tool_start_then_tool_result_before_done` | `test_stream_with_a_tool_call_has_tool_start_then_tool_result_before_done(repo: InMemoryReportRepository) -> None` | L159 | 0 |
| `test_stream_that_cannot_complete_ends_with_error_event_not_done` | `test_stream_that_cannot_complete_ends_with_error_event_not_done(repo: InMemoryReportRepository) -> None` | L184 | 0 |
| `test_stream_missing_report_returns_404_before_any_body` | `test_stream_missing_report_returns_404_before_any_body(repo: InMemoryReportRepository) -> None` | L201 | 0 |
| `test_unregistered_tool_call_still_completes` | `test_unregistered_tool_call_still_completes(repo: InMemoryReportRepository) -> None` | L211 | 0 |
| `test_invalid_tool_arguments_still_completes` | `test_invalid_tool_arguments_still_completes(repo: InMemoryReportRepository) -> None` | L225 | 0 |
| `test_round_limit_exceeded_still_produces_terminal_event` | `test_round_limit_exceeded_still_produces_terminal_event(repo: InMemoryReportRepository) -> None` | L241 | 0 |
| `test_triage_logs_no_report_text_or_credential` | `test_triage_logs_no_report_text_or_credential(repo: InMemoryReportRepository, caplog: pytest.LogCaptureFixture) -> None` | L262 | 0 |

### Types & Interfaces
- `type_alias SECRET_TITLE` (L28)
- `type_alias SECRET_DESC` (L29)
- `type_alias SECRET_STACK` (L30)
- `type_alias SECRET_KEY` (L31)

## [`tests/test_triage_model.py`](../tests/test_triage_model.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_valid` | `_valid() -> dict[str, object]` | L13 | 6 |
| `test_valid_triage_result_constructs` | `test_valid_triage_result_constructs() -> None` | L26 | 0 |
| `test_extra_field_is_rejected` | `test_extra_field_is_rejected() -> None` | L34 | 0 |
| `test_field_limit_violation_is_rejected` | `test_field_limit_violation_is_rejected(overrides: dict[str, object]) -> None` | L53 | 0 |
| `test_critical_with_low_confidence_is_rejected_with_named_invariant` | `test_critical_with_low_confidence_is_rejected_with_named_invariant() -> None` | L58 | 0 |
| `test_critical_with_sufficient_confidence_is_accepted` | `test_critical_with_sufficient_confidence_is_accepted() -> None` | L65 | 0 |
| `test_triage_event_done_carries_result` | `test_triage_event_done_carries_result() -> None` | L71 | 0 |
| `test_triage_event_kind_has_error_kind` | `test_triage_event_kind_has_error_kind() -> None` | L79 | 0 |

## [`tests/test_triage_service.py`](../tests/test_triage_service.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_stored_report` | `_stored_report(repo: InMemoryReportRepository) -> BugReportRead` | L25 | 12 |
| `test_run_triage_found_returns_classifier_result` | `test_run_triage_found_returns_classifier_result() -> None` | L37 | 0 |
| `test_run_triage_missing_returns_none` | `test_run_triage_missing_returns_none() -> None` | L47 | 0 |
| `test_run_triage_stream_found_ends_with_done_event` | `test_run_triage_stream_found_ends_with_done_event() -> None` | L56 | 0 |
| `test_run_triage_stream_missing_returns_none` | `test_run_triage_stream_missing_returns_none() -> None` | L69 | 0 |

### Types & Interfaces
- `type_alias _RESULT` (L15)

## [`tests/test_triage_structured_output.py`](../tests/test_triage_structured_output.py)

### Functions & Methods
| Symbol | Signature | Line | Callers |
| :--- | :--- | :--- | :--- |
| `_metadata` | `_metadata() -> TicketMetadata` | L16 | 73 |
| `_valid_result` | `_valid_result() -> TriageResult` | L24 | 15 |
| `test_successful_classification_with_one_scripted_outcome` | `test_successful_classification_with_one_scripted_outcome() -> None` | L35 | 0 |
| `test_invalid_then_valid_outcome_retries_and_returns_the_valid_result` | `test_invalid_then_valid_outcome_retries_and_returns_the_valid_result() -> None` | L45 | 0 |
| `test_exhausting_invalid_outcomes_raises_llm_contract_error` | `test_exhausting_invalid_outcomes_raises_llm_contract_error() -> None` | L55 | 0 |
