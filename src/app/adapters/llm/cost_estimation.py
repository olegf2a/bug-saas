"""Shared token/cost estimation for any LLM-shaped Port call -- extracted from
`adapters/observability/instrumented.py` (task 2.2) so its $/1K-token rate table has a
single source of truth instead of drifting across two files. `instrumented.py` uses this
module for its trace attributes (`total_cost_usd`, estimated `prompt_tokens`/
`completion_tokens` for the three ports with no real usage data); `adapters/llm/
budgeted_cached.py` (task 4.1) uses the exact same functions for its pre-call budget gate,
so the same input text produces the same token/cost estimate the trace later reports for
that call.

This is an approximation for observability/budget purposes, not exact billing data or a
real tokenizer count -- mirrors how `evals/runner.py`'s `estimate_live_case_cost` already
treats cost as an estimate elsewhere in this codebase.
"""

from __future__ import annotations

# ~4 chars per token is a common rough rule of thumb for English-ish text; not a real
# tokenizer count.
CHARS_PER_TOKEN = 4

# $/1K-token (input_rate, output_rate) placeholders for cost *estimation* only -- NOT real
# billing data. Deliberately small, conservative figures; extend this table rather than
# invent a precise pricing model for this task.
MODEL_RATES_USD_PER_1K_TOKENS: dict[str, tuple[float, float]] = {
    "claude-haiku-4-5": (0.001, 0.005),
    "claude-sonnet-4-5": (0.003, 0.015),
    "claude-opus-4-5": (0.015, 0.075),
}
# Safe default for a cloud-looking model name not in the table above.
DEFAULT_CLOUD_RATE_USD_PER_1K_TOKENS = (0.002, 0.010)
# Ollama-style local models cost nothing to call.
LOCAL_RATE_USD_PER_1K_TOKENS = (0.0, 0.0)


def estimate_tokens(text: str) -> int:
    """Estimate a token count from `text`'s length using the ~4-chars-per-token rule of
    thumb (never zero, so an empty string still counts as at least one token) -- an
    approximation, not an exact tokenizer count. Used both for ports whose return type
    carries no real usage data (observability) and for the pre-call budget gate's input-
    token check (which applies even to `AgentLLMPort`, whose return type DOES carry real
    usage -- the budget gate checks input tokens before any call is made, so it always
    estimates regardless of what the port returns).
    """
    return max(1, len(text) // CHARS_PER_TOKEN)


def is_local_model(model: str) -> bool:
    """True for a model name that looks Ollama-style/locally-hosted: either it uses
    Ollama's own `repo:tag` form (`qwen2.5:7b`, a colon is sufficient evidence on its own),
    or it simply isn't recognizable as a cloud-vendor name (`claude-*`/`gpt-*`/`o1-*`/
    `o3-*`/`gemini-*`) -- which also covers a bare local model name with no tag, e.g.
    `nomic-embed-text`.
    """
    if ":" in model:
        return True
    return not model.startswith(("claude-", "gpt-", "o1-", "o3-", "gemini-"))


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate a call's cost in USD from `prompt_tokens`/`completion_tokens` and `model`'s
    $/1K-token rate: a known model uses `MODEL_RATES_USD_PER_1K_TOKENS`'s entry, an
    unrecognized local-looking model (`is_local_model`) costs `$0.0`, and an unrecognized
    cloud-looking model falls back to `DEFAULT_CLOUD_RATE_USD_PER_1K_TOKENS`.

    This is an approximation for observability/budget purposes, not exact billing data --
    mirrors how `evals/runner.py`'s `estimate_live_case_cost` already treats cost as an
    estimate elsewhere in this codebase.
    """
    if model in MODEL_RATES_USD_PER_1K_TOKENS:
        input_rate, output_rate = MODEL_RATES_USD_PER_1K_TOKENS[model]
    elif is_local_model(model):
        input_rate, output_rate = LOCAL_RATE_USD_PER_1K_TOKENS
    else:
        input_rate, output_rate = DEFAULT_CLOUD_RATE_USD_PER_1K_TOKENS
    return (prompt_tokens / 1000) * input_rate + (
        completion_tokens / 1000
    ) * output_rate
