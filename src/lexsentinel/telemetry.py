"""gen_ai spans. Prompt text stays in-process unless CAPTURE_PROMPTS=1."""

from __future__ import annotations

import os

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

def install(exporter: object) -> None:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)


def record_ask(*, model: str, input_tokens: int, latency_ms: float, prompt: str) -> None:
    span = trace.get_tracer("lexsentinel").start_span("gen_ai.ask")
    try:
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.request.model", model)
        span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
        span.set_attribute("gen_ai.usage.output_tokens", 0)
        span.set_attribute("lexsentinel.latency_ms", latency_ms)
        if os.environ.get("CAPTURE_PROMPTS") == "1":
            span.set_attribute("gen_ai.prompt", prompt)
    finally:
        span.end()
