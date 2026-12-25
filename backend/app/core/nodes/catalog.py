"""Backend node catalog for schema and editor consumers."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict

NodeDefinition = Dict[str, Any]

# Nodes whose execution can fail at runtime. They may declare an ``error``
# control-flow output handle so a failed run routes to a recovery branch
# instead of silently stopping or cascading empty inputs downstream.
FALLIBLE_NODE_TYPES: frozenset[str] = frozenset({
    "llm", "agent", "api", "tool", "code", "knowledge", "search",
    "table", "file", "file_parser", "classifier", "router",
    "evaluator", "translate", "iteration",
})

# The ``error`` handle is a control-flow port, not a data output. It is valid
# on every fallible node and is activated only when the node execution fails.
ERROR_HANDLE = "error"

# ── 细粒度节点库冻结（v3.0，NODE_CONTRACT_FREEZE_V3.md §1 + V30-WP-FRZ-1）──
# 旧维度细粒度节点停止新增能力（不新增节点类型、不扩展字段语义）；存量流程只读
# 兼容（可打开、可读、可按原样运行——V30-WP-FRZ-2 落地交互面）。逐类结论：
#   冻结 = 被 capability-block/v1 六块替代的旧维度单步节点（replacedBy 指向能力块）；
#   保留 = 触发/边界结构（start/end/webhook/schedule_trigger）与确定性编排结构
#          （condition/loop/iteration/merge/parallel——编排语义，非旧维度功能节点）。
# 机械口径：本集合内节点定义的任何变更使 tests/test_node_catalog_freeze.py 快照
# 守卫失败，须显式更新快照并附理由（"停止新增能力"的快照化执行）。
FROZEN_NODE_TYPES: frozenset[str] = frozenset({
    "agent", "api", "calculator", "classifier", "code", "datetime",
    "evaluator", "file", "file_parser", "human_approval", "json",
    "knowledge", "list", "llm", "param-extract", "router", "search",
    "table", "template", "tool", "translate", "var-agg", "variable", "wait",
})

# 冻结节点 → 替代能力块（capability-block/v1，docs/tech/workflow/CAPABILITY_BLOCK_CONTRACT.md §2）
FROZEN_NODE_REPLACEMENTS: Dict[str, str] = {
    "agent": "agent-loop",
    "llm": "agent-loop",
    "classifier": "agent-loop",
    "router": "agent-loop",
    "evaluator": "agent-loop",
    "param-extract": "agent-loop",
    "code": "tool-call",
    "tool": "tool-call",
    "api": "tool-call",
    "search": "tool-call",
    "file": "tool-call",
    "template": "tool-call",
    "variable": "tool-call",
    "calculator": "tool-call",
    "datetime": "tool-call",
    "json": "tool-call",
    "list": "tool-call",
    "table": "tool-call",
    "translate": "tool-call",
    "file_parser": "tool-call",
    "var-agg": "tool-call",
    "knowledge": "knowledge-recall",
    "human_approval": "human-approval",
    "wait": "wait-trigger",
}


def _port(port_id: str, title: str, value_type: str | None = None) -> Dict[str, str]:
    port: Dict[str, str] = {"id": port_id, "title": title}
    if value_type:
        port["valueType"] = value_type
    return port


def _field(
    field_id: str,
    title: str,
    field_type: str,
    *,
    default_value: object | None = None,
    placeholder: str | None = None,
    options: list[str] | None = None,
    helper: str | None = None,
    condition: dict[str, Any] | None = None,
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
    if condition is not None:
        field["condition"] = condition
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
                default_value=[],
                required=False,
                helper="仅在运行时需要用户补充信息时添加。每个变量会生成一个独立输出端口，可通过 {{start.变量ID}} 引用。",
            )
        ],
    },
    "webhook": {
        "type": "webhook",
        "name": "Webhook",
        "description": "发布流程应用后生成固定 POST 地址的 HTTP 触发入口。",
        "category": "trigger",
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [],
        "outputs": [_port("output", "输出")],
        "subBlocks": [],
    },
    "schedule_trigger": {
        "type": "schedule_trigger",
        "name": "定时触发",
        "description": "按分钟、每天或每周自动运行当前工作流；V1 使用单实例调度服务。",
        "category": "trigger",
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("enabled", "启用计划", "switch", default_value=True),
            _field(
                "scheduleType",
                "调度类型",
                "dropdown",
                default_value="daily",
                options=["interval", "daily", "weekly"],
                required=True,
            ),
            _field("intervalMinutes", "间隔分钟", "number", default_value=60),
            _field("timeOfDay", "执行时间", "input", default_value="09:00", placeholder="HH:MM"),
            _field("weekdays", "星期（0-6）", "json", default_value=[0], helper="0 表示周一，6 表示周日。"),
            _field("timezone", "时区", "input", default_value="Asia/Shanghai", required=True),
            _field("inputs", "固定输入", "json", default_value={}, helper="每次定时运行注入工作流的 JSON 对象。"),
        ],
    },
    "end": {
        "type": "end",
        "name": "结束",
        "description": "工作流出口，返回最终输出。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P0",
        # 当前时间由节点自身按配置生成，不接收运行时用户输入。
        "inputs": [],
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
            _field("agentRef", "智能体来源", "agent-selector", default_value="inline", required=True, helper="可选择系统智能体、已发布的用户智能体版本，或节点内临时智能体。"),
            _field("instruction", "系统提示词", "textarea", required=True, helper="定义临时 Agent 的角色、目标和约束。", condition={"field": "agentRef", "value": "inline"}),
            _field("model", "模型", "input", placeholder="留空使用默认模型"),
            _field("tools", "可用工具", "tool-array", default_value=[], helper="临时 Agent 可调用的工具列表。", condition={"field": "agentRef", "value": "inline"}),
            _field("maxSteps", "最大步数", "number", default_value=5, helper="临时 Agent 最大工具调用步数。", condition={"field": "agentRef", "value": "inline"}),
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
            _field(
                "categories",
                "分类选项",
                "json",
                default_value=[],
                placeholder='[{"id": "presale", "name": "售前咨询", "keywords": ["产品", "价格"]}]',
                helper=(
                    "声明分类分支，每项为 {id, name, keywords?, pattern?}。每个分类生成一个控制流出端口，"
                    "端口 id 为分类 id（无 id 时用 name）；连线 sourceHandle 必须使用该 id。"
                ),
            ),
            _field("prompt", "分类提示词", "textarea", placeholder="请判断用户问题属于哪个分类"),
            _field("model", "模型", "model-select", placeholder="留空使用全局模型配置"),
            _field("temperature", "Temperature", "number", default_value=0.1),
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
        "description": "重复执行内部子图，直到满足退出条件或达到最大次数。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("item", "Item"), _port("done", "Done")],
        "subBlocks": [_field("loop", "循环配置", "loop-config", required=True)],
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
        "subBlocks": [
            _field("variables", "聚合变量", "json", default_value=[], helper="变量引用数组，例如 ['branch_a.output']"),
            _field("mode", "聚合模式", "select", default_value="first_non_empty", options=["first_non_empty", "collect"]),
        ],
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
        "subBlocks": [
            _field("text", "待提取文本", "textarea", placeholder="{{start.query}}"),
            _field("parameters", "参数定义", "json", default_value=[], required=True),
            _field("instruction", "提取指令", "textarea", placeholder="补充字段识别规则和边界"),
            _field("model", "模型", "model-select", placeholder="留空使用全局模型配置"),
            _field("temperature", "Temperature", "number", default_value=0.1),
        ],
    },
    "tool": {
        "type": "tool",
        "name": "插件工具动作",
        "description": "调用当前成员已授权的第三方应用动作；授权信息由插件连接托管。",
        "category": "integration",
        "nodeCategory": "tools",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("tool", "插件动作", "integration-tool", placeholder="选择已授权的插件动作", required=True),
            _field(
                "payload",
                "动作参数",
                "json",
                default_value={},
                helper="字段由所选动作自动生成，可填写固定值或映射上游变量；插件连接负责鉴权。",
            ),
        ],
    },
    "datetime": {
        "type": "datetime",
        "name": "日期时间",
        "description": "获取当前时间，按指定格式和时区输出。",
        "category": "core",
        "nodeCategory": "blocks",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "runtimeInputs": [],
        "outputs": [_port("datetime", "日期时间")],
        "subBlocks": [
            _field(
                "format",
                "日期格式",
                "select",
                default_value="%Y-%m-%d %H:%M:%S",
                options=[
                    {"value": "%Y-%m-%d %H:%M:%S", "label": "2025-01-15 14:30:00"},
                    {"value": "%Y-%m-%d %H:%M", "label": "2025-01-15 14:30"},
                    {"value": "%Y-%m-%d", "label": "2025-01-15"},
                    {"value": "%Y/%m/%d", "label": "2025/01/15"},
                    {"value": "%Y年%m月%d日 %H:%M:%S", "label": "2025年01月15日 14:30:00"},
                    {"value": "%Y年%m月%d日", "label": "2025年01月15日"},
                    {"value": "%H:%M:%S", "label": "14:30:00"},
                    {"value": "%H:%M", "label": "14:30"},
                    {"value": "%Y-%m-%dT%H:%M:%S", "label": "2025-01-15T14:30:00 (ISO)"},
                ],
                required=True,
                helper="选择输出的日期时间格式。",
            ),
            _field(
                "timezone",
                "时区",
                "select",
                default_value="Asia/Shanghai",
                options=[
                    {"value": "Asia/Shanghai", "label": "北京时间 (UTC+8)"},
                    {"value": "Asia/Tokyo", "label": "东京时间 (UTC+9)"},
                    {"value": "America/New_York", "label": "纽约时间 (UTC-5)"},
                    {"value": "Europe/London", "label": "伦敦时间 (UTC+0)"},
                    {"value": "UTC", "label": "UTC"},
                ],
                required=True,
                helper="选择时区。输出的日期时间将按此时区格式化。",
            ),
        ],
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
    "json": {
        "type": "json",
        "name": "JSON 处理",
        "description": "JSON 解析和转换。",
        "category": "core",
        "nodeCategory": "blocks",
        "priority": "P2",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field("operation", "操作", "select", default_value="parse", options=["parse", "get", "set", "stringify"]),
            _field("value", "JSON 输入", "json", default_value={}),
            _field("path", "字段路径", "input", placeholder="customer.name"),
            _field("setValue", "写入值", "textarea", placeholder="新值或 {{变量}}"),
        ],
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
        "subBlocks": [
            _field("operation", "操作", "select", default_value="normalize", options=["normalize", "length", "first", "last", "join", "slice", "filter_empty"]),
            _field("items", "列表输入", "json", default_value=[]),
            _field("separator", "连接符", "input", default_value="\n"),
            _field("start", "开始位置", "number", default_value=0),
            _field("end", "结束位置", "number"),
        ],
    },
    "table": {
        "type": "table",
        "name": "数据表",
        "description": "读取、写入、更新或删除工作区数据表行。",
        "category": "integration",
        "nodeCategory": "tools",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field(
                "operation",
                "操作",
                "select",
                default_value="query_rows",
                options=[
                    {"value": "query_rows", "label": "查询行"},
                    {"value": "get_row", "label": "按 ID 获取行"},
                    {"value": "get_schema", "label": "获取 Schema"},
                    {"value": "insert_row", "label": "插入行"},
                    {"value": "batch_insert_rows", "label": "批量插入"},
                    {"value": "upsert_row", "label": "Upsert 行"},
                    {"value": "update_row", "label": "按 ID 更新行"},
                    {"value": "update_rows_by_filter", "label": "按过滤更新"},
                    {"value": "delete_row", "label": "按 ID 删除行"},
                    {"value": "delete_rows_by_filter", "label": "按过滤删除"},
                ],
                required=True,
            ),
            _field("tableId", "数据表 ID", "input", placeholder="tbl_xxx", required=True),
            _field("rowId", "行 ID", "input", placeholder="{{table.rows[0].id}}"),
            _field("filter", "过滤条件 JSON", "json", default_value={}, helper='例如 {"status": "todo"} 或 {"age": {"$gte": 18}}'),
            _field("sort", "排序 JSON", "json", default_value={}, helper='例如 {"createdAt": "desc"}'),
            _field("rowData", "行数据 JSON", "json", default_value={}, helper="键可以使用列名或列 ID"),
            _field("rowsData", "批量行数据 JSON", "json", default_value=[]),
            _field("conflictTarget", "唯一列", "input", placeholder="Upsert 时使用的唯一列名或列 ID"),
            _field("limit", "限制", "number", default_value=100),
            _field("offset", "偏移", "number", default_value=0),
        ],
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
            _field(
                "routes",
                "路由分支",
                "json",
                default_value=[],
                placeholder='[{"id": "branch_a", "name": "分支A", "description": "命中条件描述"}]',
                helper=(
                    "声明路由分支，每项为 {id, name, description}。每个分支生成一个控制流出端口，"
                    "端口 id 为 router-{id}；连线 sourceHandle 必须使用该 id。留空时路由节点退化为直通节点。"
                ),
            ),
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
    "human_approval": {
        "type": "human_approval",
        "name": "人工确认",
        "description": "暂停工作流，等待用户批准或拒绝后再继续。",
        "category": "logic",
        "nodeCategory": "blocks",
        "priority": "P0",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出"), _port("approved", "已批准", "boolean")],
        "subBlocks": [
            _field("title", "确认标题", "input", default_value="请确认后继续", required=True),
            _field("message", "确认说明", "textarea", placeholder="说明需要确认的内容、风险和影响。", required=True),
        ],
    },
    "search": {
        "type": "search",
        "name": "联网查询",
        "description": "确定性执行仅搜索、静态正文读取或动态增强读取，并返回逐条关联的结构化结果。",
        "category": "integration",
        "nodeCategory": "tools",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [
            _port("output", "输出"),
            _port("results", "搜索结果"),
            _port("fetchedPages", "网页正文"),
            _port("quality", "搜索质量"),
        ],
        "subBlocks": [
            _field("query", "搜索查询", "textarea", placeholder="输入搜索关键词", required=True),
            _field("fetchMode", "查询模式", "select", default_value="static", options=[
                {"value": "search_only", "label": "仅搜索条目"},
                {"value": "static", "label": "搜索并读取静态正文"},
                {"value": "enhanced", "label": "搜索并增强读取"},
            ], helper="静态模式不启动浏览器；增强模式仅对明确不完整的动态页面升级。"),
            _field("engines", "搜索引擎", "input", placeholder="如 baidu,sogou,bing（留空使用默认）"),
            _field("lang", "搜索语言", "select", default_value="zh", options=["zh", "en", "auto"]),
            _field("recallMode", "召回模式", "select", default_value="auto", options=[
                {"value": "auto", "label": "自动"},
                {"value": "focused", "label": "聚焦"},
                {"value": "balanced", "label": "均衡"},
                {"value": "broad", "label": "广泛"},
            ]),
            _field("maxResults", "返回条数", "number", default_value=""),
            _field(
                "fetchMaxResults",
                "读取前 N 个结果",
                "number",
                default_value=3,
                condition={"field": "fetchMode", "value": ["static", "enhanced"]},
            ),
            _field(
                "fetchMaxChars",
                "每页正文字符上限",
                "number",
                default_value=12000,
                condition={"field": "fetchMode", "value": ["static", "enhanced"]},
            ),
            _field(
                "dynamicMaxResults",
                "最多增强读取条数",
                "number",
                default_value=1,
                helper="仅增强 requiresBrowser 的页面，范围 0-3；不使用 AI 浏览器兜底。",
                condition={"field": "fetchMode", "value": "enhanced"},
            ),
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
    "file": {
        "type": "file",
        "name": "文件",
        "description": "文件操作节点：读取、写入、追加、下载、压缩、解压、分享。完整复用 8 个文件工具后端执行逻辑。",
        "category": "tools",
        "nodeCategory": "tools",
        "priority": "P1",
        "inputs": [_port("input", "输入")],
        "outputs": [_port("output", "输出")],
        "subBlocks": [
            _field(
                "operation",
                "操作",
                "select",
                default_value="read",
                options=[
                    {"value": "read", "label": "读取元数据"},
                    {"value": "get_content", "label": "读取内容"},
                    {"value": "write", "label": "写入内容（覆盖）"},
                    {"value": "append", "label": "追加内容"},
                    {"value": "fetch", "label": "从 URL 下载"},
                    {"value": "compress", "label": "压缩多个文件"},
                    {"value": "decompress", "label": "解压 ZIP"},
                    {"value": "sharing", "label": "生成分享链接"},
                ],
                required=True,
                helper="选择文件操作类型。",
            ),
            _field("fileId", "文件 ID", "input", placeholder="输入文件 ID 或 {{fileId}}", required=True, helper="要操作的文件 ID。fetch 操作不需要此字段。"),
            _field("content", "文件内容", "textarea", placeholder="输入要写入或追加的文本内容，支持 {{变量}} 引用", helper="仅在写入/追加操作时使用。"),
            _field("url", "下载 URL", "input", placeholder="https://example.com/file.pdf", helper="仅在「从 URL 下载」操作时使用。"),
            _field("fileIds", "文件 ID 列表", "input", placeholder="file_id_1, file_id_2", helper="仅在「压缩多个文件」操作时使用，多个 ID 用逗号分隔。"),
            _field("name", "目标文件名", "input", placeholder="archive.zip 或 output.txt", helper="下载/压缩/分享时指定文件名。"),
            _field("expiresHours", "链接有效期（小时）", "input", placeholder="24", helper="仅在「生成分享链接」操作时使用，默认 24 小时。"),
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

# Fan-out and merge are explicit control-flow boundaries. They are added here
# rather than inferred from ordinary multi-edge nodes so Copilot and the canvas
# receive the same executable contract.
NODE_CATALOG.setdefault("parallel", {
    "type": "parallel", "name": "并行分支", "description": "并行启动多个下游分支。",
    "category": "logic", "nodeCategory": "blocks", "priority": "P1",
    "inputs": [_port("input", "输入")], "outputs": [_port("output", "输出")], "subBlocks": [],
})
NODE_CATALOG.setdefault("merge", {
    "type": "merge", "name": "汇合", "description": "收集多个分支的输出后继续执行。",
    "category": "logic", "nodeCategory": "blocks", "priority": "P1",
    "inputs": [_port("input", "输入")], "outputs": [_port("output", "输出"), _port("items", "结果", "object")], "subBlocks": [],
})


def _normalize_node_definition(definition: NodeDefinition) -> NodeDefinition:
    """Attach platform-wide graph and node-test semantics to a catalog entry.

    The catalog is the canonical contract shared by the workflow agent, API and
    editor.  Flow ports must never be inferred from a node's data inputs.
    """
    normalized = deepcopy(definition)
    node_type = str(normalized.get("type") or "")
    normalized.setdefault(
        "flow",
        {
            "acceptsIncoming": node_type not in {"start", "webhook", "schedule_trigger"},
            "emitsOutgoing": node_type != "end",
            "targetHandle": "input",
        },
    )
    # Fallible nodes may declare an ``error`` control-flow output handle so
    # failures can be routed to a recovery branch. Non-fallible nodes (pure
    # logic / passthrough) never trigger error routing.
    normalized["fallible"] = node_type in FALLIBLE_NODE_TYPES
    # v3.0 细粒度节点库冻结（FRZ-1）：冻结标记与替代能力块随目录透传，
    # 供 node-schemas 消费方（编辑器节点库过滤/存量流程 legacy 标识）使用。
    if node_type in FROZEN_NODE_TYPES:
        normalized["frozen"] = True
        normalized["replacedBy"] = FROZEN_NODE_REPLACEMENTS.get(node_type)
    # A node may opt in to interactive single-node test parameters.  This is
    # deliberately separate from data inputs and control-flow handles.
    normalized.setdefault("runtimeInputs", deepcopy(normalized.get("inputs") or []))
    if node_type == "iteration":
        # The outer iteration node exposes a single continuation port. Its
        # body graph is configured independently and produces an ordered item
        # array after all item executions have completed.
        outputs = normalized.setdefault("outputs", [])
        if not any(isinstance(port, dict) and port.get("id") == "items" for port in outputs):
            outputs.append(_port("items", "Items", "array"))
        fields = normalized.setdefault("subBlocks", [])
        if not any(isinstance(field, dict) and field.get("id") == "iteration" for field in fields):
            fields.append({
                "id": "iteration",
                "title": "Iteration container",
                "type": "iteration-config",
                "helper": "inputSelector, body, outputSelector, parallelism and errorStrategy",
            })
    for port_group in ("inputs", "outputs", "runtimeInputs"):
        ports = normalized.get(port_group)
        if not isinstance(ports, list):
            continue
        for port in ports:
            if not isinstance(port, dict):
                continue
            port.setdefault("valueType", _infer_port_value_type(str(port.get("id") or "")))
    return normalized


def _infer_port_value_type(port_id: str) -> str:
    """Supply a safe default contract while node schemas migrate to typed ports."""
    normalized = port_id.strip().lower()
    if normalized in {"status", "count", "tokens", "inputtokens", "outputtokens"}:
        return "number"
    if normalized in {"headers", "scores", "metadata", "json"}:
        return "object"
    if normalized in {"documents", "results", "items", "files"}:
        return "array"
    if normalized in {"datetime", "selectedpath", "text", "content", "output", "input", "query"}:
        return "string" if normalized != "output" else "any"
    return "any"

def get_node_definition(node_type: str) -> Dict[str, Any] | None:
    definition = NODE_CATALOG.get(node_type)
    return _normalize_node_definition(definition) if definition else None


def list_node_definitions() -> list[Dict[str, Any]]:
    return [_normalize_node_definition(definition) for definition in NODE_CATALOG.values()]
