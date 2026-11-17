"""内核运行观测（18/FR-9）：内核事件 → OpenTelemetry GenAI 语义约定映射层。

口径（AGENT_KERNEL_STABILITY_ROADMAP FR-9）：**不自造观测 schema**——span/属性
命名遵循 OpenTelemetry GenAI semantic conventions（2026-06 起独立仓库
``open-telemetry/semantic-conventions-genai``，整体仍处 Development 状态，属性
可能随版本更名——映射层集中在本文件，破坏性变更只改这里）。SDK 整件引入
（Apache-2.0），``opentelemetry-semantic-conventions`` 提供属性名常量。

开关：``settings.otel_enabled``（默认关）。关闭时全路径零开销（tracer 为
no-op Provider）；开启时经 ``TracerProvider`` 落 span——生产灰度窗口接 OTLP
exporter（加 ``opentelemetry-exporter-otlp`` 依赖并配置 endpoint），本地与
测试用 InMemorySpanExporter 验证。

内核事件（HostInvocation.emit 的 type/phase/status）→ GenAI span 映射：
* ``run``      → ``execute_agent_task`` span（GenAI agent 约定），终态落属性；
* ``model``    → ``chat``（inference 约定），模型名与 token 用量落属性；
* ``tool``     → ``execute_tool`` span，工具名与结果状态落属性；
* ``approval`` → ``execute_agent_task`` 的子 span（人工闸门等待时长可见）。
"""

from __future__ import annotations

from typing import Any

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("agent.observability")

_TRACER = None
_WARNED = False


def _tracer():
    """惰性获取 tracer；未开启时返回 None（调用方零开销跳过）。"""
    global _TRACER, _WARNED
    if not getattr(settings, "otel_enabled", False):
        return None
    if _TRACER is None:
        try:
            from opentelemetry import trace

            _TRACER = trace.get_tracer("qianzhi.agent.kernel")
        except Exception:  # noqa: BLE001 —— 观测失败绝不影响内核语义
            global _WARNED
            if not _WARNED:
                logger.warning("OpenTelemetry tracer unavailable; agent spans disabled")
                _WARNED = True
            return None
    return _TRACER


# 内核事件 type → GenAI span 名（semantic-conventions-genai 的 agent/inference 约定）。
_SPAN_BY_EVENT = {
    "run": "execute_agent_task",
    "model": "chat",
    "tool": "execute_tool",
    "approval": "execute_tool.approval",
}


def observe_kernel_event(event_type: str, phase: str, status: str, name: str, detail: dict[str, Any] | None) -> None:
    """把一次内核事件映射为 OTel span（同步小开销，关闭时直接返回）。

    放在 ``HostInvocation.emit`` 的同步路径上：emit 失败不进这里（事件持久化
    优先），这里只做「可观测镜像」。
    """
    tracer = _tracer()
    if tracer is None:
        return
    span_name = _SPAN_BY_EVENT.get(event_type)
    if span_name is None:
        return
    try:
        from opentelemetry.trace import SpanKind, StatusCode

        # 属性名以字面量落在 _semconv_attributes（semconv 包内部布局随版本变化，
        # 不引私有常量；集中映射层 = 破坏性变更只改本文件）。
        attributes = _semconv_attributes(event_type, name, detail)
        span = tracer.start_span(span_name, attributes=attributes, kind=SpanKind.INTERNAL)
        span.set_status(StatusCode.ERROR if status in {"failed", "error"} else StatusCode.OK)
        span.end()
    except Exception:  # noqa: BLE001 —— 观测层异常不进内核路径
        logger.debug("otel span emission failed for %s/%s", event_type, phase, exc_info=True)


def _semconv_attributes(event_type: str, name: str, detail: dict[str, Any] | None) -> dict[str, Any]:
    """GenAI 语义属性（Development 口径，映射集中于此）。"""
    attributes: dict[str, Any] = {"gen_ai.system": "qianzhi"}
    if event_type in {"model", "tool", "approval", "run"}:
        attributes["gen_ai.operation.name"] = {"model": "chat", "tool": "execute_tool", "approval": "execute_tool",
                                               "run": "execute_agent_task"}[event_type]
    if name:
        attributes["gen_ai.agent.name"] = name
    detail = detail or {}
    if event_type == "model":
        model = detail.get("model") or detail.get("model_name")
        if model:
            attributes["gen_ai.request.model"] = str(model)
        usage = detail.get("usage") or {}
        if isinstance(usage, dict):
            if usage.get("prompt") is not None:
                attributes["gen_ai.usage.input_tokens"] = int(usage["prompt"])
            if usage.get("completion") is not None:
                attributes["gen_ai.usage.output_tokens"] = int(usage["completion"])
    if event_type == "run" and detail.get("stop_reason"):
        attributes["gen_ai.stop_reason"] = str(detail["stop_reason"])
    return attributes
