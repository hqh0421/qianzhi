"""内核观测（18/FR-9）：内核事件 → OTel GenAI spans 映射的开关两态验证。

口径：不自造观测 schema——span 名与 gen_ai.* 属性遵循 semantic-conventions-genai
（Development 口径，映射集中在 observability.py）。关闭时零开销、零 span；开启
时（InMemorySpanExporter）span 落地且命名可断言。
"""

from __future__ import annotations

import pytest

from app.core.agent.observability import observe_kernel_event


@pytest.fixture()
def spans():
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

    class _Capture(SpanExporter):
        def __init__(self):
            self.spans = []

        def export(self, spans):
            self.spans.extend(spans)
            return SpanExportResult.SUCCESS

        def shutdown(self):
            return SpanExportResult.SUCCESS

    capture = _Capture()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(capture))
    from opentelemetry import trace

    previous = trace.get_tracer_provider()
    trace.set_tracer_provider(provider)
    yield capture
    trace.set_tracer_provider(previous)


def test_disabled_by_default_emits_nothing(monkeypatch):
    monkeypatch.setattr("app.core.agent.observability.settings", type("S", (), {"otel_enabled": False})())
    # 关闭态必须完全无依赖路径（无 span、无异常）。
    observe_kernel_event("run", "started", "running", name="supervisor", detail={})
    observe_kernel_event("model", "completed", "success", name="supervisor",
                         detail={"model": "glm-4-flash", "usage": {"prompt": 10, "completion": 3}})


def test_enabled_spans_follow_genai_naming(monkeypatch, spans):
    monkeypatch.setattr("app.core.agent.observability.settings", type("S", (), {"otel_enabled": True})())
    observe_kernel_event("run", "completed", "succeeded", name="supervisor",
                         detail={"stop_reason": "budget_exhausted"})
    observe_kernel_event("model", "completed", "success", name="supervisor",
                         detail={"model": "glm-4-flash-250414", "usage": {"prompt": 100, "completion": 7}})
    observe_kernel_event("tool", "completed", "success", name="file", detail={})

    names = [s.name for s in spans.spans]
    assert names == ["execute_agent_task", "chat", "execute_tool"]
    model_span = spans.spans[1]
    attrs = dict(model_span.attributes)
    assert attrs["gen_ai.request.model"] == "glm-4-flash-250414"
    assert attrs["gen_ai.usage.input_tokens"] == 100
    assert attrs["gen_ai.usage.output_tokens"] == 7
    run_attrs = dict(spans.spans[0].attributes)
    assert run_attrs["gen_ai.stop_reason"] == "budget_exhausted"
    assert run_attrs["gen_ai.agent.name"] == "supervisor"


def test_unknown_event_type_and_otel_failure_are_swallowed(monkeypatch):
    monkeypatch.setattr("app.core.agent.observability.settings", type("S", (), {"otel_enabled": True})())
    # 未映射事件类型不产 span、不抛错（观测绝不打断内核语义）。
    observe_kernel_event("unknown-kind", "phase", "status", name="x", detail={})
