"""内置节点处理器。"""

from __future__ import annotations

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.utils import (
    evaluate_condition,
    get_upstream_output,
    parse_list_count,
    render_template,
    utc_now,
)


class BaseNodeHandler:
    node_type = ""

    def config(self, context: NodeExecutionContext) -> dict:
        return context.node.get("config", {}) or {}

    def upstream(self, context: NodeExecutionContext) -> str:
        return get_upstream_output(
            context.node["id"],
            context.step_outputs,
            context.workflow.get("edges", []),
        )


class StartNodeHandler(BaseNodeHandler):
    node_type = "starter"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        starter_variables = config.get("variables", [])
        if isinstance(starter_variables, list):
            for item in starter_variables:
                if isinstance(item, dict) and item.get("id"):
                    context.variables[str(item["id"])] = context.user_input
        return NodeExecutionResult(output=f"收到输入：{context.user_input}")


class WebhookNodeHandler(StartNodeHandler):
    node_type = "webhook"


class EndNodeHandler(BaseNodeHandler):
    node_type = "end"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        answer = config.get("answer")
        upstream = self.upstream(context)
        output = render_template(answer, context.user_input, context.step_outputs, context.variables) if answer else (upstream or context.user_input)
        return NodeExecutionResult(output=output)


class ConditionNodeHandler(BaseNodeHandler):
    node_type = "condition"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        matched = evaluate_condition(self.config(context), context.user_input, context.step_outputs, context.variables)
        branch = "true" if matched else "false"
        return NodeExecutionResult(
            output=f"{context.node['title']}：条件判断结果为 {branch}。",
            selected_handles={branch},
        )


class LoopNodeHandler(BaseNodeHandler):
    node_type = "loop"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        list_expr = config.get("listVariable") or config.get("items") or self.upstream(context) or context.user_input
        rendered = render_template(list_expr, context.user_input, context.step_outputs, context.variables)
        count = parse_list_count(rendered)
        context.variables["loopCount"] = count
        return NodeExecutionResult(
            output=f"{context.node['title']}：检测到 {count} 个待处理项，当前按简化模式完成循环。",
            selected_handles={"done"},
        )


class IterationNodeHandler(LoopNodeHandler):
    node_type = "iteration"


class StaticMessageNodeHandler(BaseNodeHandler):
    node_type = "static"
    message = "节点执行完成。"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        return NodeExecutionResult(output=f"{context.node['title']}：{self.message}")


class ParallelNodeHandler(StaticMessageNodeHandler):
    node_type = "parallel"
    message = "并行分支已汇合。"


class ErrorNodeHandler(StaticMessageNodeHandler):
    node_type = "error"
    message = "已执行降级逻辑。"


class LlmNodeHandler(BaseNodeHandler):
    node_type = "llm"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        upstream = self.upstream(context)
        model_config = context.model_config
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider

            provider = create_provider(model_config.provider_id, model_config.base_url, model_config.api_key)
            try:
                system_content = config.get("prompt", "")
                if isinstance(system_content, list):
                    system_content = " ".join(item.get("text", "") for item in system_content if isinstance(item, dict))
                if not system_content:
                    system_content = f"你是千智工作流节点「{context.node['title']}」"

                user_content = f"用户输入：{context.user_input}"
                if upstream:
                    user_content += f"\n\n上游输出：\n{upstream}"

                response = await provider.chat_completion(
                    model=model_config.model,
                    messages=[
                        {"role": "system", "content": system_content},
                        {"role": "user", "content": user_content},
                    ],
                    temperature=model_config.temperature,
                    max_tokens=model_config.max_tokens,
                )
                return NodeExecutionResult(output=response.text)
            except Exception as exc:
                message = f"模型调用失败：{str(exc)[:200]}"
                return NodeExecutionResult(status="failed", output=message, error=message)

        prompt = render_template(config.get("prompt", ""), context.user_input, context.step_outputs, context.variables)
        mock_output = f"## {context.node['title']}\n基于输入生成结果：{upstream or context.user_input}"
        if prompt:
            mock_output += f"\n\n指令：{prompt}"
        return NodeExecutionResult(output=mock_output)


class AgentNodeHandler(LlmNodeHandler):
    node_type = "agent"


class ClassifierNodeHandler(BaseNodeHandler):
    node_type = "classifier"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        classes = self.config(context).get("classes", [])
        if classes:
            return NodeExecutionResult(output=f"分类结果：{classes[0].get('name', '未知')}")
        return NodeExecutionResult(output="分类完成")


class TemplateNodeHandler(BaseNodeHandler):
    node_type = "template"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        template = self.config(context).get("template", self.upstream(context) or context.user_input)
        result = render_template(template, context.user_input, context.step_outputs, context.variables)
        return NodeExecutionResult(output=result or "模板处理完成")


class CodeNodeHandler(BaseNodeHandler):
    node_type = "code"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        language = self.config(context).get("language", "javascript")
        return NodeExecutionResult(output=f"{context.node['title']}：{language} 代码执行完成。")


class VariableNodeHandler(BaseNodeHandler):
    node_type = "variable"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        variable_name = config.get("variableName") or config.get("name") or "value"
        value = render_template(config.get("value", self.upstream(context) or context.user_input), context.user_input, context.step_outputs, context.variables)
        context.variables[str(variable_name)] = value
        return NodeExecutionResult(output=f"{context.node['title']}：变量 {variable_name} 已更新为 {value}")


class VarAggNodeHandler(StaticMessageNodeHandler):
    node_type = "var-agg"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        return NodeExecutionResult(output=f"{context.node['title']}：已聚合 {len(context.step_outputs)} 个分支输出。")


class ParamExtractNodeHandler(StaticMessageNodeHandler):
    node_type = "param-extract"
    message = "参数提取完成。"


class DatetimeNodeHandler(BaseNodeHandler):
    node_type = "datetime"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        value = utc_now(self.config(context).get("format", "%Y-%m-%d %H:%M:%S"))
        context.variables["datetime"] = value
        return NodeExecutionResult(output=value)


class CalculatorNodeHandler(BaseNodeHandler):
    node_type = "calculator"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        expression = render_template(self.config(context).get("expression", ""), context.user_input, context.step_outputs, context.variables)
        return NodeExecutionResult(output=f"{context.node['title']}：计算完成。表达式：{expression or '未提供'}")


class ApiNodeHandler(BaseNodeHandler):
    node_type = "api"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        method = config.get("method", "GET")
        url = render_template(config.get("url", ""), context.user_input, context.step_outputs, context.variables)
        return NodeExecutionResult(output=f"{context.node['title']}：{method} {url or '未配置 URL'} 请求完成（模拟）。")


class HttpNodeHandler(ApiNodeHandler):
    node_type = "http"


class ToolNodeHandler(StaticMessageNodeHandler):
    node_type = "tool"
    message = "工具调用完成。"


class NotifyNodeHandler(BaseNodeHandler):
    node_type = "notify"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        recipient = render_template(self.config(context).get("recipient", ""), context.user_input, context.step_outputs, context.variables)
        return NodeExecutionResult(output=f"{context.node['title']}：消息已准备发送到 {recipient or '默认目标'}（模拟）。")


class JsonNodeHandler(StaticMessageNodeHandler):
    node_type = "json"
    message = "JSON 处理完成。"


class ListNodeHandler(StaticMessageNodeHandler):
    node_type = "list"
    message = "列表处理完成。"


class KnowledgeNodeHandler(StaticMessageNodeHandler):
    node_type = "knowledge"
    message = "知识库检索完成（模拟）。"


class SubflowNodeHandler(StaticMessageNodeHandler):
    node_type = "subflow"
    message = "子流程调用完成。"


class FileSearchNodeHandler(StaticMessageNodeHandler):
    node_type = "file-search"
    message = "文件检索完成（模拟）。"


class WeatherNodeHandler(StaticMessageNodeHandler):
    node_type = "weather"
    message = "天气查询完成（模拟）。"
