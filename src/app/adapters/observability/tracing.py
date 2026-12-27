"""OpenTelemetry `TracerProvider` setup: wire it to an in-memory exporter or a real OTLP
exporter depending on configuration, matching `adapters/retrieval/rrf.py`'s shape -- see
`openspec/changes/production-guardrails/design.md`, Decision 3. A later task (2.2,
`InstrumentedLLMAdapter`) calls `build_tracer_provider` once per `Depends(...)` factory, takes
a `Tracer` from the returned provider, and opens spans on it; this module owns only the
provider/exporter wiring, never span creation itself.

`Settings.otel_exporter_endpoint == ""` (the default, including `make check`/CI/tests) selects
`InMemorySpanExporter` behind a synchronous `SimpleSpanProcessor`, so a test can call
`get_finished_spans()` immediately after the code under test runs with zero network I/O ever
attempted. A non-empty endpoint instead selects the real `OTLPSpanExporter` behind an
asynchronous `BatchSpanProcessor` (its default background-thread, fire-and-forget export mode) --
this is what later makes export non-blocking per the `llm-observability` spec's "Telemetry export
never fails or delays the response" requirement; the fail-safe try/except wrapping around
span-closing/export calls itself is task 2.4, not built here.
"""

from __future__ import annotations

from dataclasses import dataclass

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.core.config import Settings


@dataclass(frozen=True)
class TracerProviderBundle:
    """A configured `TracerProvider` plus whatever a caller needs to inspect it without
    reaching into OpenTelemetry SDK internals.

    `span_processor` is the single processor wired onto `provider` (a `SimpleSpanProcessor` or
    a `BatchSpanProcessor`, depending on which path `build_tracer_provider` took).
    `in_memory_exporter` is the `InMemorySpanExporter` instance when the in-memory path was
    selected, `None` when the OTLP path was selected -- so a test calls
    `in_memory_exporter.get_finished_spans()` directly instead of walking `provider`'s private
    processor list.
    """

    provider: TracerProvider
    span_processor: SpanProcessor
    in_memory_exporter: InMemorySpanExporter | None


def build_tracer_provider(settings: Settings) -> TracerProviderBundle:
    """Build a `TracerProvider` wired per `settings.otel_exporter_endpoint` (design.md
    Decision 3): empty (the default) selects an `InMemorySpanExporter` behind a synchronous
    `SimpleSpanProcessor`; a non-empty endpoint selects a real `OTLPSpanExporter` behind an
    asynchronous `BatchSpanProcessor`. Either way, the returned provider has exactly one span
    processor attached.
    """
    span_processor: SpanProcessor
    in_memory_exporter: InMemorySpanExporter | None

    if settings.otel_exporter_endpoint:
        otlp_exporter = OTLPSpanExporter(endpoint=settings.otel_exporter_endpoint)
        span_processor = BatchSpanProcessor(otlp_exporter)
        in_memory_exporter = None
    else:
        in_memory_exporter = InMemorySpanExporter()
        span_processor = SimpleSpanProcessor(in_memory_exporter)

    provider = TracerProvider()
    provider.add_span_processor(span_processor)

    return TracerProviderBundle(
        provider=provider,
        span_processor=span_processor,
        in_memory_exporter=in_memory_exporter,
    )
