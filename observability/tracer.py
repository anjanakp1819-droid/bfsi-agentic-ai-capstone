"""OpenTelemetry tracer initialisation and span helpers."""
from __future__ import annotations

import logging
import os
from contextlib import contextmanager
from typing import Any, Generator

logger = logging.getLogger(__name__)

_tracer = None


def init_tracer(service_name: str | None = None) -> None:
    """Configure OTLP trace exporter.  Call once at application startup."""
    global _tracer

    service = service_name or os.getenv("OTEL_SERVICE_NAME", "bfsi-loan-assistant")
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "")

    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

        resource = Resource(attributes={SERVICE_NAME: service})
        provider = TracerProvider(resource=resource)

        if endpoint:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
            )
            logger.info("OTel: exporting traces to %s", endpoint)
        else:
            provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
            logger.info("OTel: no OTLP endpoint — traces to console")

        trace.set_tracer_provider(provider)
        _tracer = trace.get_tracer(service)
        logger.info("OTel: tracer initialised for service '%s'", service)

    except ImportError:
        logger.warning("OTel SDK not installed — using no-op tracer")
        _tracer = _NoOpTracer()


def get_tracer():
    global _tracer
    if _tracer is None:
        init_tracer()
    return _tracer


@contextmanager
def span(name: str, attributes: dict[str, Any] | None = None) -> Generator:
    """Context manager that wraps a block in an OTel span."""
    tracer = get_tracer()
    try:
        from opentelemetry import trace as otel_trace
        with tracer.start_as_current_span(name) as s:
            if attributes:
                for k, v in attributes.items():
                    s.set_attribute(k, str(v) if not isinstance(v, (bool, int, float, str)) else v)
            yield s
    except (ImportError, AttributeError):
        # No-op fallback
        yield _NoOpSpan()


# ── No-op stubs (used when OTel SDK not installed) ────────────────────

class _NoOpSpan:
    def set_attribute(self, *_): pass
    def set_status(self, *_): pass
    def record_exception(self, *_): pass
    def __enter__(self): return self
    def __exit__(self, *_): pass


class _NoOpTracer:
    def start_as_current_span(self, name: str, **_):
        return _NoOpSpan()

    def start_span(self, name: str, **_):
        return _NoOpSpan()
