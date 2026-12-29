from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.adapters.observability.tracing import build_tracer_provider
from app.core.config import Settings


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "database_url": "postgresql://user:pass@host/db",  # pragma: allowlist secret
        "llm_api_key": "sk-ant-test-key",  # pragma: allowlist secret
        "llm_model": "claude-haiku-4-5",
        "llm_timeout_seconds": 30,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


def test_default_settings_select_in_memory_exporter_and_span_is_retrievable() -> None:
    """No `otel_exporter_endpoint` (the default) wires `SimpleSpanProcessor` over
    `InMemorySpanExporter`; a span emitted through the provider is retrievable from that
    exporter afterwards, proving the mechanism works end to end rather than just "no exception".
    """
    settings = _settings()
    assert settings.otel_exporter_endpoint == ""

    bundle = build_tracer_provider(settings)

    assert isinstance(bundle.span_processor, SimpleSpanProcessor)
    assert isinstance(bundle.in_memory_exporter, InMemorySpanExporter)

    tracer = bundle.provider.get_tracer("test-tracer")
    with tracer.start_as_current_span("triage.classify") as span:
        span.set_attribute("tenant_id", "tenant-42")

    finished_spans = bundle.in_memory_exporter.get_finished_spans()

    assert len(finished_spans) == 1
    assert finished_spans[0].name == "triage.classify"
    assert finished_spans[0].attributes is not None
    assert finished_spans[0].attributes["tenant_id"] == "tenant-42"


def test_configured_endpoint_selects_otlp_exporter_over_batch_processor() -> None:
    """A non-empty `otel_exporter_endpoint` wires a real `OTLPSpanExporter` behind an
    asynchronous `BatchSpanProcessor` (design.md Decision 3) -- checked purely on the configured
    object graph, with no live collector and no network call attempted.
    """
    settings = _settings(
        otel_exporter_endpoint="http://collector.invalid:4318/v1/traces"
    )

    bundle = build_tracer_provider(settings)

    try:
        assert bundle.in_memory_exporter is None
        assert isinstance(bundle.span_processor, BatchSpanProcessor)
        assert isinstance(bundle.span_processor.span_exporter, OTLPSpanExporter)
    finally:
        bundle.span_processor.shutdown()  # type: ignore[no-untyped-call]
