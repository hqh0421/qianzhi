"""Backend node catalog for schema and editor consumers."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict

NodeDefinition = Dict[str, Any]


def _port(port_id: str, title: str) -> Dict[str, str]:
    return {"id": port_id, "title": title}


def _field(
    field_id: str,
    title: str,
    field_type: str,
    *,
    default_value: object | None = None,
    placeholder: str | None = None,
    options: list[str] | None = None,
    required: bool = False,
) -> Dict[str, Any]:
    field: Dict[str, Any] = {
        "id": field_id,
        "title": title,
        "type": field_type,
    }
    if default_value is not None:
        field["defaultValue"] = default_value
    if placeholder is not None:
        field["placeholder"] = placeholder
    if options is not None:
        field["options"] = options
    if required:
        field["required"] = True
    return field


NODE_CATALOG: Dict[str, NodeDefinition] = {
    "start": {
        "type": "start",
        "name": "开始",
        "description": "工作流入口，定义输入变量。",
        "category": "trigger",
        "priority": "P0",
        "inputs": [],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field(
                "variables",
                "输入变量",
                "variables",
                default_value=[{"id": "query", "type": "paragraph", "label": "用户输入", "required": True}],
                required=True,
            )
        ],
    },
    "webhook": {
        "type": "webhook",
        "name": "Webhook",
        "description": "HTTP 触发入口。",
        "category": "trigger",
        "priority": "P0",
        "inputs": [],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("path", "路径", "input", placeholder="/webhook/customer-created"),
            _field("method", "方法", "select", default_value="POST", options=["POST", "GET"]),
        ],
    },
    "end": {
        "type": "end",
        "name": "结束",
        "description": "工作流出口，返回最终输出。",
        "category": "logic",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [],
        "subBlocks": [_field("outputs", "输出变量", "end-outputs", default_value=[], required=True)],
    },
    "llm": {
        "type": "llm",
        "name": "LLM",
        "description": "调用大语言模型生成文本。",
        "category": "ai",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("tokens", "Tokens")],
        "subBlocks": [
            _field("model", "模型", "input", placeholder="默认模型"),
            _field("prompt", "Prompt", "textarea", placeholder="系统或任务提示词"),
            _field("temperature", "Temperature", "number", default_value=0.7),
            _field("maxTokens", "Max Tokens", "number", default_value=2000),
        ],
    },
    "agent": {
        "type": "agent",
        "name": "Agent",
        "description": "自主规划并调用工具完成任务。",
        "category": "ai",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("messages", "Messages", "messages", required=True),
            _field("model", "模型", "input", placeholder="默认模型"),
            _field("tools", "工具", "tool-array", default_value=[]),
            _field(
                "memoryType",
                "记忆",
                "select",
                default_value="none",
                options=["none", "conversation", "sliding_window", "sliding_window_tokens"],
            ),
            _field("conversationId", "Conversation ID", "input", placeholder="workflow:{workflowId}:default"),
            _field("responseFormat", "Response Format", "json", placeholder='{"type":"object"}'),
            _field("maxSteps", "最大工具步数", "number", default_value=5),
        ],
    },
    "classifier": {
        "type": "classifier",
        "name": "分类器",
        "description": "根据输入内容进行意图或类别判断。",
        "category": "ai",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("label", "分类"), _port("score", "置信度")],
        "subBlocks": [
            _field("categories", "分类选项", "json", default_value=[]),
            _field("prompt", "分类提示词", "textarea", placeholder="请判断用户问题属于哪个分类"),
        ],
    },
    "condition": {
        "type": "condition",
        "name": "条件分支",
        "description": "根据条件命中不同分支。",
        "category": "logic",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("true", "True"), _port("false", "False")],
        "subBlocks": [_field("conditions", "条件", "json", default_value={"conditions": [], "logicalOperator": "AND"})],
    },
    "loop": {
        "type": "loop",
        "name": "循环",
        "description": "遍历列表后输出完成分支。",
        "category": "logic",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("item", "Item"), _port("done", "Done")],
        "subBlocks": [
            _field("listVariable", "列表变量", "input", placeholder="{{items}}"),
            _field("iterationLimit", "迭代上限", "number", default_value=100),
        ],
    },
    "iteration": {
        "type": "iteration",
        "name": "迭代",
        "description": "循环体中的单步处理。",
        "category": "logic",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("itemVariable", "当前项变量", "input", default_value="item")],
    },
    "parallel": {
        "type": "parallel",
        "name": "并行",
        "description": "并行分支汇合。",
        "category": "logic",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [],
    },
    "error": {
        "type": "error",
        "name": "错误处理",
        "description": "异常降级处理节点。",
        "category": "logic",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [],
    },
    "template": {
        "type": "template",
        "name": "文本处理",
        "description": "模板渲染与文本拼接。",
        "category": "core",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("template", "模板", "textarea", placeholder="{{query}}")],
    },
    "code": {
        "type": "code",
        "name": "代码执行",
        "description": "执行 JavaScript 或 Python 代码。",
        "category": "core",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("error", "错误")],
        "subBlocks": [
            _field("language", "语言", "select", default_value="javascript", options=["javascript", "python"]),
            _field("code", "代码", "code", placeholder="return { result: input }"),
        ],
    },
    "variable": {
        "type": "variable",
        "name": "变量赋值",
        "description": "设置变量。",
        "category": "core",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("variableName", "变量名", "input", placeholder="score"),
            _field("value", "变量值", "textarea", placeholder="{{llm.output}}"),
        ],
    },
    "var-agg": {
        "type": "var-agg",
        "name": "变量聚合",
        "description": "聚合多个分支输出。",
        "category": "core",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [],
    },
    "param-extract": {
        "type": "param-extract",
        "name": "参数提取",
        "description": "从文本中提取结构化参数。",
        "category": "ai",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("params", "参数")],
        "subBlocks": [_field("parameters", "参数定义", "json", default_value=[])],
    },
    "datetime": {
        "type": "datetime",
        "name": "日期时间",
        "description": "获取当前时间。",
        "category": "core",
        "priority": "P1",
        "inputs": [],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("format", "格式", "input", default_value="%Y-%m-%d %H:%M:%S")],
    },
    "calculator": {
        "type": "calculator",
        "name": "计算器",
        "description": "计算表达式。",
        "category": "core",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("result", "结果")],
        "subBlocks": [_field("expression", "表达式", "input", placeholder="{{a}} + {{b}}")],
    },
    "api": {
        "type": "api",
        "name": "HTTP 请求",
        "description": "调用外部 HTTP API。",
        "category": "integration",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("response", "响应"), _port("status", "状态码")],
        "subBlocks": [
            _field("method", "方法", "select", default_value="GET", options=["GET", "POST", "PUT", "PATCH", "DELETE"]),
            _field("url", "URL", "input", placeholder="https://api.example.com/data"),
            _field("headers", "Headers", "json", default_value={}),
            _field("body", "Body", "textarea", placeholder="{{prev.output}}"),
        ],
    },
    "http": {
        "type": "http",
        "name": "HTTP 请求",
        "description": "兼容 HTTP/API 节点类型。",
        "category": "integration",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("response", "响应"), _port("status", "状态码")],
        "subBlocks": [
            _field("method", "方法", "select", default_value="GET", options=["GET", "POST", "PUT", "PATCH", "DELETE"]),
            _field("url", "URL", "input", placeholder="https://api.example.com/data"),
            _field("headers", "Headers", "json", default_value={}),
            _field("body", "Body", "textarea", placeholder="{{prev.output}}"),
        ],
    },
    "tool": {
        "type": "tool",
        "name": "工具调用",
        "description": "调用注册工具或 MCP 工具。",
        "category": "integration",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("tool", "工具", "input", placeholder="tool id")],
    },
    "json": {
        "type": "json",
        "name": "JSON 处理",
        "description": "JSON 解析和转换。",
        "category": "core",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [],
    },
    "list": {
        "type": "list",
        "name": "列表处理",
        "description": "列表拆分、过滤、聚合。",
        "category": "core",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [],
    },
    "knowledge": {
        "type": "knowledge",
        "name": "知识库检索",
        "description": "从知识库检索相关文档。",
        "category": "ai",
        "priority": "P0",
        "inputs": [_port("query", "查询")],
        "outputs": [_port("documents", "文档")],
        "subBlocks": [
            _field("knowledgeBaseId", "知识库 ID", "input", placeholder="knowledge base id", required=True),
            _field("query", "查询文本", "textarea", placeholder="{{输入变量}}", required=True),
            _field("topK", "返回数量", "number", placeholder="5"),
            _field("scoreThreshold", "分数阈值", "number", placeholder="0.0"),
            _field("retrievalMethod", "检索方法", "select", options=[
                {"value": "semantic_search", "label": "语义检索"},
                {"value": "full_text_search", "label": "全文检索"},
                {"value": "hybrid_search", "label": "混合检索"},
                {"value": "keyword_search", "label": "关键词检索"},
            ]),
        ],
    },
    "subflow": {
        "type": "subflow",
        "name": "子流程",
        "description": "调用另一个工作流。",
        "category": "logic",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("workflowId", "子流程 ID", "input")],
    },
    "file-search": {
        "type": "file-search",
        "name": "文件检索",
        "description": "搜索文件库。",
        "category": "integration",
        "priority": "P2",
        "inputs": [_port("query", "查询")],
        "outputs": [_port("files", "文件")],
        "subBlocks": [],
    },
    "weather": {
        "type": "weather",
        "name": "天气查询",
        "description": "查询天气信息。",
        "category": "integration",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("weather", "天气")],
        "subBlocks": [_field("location", "地点", "input")],
    },
    "slack": {
        "type": "slack",
        "name": "Slack 通知",
        "description": "发送 Slack 消息。",
        "category": "communication",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("recipient", "接收目标", "input"), _field("message", "消息内容", "textarea")],
    },
    "gmail": {
        "type": "gmail",
        "name": "Gmail",
        "description": "发送邮件。",
        "category": "communication",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("recipient", "收件人", "input"), _field("message", "消息内容", "textarea")],
    },
    "wecom": {
        "type": "wecom",
        "name": "企业微信",
        "description": "发送企业微信消息。",
        "category": "communication",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("recipient", "接收目标", "input"), _field("message", "消息内容", "textarea")],
    },
    "discord": {
        "type": "discord",
        "name": "Discord",
        "description": "发送 Discord 消息。",
        "category": "communication",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("recipient", "接收目标", "input"), _field("message", "消息内容", "textarea")],
    },
    "email": {
        "type": "email",
        "name": "邮件",
        "description": "兼容邮件节点类型。",
        "category": "communication",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("recipient", "收件人", "input"), _field("message", "消息内容", "textarea")],
    },
}

def get_node_definition(node_type: str) -> Dict[str, Any] | None:
    definition = NODE_CATALOG.get(node_type)
    return deepcopy(definition) if definition else None


def list_node_definitions() -> list[Dict[str, Any]]:
    return [deepcopy(definition) for definition in NODE_CATALOG.values()]
