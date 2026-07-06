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
    helper: str | None = None,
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
    if helper is not None:
        field["helper"] = helper
    if required:
        field["required"] = True
    return field


NODE_CATALOG: Dict[str, NodeDefinition] = {
    # ── 节点（Core Blocks）──
    # 触发
    "start": {
        "type": "start",
        "name": "开始",
        "description": "统一工作流入口，支持对话、手动和 API 触发。",
        "category": "trigger",
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [],
        "outputs": [],
        "subBlocks": [
            _field(
                "variables",
                "输入变量",
                "variables",
                default_value=[{"id": "query", "type": "paragraph", "label": "用户输入", "required": True}],
                required=True,
                helper="定义工作流启动时需要用户填写的输入变量。每个变量会生成一个独立的输出端口，可通过 {{start.变量ID}} 引用。",
            )
        ],
    },
    "webhook": {
        "type": "webhook",
        "name": "Webhook",
        "description": "HTTP 触发入口。",
        "category": "trigger",
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field(
                "systemPrompt",
                "系统提示词",
                "textarea",
                default_value="你是一个可靠的工作流 LLM 节点。",
                required=True,
            ),
            _field("model", "模型", "model-select", placeholder="留空使用全局模型配置"),
            _field("contextEnabled", "启用上下文", "switch", default_value=False),
            _field("contextVariable", "上下文变量", "variable", placeholder="{{knowledge.documents}}"),
            _field("visionEnabled", "启用视觉", "switch", default_value=False),
            _field("visionVariable", "视觉输入变量", "variable", placeholder="{{start.files}}"),
            _field("structuredOutputEnabled", "结构化输出", "switch", default_value=False),
            _field("responseFormat", "输出 Schema", "json", default_value={}),
            _field("temperature", "Temperature", "number", placeholder="留空使用全局模型配置"),
            _field("maxTokens", "Max Output Tokens", "number", placeholder="留空使用全局模型配置"),
        ],
    },
    "agent": {
        "type": "agent",
        "name": "Agent",
        "description": "自主规划并调用工具完成任务。支持多步推理、工具调用、记忆管理。",
        "category": "ai",
        "nodeCategory": "blocks",
        "priority": "P0",
        "tools": {"access": []},
        "inputs": [_port("input", "输入")],
        "outputs": [],
        "subBlocks": [
            _field("instruction", "系统提示词", "textarea", required=True, helper="定义 Agent 的角色、目标和约束。"),
            _field("model", "模型", "input", placeholder="留空使用默认模型"),
            _field("tools", "可用工具", "tool-array", default_value=[], helper="Agent 可调用的工具列表。"),
            _field("maxSteps", "最大步数", "number", default_value=5, helper="Agent 最大工具调用步数。"),
            _field(
                "reasoningEffort",
                "推理强度",
                "select",
                default_value="medium",
                options=["minimal", "low", "medium", "high"],
            ),
            _field(
                "verbosity",
                "详细程度",
                "select",
                default_value="medium",
                options=["low", "medium", "high"],
            ),
            _field(
                "thinkingLevel",
                "思考深度",
                "select",
                default_value="off",
                options=["off", "minimal", "low", "medium", "high", "max"],
            ),
            _field(
                "memoryType",
                "记忆模式",
                "select",
                default_value="none",
                options=["none", "conversation", "sliding_window", "sliding_window_tokens"],
            ),
            _field("conversationId", "会话 ID", "input", placeholder="workflow:{workflowId}:default"),
            _field("slidingWindowSize", "窗口大小（消息数）", "number", placeholder="消息数量"),
            _field("slidingWindowTokens", "窗口大小（Token 数）", "number", placeholder="Token 数量"),
            _field("temperature", "温度", "number", default_value=0.3),
            _field("maxTokens", "最大输出 Token", "number"),
            _field("responseFormat", "输出格式（JSON Schema）", "json", placeholder='{"type":"object"}'),
            _field("previousInteractionId", "上一轮交互 ID", "input", placeholder="可选：串联上一轮 agent 交互"),
        ],
    },
    "classifier": {
        "type": "classifier",
        "name": "分类器",
        "description": "根据输入内容进行意图或类别判断。",
        "category": "ai",
        "nodeCategory": "blocks",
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
        "description": (
            "核心工作流节点。根据布尔表达式或结构化条件对工作流进行分支。"
            "输出：conditionResult (bool)、selectedPath (json)、selectedOption (string)。"
        ),
        "category": "blocks",
        "nodeCategory": "blocks",
        "priority": "P0",
        "tools": {"access": []},
        "inputs": [_port("input", "输入")],
        "outputs": [_port("true", "True"), _port("false", "False")],
        "subBlocks": [
            _field(
                "ifElseConfig",
                "条件配置",
                "json",
                default_value={
                    "_targetBranches": [{"id": "true", "name": "IF"}, {"id": "false", "name": "ELSE"}],
                    "logical_operator": "and",
                    "cases": [
                        {
                            "case_id": "true",
                            "logical_operator": "and",
                            "conditions": [
                                {
                                    "id": "condition-1",
                                    "variable_selector": ["start", "query"],
                                    "comparison_operator": "contains",
                                    "value": "示例",
                                }
                            ],
                        }
                    ],
                },
                placeholder=(
                    '{"_targetBranches":[{"id":"true","name":"IF"},{"id":"false","name":"ELSE"}],'
                    '"logical_operator":"and","cases":[{"case_id":"true","logical_operator":"and",'
                    '"conditions":[{"id":"condition-1","variable_selector":["start","query"],'
                    '"comparison_operator":"contains","value":"示例"}]}]}'
                ),
                helper=(
                    "配置 IF/ELSE IF/ELSE 条件分支。根字段：_targetBranches、logical_operator、cases。"
                    "条件项使用 variable_selector 数组和 comparison_operator，如 contains / is / > / empty。"
                ),
                required=True,
            )
        ],
    },
    "loop": {
        "type": "loop",
        "name": "循环",
        "description": "遍历列表后输出完成分支。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("item", "Item"), _port("done", "Done")],
        "subBlocks": [
            _field("listVariable", "列表变量", "input", placeholder="{{list_node.items}}"),
            _field("iterationLimit", "迭代上限", "number", default_value=100),
        ],
    },
    "iteration": {
        "type": "iteration",
        "name": "迭代",
        "description": "循环体中的单步处理。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("itemVariable", "当前项变量", "input", default_value="item")],
    },
    "parallel": {
        "type": "parallel",
        "name": "并行",
        "description": "多分支并行执行后汇合。",
        "category": "logic",
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("template", "模板", "textarea", placeholder="{{start.query}}\n{{llm.output}}")],
    },
    "code": {
        "type": "code",
        "name": "代码执行",
        "description": (
            "执行 JavaScript/Python 代码。无 import 的 JS 本地执行，有 import 或 Python 使用 E2B 沙箱。"
            "输出：result (json)、stdout (string)。"
        ),
        "category": "blocks",
        "nodeCategory": "blocks",
        "priority": "P0",
        "tools": {"access": []},
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("stdout", "Stdout")],
        "subBlocks": [
            _field("language", "语言", "dropdown", default_value="javascript", options=["javascript", "python"]),
            _field("code", "代码", "code", placeholder="return { result: input }", required=True),
            _field("timeoutSeconds", "超时时间（秒）", "number", default_value=30),
        ],
    },
    "variable": {
        "type": "variable",
        "name": "变量赋值",
        "description": "设置变量。",
        "category": "core",
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("format", "格式", "input", default_value="%Y-%m-%d %H:%M:%S")],
    },
    "calculator": {
        "type": "calculator",
        "name": "计算器",
        "description": "计算表达式。",
        "category": "core",
        "nodeCategory": "blocks",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("result", "结果")],
        "subBlocks": [_field("expression", "表达式", "input", placeholder="{{calc_a.output}} + {{calc_b.output}}")],
    },
    "api": {
        "type": "api",
        "name": "HTTP 请求",
        "description": (
            "连接任意外部 API。支持所有标准 HTTP 方法、自定义 Headers、Query Params、Body。"
            "输出：data (json)、status (number)、headers (json)。"
        ),
        "category": "blocks",
        "nodeCategory": "tools",
        "priority": "P0",
        "tools": {"access": ["http_request"]},
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("status", "状态码"), _port("headers", "响应 Headers")],
        "subBlocks": [
            _field("url", "URL", "input", placeholder="https://api.example.com/data", required=True),
            _field("method", "方法", "select", default_value="GET", options=["GET", "POST", "PUT", "PATCH", "DELETE"]),
            _field("headers", "Headers", "textarea", placeholder='{"Content-Type": "application/json"}'),
            _field("params", "Query Params", "textarea", placeholder='{"key": "value"}'),
            _field("pathParams", "Path Params", "textarea", placeholder='{"id": "123"}'),
            _field("body", "Body", "textarea", placeholder="{{llm.output}}"),
            _field("formData", "Form Data", "textarea", placeholder='{"field": "value"}'),
            _field("useInput", "使用输入内容", "switch", default_value=True),
            _field("cookies", "Cookies", "textarea", placeholder='{"session": "abc123"}'),
            _field("authentication", "认证方式", "select", default_value="none", options=["none", "basic", "bearer", "api_key"]),
            _field("authUsername", "用户名", "input", placeholder="仅 Basic Auth 需要"),
            _field("authPassword", "密码", "input", placeholder="仅 Basic Auth 需要"),
            _field("saveTo", "保存变量", "input", placeholder="可选，保存响应到变量供后续节点引用"),
            _field("output", "输出内容", "select", default_value="fullResponse", options=["fullResponse", "selectedData", "none"]),
            _field("timeout", "超时（毫秒）", "number", default_value=300000),
            _field("retries", "重试次数", "number", default_value=0),
            _field("retryDelayMs", "重试延迟（毫秒）", "number", default_value=500),
            _field("retryMaxDelayMs", "最大重试延迟（毫秒）", "number", default_value=30000),
            _field("retryNonIdempotent", "重试非幂等方法", "switch", default_value=False),
        ],
    },
    "tool": {
        "type": "tool",
        "name": "工具调用",
        "description": "调用注册工具或 MCP 工具。",
        "category": "integration",
        "nodeCategory": "tools",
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
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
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
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [_port("query", "查询")],
        "outputs": [_port("documents", "文档")],
        "subBlocks": [
            _field("knowledgeBaseId", "知识库 ID", "input", placeholder="knowledge base id", required=True),
            _field("query", "查询文本", "textarea", placeholder="{{start.query}}", required=True),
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
        "nodeCategory": "blocks",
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
        "nodeCategory": "tools",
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
        "nodeCategory": "tools",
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
        "nodeCategory": "tools",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("sent", "已发送"), _port("status", "状态码"), _port("channel", "渠道")],
        "subBlocks": [
            _field("webhookUrl", "Webhook URL", "input", placeholder="https://hooks.example.com/..."),
            _field("message", "消息内容", "textarea"),
        ],
    },
    "gmail": {
        "type": "gmail",
        "name": "邮件",
        "description": "发送邮件。",
        "category": "communication",
        "nodeCategory": "tools",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("sent", "已发送"), _port("status", "状态码"), _port("channel", "渠道")],
        "subBlocks": [
            _field("webhookUrl", "Webhook URL", "input", placeholder="https://hooks.example.com/..."),
            _field("message", "消息内容", "textarea"),
        ],
    },
    "wecom": {
        "type": "wecom",
        "name": "企业微信",
        "description": "发送企业微信消息。",
        "category": "communication",
        "nodeCategory": "tools",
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
        "nodeCategory": "tools",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("sent", "已发送"), _port("status", "状态码"), _port("channel", "渠道")],
        "subBlocks": [
            _field("webhookUrl", "Webhook URL", "input", placeholder="https://hooks.example.com/..."),
            _field("message", "消息内容", "textarea"),
        ],
    },
    "email": {
        "type": "email",
        "name": "邮件",
        "description": "兼容邮件节点类型。",
        "category": "communication",
        "nodeCategory": "tools",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [_field("recipient", "收件人", "input"), _field("message", "消息内容", "textarea")],
    },
    
    "router": {
        "type": "router",
        "name": "智能路由",
        "description": "使用 LLM 分析输入，自动选择最佳分支路径。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("selectedPath", "选中路径")],
        "subBlocks": [
            _field("systemPrompt", "路由提示词", "textarea", placeholder="描述每个分支的用途，让模型自动选择", required=True),
            _field("model", "模型", "model-select", placeholder="留空使用全局模型配置"),
            _field("temperature", "Temperature", "number", default_value=0.3),
        ],
    },
    "wait": {
        "type": "wait",
        "name": "等待",
        "description": "暂停工作流执行一段时间。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("timeValue", "等待时长", "number", default_value=10, required=True),
            _field("timeUnit", "时间单位", "select", default_value="seconds", options=["seconds", "minutes", "hours", "days"]),
        ],
    },
    "search": {
        "type": "search",
        "name": "网络搜索",
        "description": "通过 SearXNG 聚合多个搜索引擎（百度、搜狗、Bing 等）搜索互联网获取实时信息。",
        "category": "integration",
        "nodeCategory": "tools",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("results", "搜索结果")],
        "subBlocks": [
            _field("query", "搜索查询", "textarea", placeholder="输入搜索关键词", required=True),
            _field("engines", "搜索引擎", "input", placeholder="如 baidu,sogou,bing（留空使用默认）"),
            _field("lang", "搜索语言", "select", default_value="zh", options=["zh", "en", "auto"]),
            _field("maxResults", "返回条数", "number", default_value=10),
            _field("timeRange", "时间范围", "select", default_value="", options=[
                {"value": "", "label": "不限"},
                {"value": "day", "label": "一天内"},
                {"value": "week", "label": "一周内"},
                {"value": "month", "label": "一月内"},
                {"value": "year", "label": "一年内"},
            ]),
            _field("searxngUrl", "SearXNG 地址", "input", placeholder="留空使用 SEARXNG_URL 环境变量"),
        ],
    },
    "translate": {
        "type": "translate",
        "name": "翻译",
        "description": "使用 LLM 将文本翻译为目标语言。",
        "category": "ai",
        "nodeCategory": "blocks",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("text", "待翻译文本", "textarea", placeholder="输入要翻译的文本", required=True),
            _field("targetLanguage", "目标语言", "input", placeholder="例如：英语、日语、法语", required=True),
            _field("model", "模型", "model-select", placeholder="留空使用全局模型配置"),
        ],
    },
    "evaluator": {
        "type": "evaluator",
        "name": "评估器",
        "description": "使用 LLM 对内容按指标进行评分评估。",
        "category": "ai",
        "nodeCategory": "blocks",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("scores", "评分结果")],
        "subBlocks": [
            _field("content", "待评估内容", "textarea", placeholder="输入要评估的内容", required=True),
            _field("metrics", "评估指标", "textarea", placeholder='[{"name":"质量","description":"内容质量","range":{"min":1,"max":10}}]', required=True),
            _field("model", "模型", "model-select", placeholder="留空使用全局模型配置"),
            _field("temperature", "Temperature", "number", default_value=0.3),
        ],
    },
    "human_in_the_loop": {
        "type": "human_in_the_loop",
        "name": "人工审批",
        "description": "暂停工作流等待人工审批后继续。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [
            _port("url", "审批链接"),
            _port("resumeEndpoint", "恢复接口"),
            _port("response", "展示数据"),
            _port("submission", "提交结果"),
            _port("resumeInput", "恢复输入"),
            _port("submittedAt", "提交时间"),
        ],
        "subBlocks": [
            _field("builderData", "展示数据", "response-format"),
            _field("notification", "通知配置", "tool-input", default_value=[]),
            _field("inputFormat", "恢复表单", "input-format"),
        ],
    },
    "tts": {
        "type": "tts",
        "name": "文本转语音",
        "description": "将文本转换为语音音频。",
        "category": "ai",
        "nodeCategory": "tools",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [
            _port("audioUrl", "音频 URL"),
            _port("audioFile", "音频文件"),
            _port("characterCount", "字符数"),
            _port("format", "格式"),
            _port("provider", "服务商"),
        ],
        "subBlocks": [
            _field("text", "文本内容", "textarea", placeholder="输入要转换为语音的文本", required=True),
            _field("provider", "服务商", "select", default_value="openai", options=["openai", "deepgram", "elevenlabs", "cartesia", "google", "azure", "playht"]),
            _field("model", "模型", "input", placeholder="例如：tts-1, gpt-4o-mini-tts, eleven_turbo_v2_5"),
            _field("voice", "音色", "input", placeholder="例如：alloy, aura-asteria-en, en-US-JennyNeural"),
            _field("responseFormat", "音频格式", "input", placeholder="例如：mp3, wav, opus"),
            _field("apiKey", "API Key", "input", placeholder="后续接真实 TTS 服务时使用"),
        ],
    },
    "file_parser": {
        "type": "file_parser",
        "name": "文件解析",
        "description": "解析 PDF、DOCX、XLSX、PPTX 等文件，提取文本内容。",
        "category": "tools",
        "nodeCategory": "tools",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("content", "解析内容"), _port("metadata", "元数据")],
        "subBlocks": [
            _field("fileUrl", "文件 URL", "input", placeholder="输入文件 URL 或从上游获取", required=True),
        ],
    },
}

def get_node_definition(node_type: str) -> Dict[str, Any] | None:
    definition = NODE_CATALOG.get(node_type)
    return deepcopy(definition) if definition else None


def list_node_definitions() -> list[Dict[str, Any]]:
    return [deepcopy(definition) for definition in NODE_CATALOG.values()]
