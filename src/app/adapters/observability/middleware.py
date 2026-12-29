"""`TracingMiddleware`: a pure-ASGI middleware opening one root span per HTTP request and
returning its trace id to the caller -- task 2.5, `llm-observability` spec's "The response
carries its own trace id" requirement.

Same pure-ASGI style as `api/body_limit.py`'s `BodySizeLimitMiddleware` (a plain class with
`__init__(self, app, ...)` and `async def __call__(self, scope, receive, send)`, not
Starlette's `BaseHTTPMiddleware`), registered once in `main.py` via
`app.add_middleware(TracingMiddleware)` -- not per-endpoint.

For every HTTP request it:

- opens one span (`"http.request"`, with the request path as an attribute) via
  `tracer.start_as_current_span(...)`, covering the whole `await self.app(scope, receive,
  send)` call, so any span opened by endpoint/adapter code during that call (today: none
  wired in yet; after tasks 6.1/6.4, the `Instrumented*` wrapper spans) nests under it via
  OpenTelemetry's normal context propagation -- exactly what `instrumented.py`'s own
  `_traced_call` already relies on;
- wraps `send` (the same `guarded_send`-style pattern as `BodySizeLimitMiddleware`) to
  intercept the `"http.response.start"` message and append an `X-Trace-Id` header carrying
  the span's trace id, formatted as the standard 32-hex-char lowercase OTel trace id, before
  forwarding that message to the real `send`. Every other message type passes through
  unchanged;
- closes the span when `self.app(...)` returns or raises -- on an exception it still closes
  the span, then re-raises the original exception unchanged; this middleware never swallows
  an application exception, that is not its job (contrast `instrumented.py`'s `_traced_call`,
  which closes a span around a *port call* and only ever sees the small, typed set of
  port-layer exceptions -- this middleware wraps the *entire* request, including routing,
  validation, and exception-handler middleware below it in the stack, so a broad
  `except BaseException: raise` is deliberate here instead of a narrow type list).

A non-HTTP scope (`scope["type"] != "http"`, e.g. `lifespan`) delegates straight through
unchanged, same as `BodySizeLimitMiddleware`.

Lazy, fail-safe tracer construction (the main risk this task calls out explicitly): this
middleware runs on *every* request in *every* existing test, including ones with nothing to
do with AI/tracing (`/health`, plain bug-report CRUD) -- and `Settings.database_url` has no
default, so `get_settings()` raises `pydantic.ValidationError` whenever `DATABASE_URL` is
unset, which is exactly the project's deliberate "unit tests need zero live config"
convention (`tests/test_health.py` et al. hit the real `app` via `TestClient` with no env
configured at all). Starlette only constructs each middleware instance once, lazily, on the
first request (`Starlette.build_middleware_stack()`, cached on `self.middleware_stack`) --
so building the tracer once in `__init__`, memoized on `self.tracer`, is already the lazy,
memoized construction the task asks for; no per-request rebuild or extra caching layer is
needed. Any exception from `get_settings()`/`build_tracer_provider(settings)` -- deliberately
caught broadly, not by type, matching task 2.4's "telemetry must never break the request
path" philosophy applied one level up to tracer *construction* itself -- falls back to a bare
`TracerProvider()` with no span processor attached at all. That still lets spans be
created/used/propagated-as-current correctly; they just have nowhere to export to (OpenTelemetry's
own safe no-op-ish behavior with no processor configured). The fallback is logged once, not
per request.

Global `TracerProvider` registration (task 6.1): the `TracerProvider` built here -- on either
the success path or the fallback path above -- is also registered as OpenTelemetry's GLOBAL
default via `opentelemetry.trace.set_tracer_provider(...)`. This exists to avoid a real
thread-leak bug: every `Instrumented*` LLM-port wrapper (`adapters/observability/
instrumented.py`) needs a `Tracer`, and those wrappers are constructed inside `Depends(...)`
factories (`api/triage.py`'s `get_classifier`, etc.) that FastAPI invokes FRESH on every single
request. If each factory called `build_tracer_provider(settings)` itself, it would construct a
brand-new `TracerProvider` -- and, worse, a brand-new background-thread `BatchSpanProcessor`
when a real OTLP endpoint is configured -- on every request, leaking one thread per request in
production. It would also mean the spans those wrappers open would export through a completely
different processor/exporter than this middleware's own root span, defeating the "retrieval/
generation spans nest under the request's own `X-Trace-Id` trace" requirement (task 6.4).

Because this middleware is constructed exactly once per process (see above) and runs before any
route/`Depends(...)` code, registering its `TracerProvider` as the global default here means
every downstream `opentelemetry.trace.get_tracer(__name__)` call -- the plain, idiomatic
OpenTelemetry way to obtain a `Tracer`, used by `api/triage.py`/`api/knowledge.py`/
`api/agents.py` instead of each calling `build_tracer_provider` themselves -- returns a `Tracer`
backed by this SAME provider, so its spans nest under and export through the same pipeline as
the request's root span. `opentelemetry.trace.set_tracer_provider` only succeeds on its first
call per process (a later call logs a warning and is a no-op); in an isolated unit test that
never sends a real request through the full `app`/`TracingMiddleware` stack,
`get_tracer(__name__)` simply falls back to OpenTelemetry's own default no-op-ish tracer, which
is safe and requires no test changes.
"""

from __future__ import annotations

import logging

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Tracer
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.adapters.observability.tracing import build_tracer_provider
from app.core.config import get_settings

logger = logging.getLogger(__name__)

_SPAN_NAME = "http.request"
_TRACE_ID_HEADER = b"x-trace-id"


def _build_fallback_safe_tracer() -> Tracer:
    """Build a real `Tracer` from `build_tracer_provider(get_settings())`, or -- on any
    exception from that attempt, e.g. `DATABASE_URL` unset, per module docstring -- a bare
    `TracerProvider()` with no span processor attached. Either way spans can still be
    created, used as the current span, and propagated to children; only export is affected.
    """
    try:
        settings = get_settings()
        bundle = build_tracer_provider(settings)
        trace.set_tracer_provider(bundle.provider)
        return bundle.provider.get_tracer(__name__)
    except Exception:
        logger.warning(
            "TracingMiddleware: falling back to an unconfigured TracerProvider "
            "(settings/tracer-provider construction failed)",
            exc_info=True,
        )
        fallback_provider = TracerProvider()
        trace.set_tracer_provider(fallback_provider)
        return fallback_provider.get_tracer(__name__)


class TracingMiddleware:
    """Pure ASGI middleware opening one root span per HTTP request and returning its trace
    id to the caller via the `X-Trace-Id` response header. See module docstring.
    """

    def __init__(self, app: ASGIApp, tracer: Tracer | None = None) -> None:
        self.app = app
        self.tracer = tracer if tracer is not None else _build_fallback_safe_tracer()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")

        with self.tracer.start_as_current_span(_SPAN_NAME) as span:
            span.set_attribute("http.path", path)
            trace_id_hex = format(span.get_span_context().trace_id, "032x")

            async def guarded_send(message: Message) -> None:
                if message["type"] == "http.response.start":
                    headers = list(message.get("headers", []))
                    headers.append((_TRACE_ID_HEADER, trace_id_hex.encode()))
                    message = {**message, "headers": headers}
                await send(message)

            await self.app(scope, receive, guarded_send)
