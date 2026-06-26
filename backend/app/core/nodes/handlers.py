"""内置节点处理器。"""

from __future__ import annotations

import json
from typing import Any

from app.core.nodes.base import NodeExecutionContext, NodeExecutionResult
from app.core.nodes.utils import (
    coerce_bool,
    evaluate_condition,
    get_upstream_output,
    parse_list_count,
    render_template,
    utc_now,
)
from app.services.code_sandbox import CodeSandboxError, run_code_in_sandbox


class BaseNodeHandler:
    node_type = ""

    def config(self, context: NodeExecutionContext) -> dict:
        return context.node.get("config", {}) or {}

    def resolved_config(self, context: NodeExecutionContext) -> dict:
        resolved = context.inputs.get("resolvedConfig")
        return resolved if isinstance(resolved, dict) else self.config(context)

    def upstream(self, context: NodeExecutionContext) -> str:
        upstream = context.inputs.get("upstreamOutput")
        if isinstance(upstream, str):
            return upstream
        return get_upstream_output(
            context.node["id"],
            context.step_outputs,
            context.workflow.get("edges", []),
        )


class StartNodeHandler(BaseNodeHandler):
    node_type = "start"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import json as _json
        config = self.resolved_config(context)
        starter_variables = config.get("variables", [])
        result: dict[str, Any] = {}
        if isinstance(starter_variables, list):
            for item in starter_variables:
                if isinstance(item, dict) and item.get("id"):
                    var_id = str(item["id"])
                    # 优先用用户输入，没有则用 defaultValue
                    value = context.user_input or item.get("defaultValue", "")
                    context.variables[var_id] = value
                    result[var_id] = value
        # 输出结构化 JSON，下游节点可通过 {{start.output}} 引用
        output = _json.dumps(result, ensure_ascii=False) if result else context.user_input
        return NodeExecutionResult(output=output)


class WebhookNodeHandler(StartNodeHandler):
    node_type = "webhook"


class EndNodeHandler(BaseNodeHandler):
    node_type = "end"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        outputs_config = config.get("outputs") or []
        rendered_outputs: dict[str, str] = {}

        if isinstance(outputs_config, list):
            for item in outputs_config:
                if not isinstance(item, dict):
                    continue
                variable_name = str(item.get("variable") or item.get("name") or "").strip()
                value_template = str(item.get("value") or item.get("valueTemplate") or "").strip()
                if not variable_name or not value_template:
                    continue
                rendered_outputs[variable_name] = render_template(
                    value_template,
                    context.user_input,
                    context.step_outputs,
                    context.variables,
                )

        if rendered_outputs:
            output = json.dumps(rendered_outputs, ensure_ascii=False)
            return NodeExecutionResult(output=output, inputs=context.inputs, outputs=rendered_outputs)

        upstream = self.upstream(context)
        output = upstream or context.user_input
        return NodeExecutionResult(output=output, inputs=context.inputs, outputs={"output": output})


class ConditionNodeHandler(BaseNodeHandler):
    node_type = "condition"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        matched = evaluate_condition(self.resolved_config(context), context.user_input, context.step_outputs, context.variables)
        branch = "true" if matched else "false"
        return NodeExecutionResult(
            output=f"{context.node['title']}：条件判断结果为 {branch}。",
            selected_handles={branch},
            inputs=context.inputs,
            outputs={"matched": matched, "selectedHandle": branch},
        )


class LoopNodeHandler(BaseNodeHandler):
    node_type = "loop"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        list_expr = config.get("listVariable") or config.get("items") or self.upstream(context) or context.user_input
        rendered = list_expr if isinstance(list_expr, str) else str(list_expr)
        count = parse_list_count(rendered)
        context.variables["loopCount"] = count
        return NodeExecutionResult(
            output=f"{context.node['title']}：检测到 {count} 个待处理项，当前按简化模式完成循环。",
            selected_handles={"done"},
            inputs=context.inputs,
            outputs={"count": count, "selectedHandle": "done"},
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
        config = self.resolved_config(context)
        upstream = self.upstream(context)
        model_config = await self._resolve_runtime_model_config(config, context)
        messages = self._build_messages(config, context, upstream)
        temperature = self._coerce_float(config.get("temperature"), getattr(model_config, "temperature", 0.7) if model_config else 0.7)
        max_tokens = self._coerce_int(
            config.get("maxTokens") or config.get("max_tokens"),
            getattr(model_config, "max_tokens", 4096) if model_config else 4096,
        )
        model_name = self._resolve_model_name(config, model_config, context.model_config)
        response_format = self._parse_json_like(config.get("responseFormat") or config.get("response_format"))
        structured_enabled = self._truthy(config.get("structuredOutputEnabled") or config.get("structured_output_enabled"))
        vision_config = config.get("vision") if isinstance(config.get("vision"), dict) else {}
        vision_enabled = self._truthy(config.get("visionEnabled") or vision_config.get("enabled"))
        if model_config and model_config.provider_id != "mock" and model_config.api_key.strip():
            from app.core.model.openai_provider import create_provider

            provider = create_provider(
                model_config.provider_id,
                model_config.base_url,
                model_config.api_key,
                is_full_url=getattr(model_config, "is_full_url", False),
            )
            try:
                response = await provider.chat_completion(
                    model=model_name,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                structured = self._extract_structured_output(response.text, response_format) if structured_enabled else None
                outputs = {
                    "output": response.text,
                    "model": model_name,
                    "tokens": (response.input_tokens or 0) + (response.output_tokens or 0),
                    "inputTokens": response.input_tokens,
                    "outputTokens": response.output_tokens,
                    "structured": structured,
                }
                return NodeExecutionResult(
                    output=response.text,
                    inputs={
                        "displayInputs": context.inputs.get("displayInputs", {}),
                        "messages": messages,
                        "model": model_name,
                        "temperature": temperature,
                        "maxTokens": max_tokens,
                        "context": self._context_snapshot(config),
                        "vision": {"enabled": vision_enabled, "variable": config.get("visionVariable")},
                    },
                    outputs=outputs,
                )
            except Exception as exc:
                message = f"模型调用失败：{str(exc)[:200]}"
                return NodeExecutionResult(status="failed", output=message, error=message)

        prompt = "\n\n".join(message["content"] for message in messages if message.get("content"))
        mock_output = f"## {context.node['title']}\n基于输入生成结果：{upstream or context.user_input}"
        if prompt:
            mock_output += f"\n\n指令：{prompt}"
        structured = self._extract_structured_output(mock_output, response_format) if structured_enabled else None
        estimated_input_tokens = self._estimate_tokens(prompt)
        estimated_output_tokens = self._estimate_tokens(mock_output)
        return NodeExecutionResult(
            output=mock_output,
            inputs={
                "displayInputs": context.inputs.get("displayInputs", {}),
                "messages": messages,
                "model": model_name,
                "temperature": temperature,
                "maxTokens": max_tokens,
                "context": self._context_snapshot(config),
                "vision": {"enabled": vision_enabled, "variable": config.get("visionVariable")},
                **context.inputs,
            },
            outputs={
                "output": mock_output,
                "model": model_name,
                "tokens": estimated_input_tokens + estimated_output_tokens,
                "inputTokens": estimated_input_tokens,
                "outputTokens": estimated_output_tokens,
                "structured": structured,
            },
        )

    def _build_messages(
        self,
        config: dict[str, Any],
        context: NodeExecutionContext,
        upstream: str,
    ) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        system_prompt = config.get("systemPrompt")
        if system_prompt:
            messages.insert(
                0,
                {"role": "system", "content": render_template(str(system_prompt), context.user_input, context.step_outputs, context.variables)},
            )

        context_text = self._resolve_context_text(config, context)
        user_parts = [f"用户输入：{context.user_input}"]
        if upstream:
            user_parts.append(f"上游输出：\n{upstream}")
        if context_text:
            user_parts.append(f"上下文：\n{context_text}")
        if not messages:
            messages.append({"role": "system", "content": f"你是千智工作流节点「{context.node['title']}」。"})
        messages.append({"role": "user", "content": "\n\n".join(user_parts)})
        return messages

    def _resolve_context_text(self, config: dict[str, Any], context: NodeExecutionContext) -> str:
        context_config = config.get("context") if isinstance(config.get("context"), dict) else {}
        enabled = self._truthy(config.get("contextEnabled") or context_config.get("enabled"))
        if not enabled:
            return ""
        selector = config.get("contextVariable") or context_config.get("variable_selector") or ""
        if isinstance(selector, list):
            selector = ".".join(str(item) for item in selector if item)
        return render_template(str(selector), context.user_input, context.step_outputs, context.variables).strip()

    def _context_snapshot(self, config: dict[str, Any]) -> dict[str, Any]:
        context_config = config.get("context") if isinstance(config.get("context"), dict) else {}
        return {
            "enabled": self._truthy(config.get("contextEnabled") or context_config.get("enabled")),
            "variable": config.get("contextVariable") or context_config.get("variable_selector"),
        }

    async def _resolve_runtime_model_config(self, config: dict[str, Any], context: NodeExecutionContext) -> Any:
        raw_model = config.get("model")
        if not raw_model or not context.session:
            return context.model_config
        if isinstance(raw_model, dict):
            raw_model = raw_model.get("id") or raw_model.get("configId") or raw_model.get("modelConfigId")
        if not isinstance(raw_model, str) or not raw_model.strip():
            return context.model_config

        from app.services.model_service import ModelConfigService

        selected = await ModelConfigService(context.session).get_config_by_id(raw_model.strip(), "llm")
        return selected or context.model_config

    def _resolve_model_name(self, config: dict[str, Any], model_config: Any, fallback_model_config: Any = None) -> str:
        raw_model = config.get("model")
        if model_config and raw_model and getattr(model_config, "id", None) == raw_model:
            return str(getattr(model_config, "model", "mock"))
        if isinstance(raw_model, dict):
            return str(raw_model.get("name") or raw_model.get("model") or getattr(model_config, "model", "mock"))
        if raw_model and not (model_config and getattr(model_config, "id", None) == raw_model):
            return str(raw_model)
        return str(getattr(model_config, "model", getattr(fallback_model_config, "model", "mock")))

    def _parse_json_like(self, value: Any) -> Any:
        if isinstance(value, str) and value.strip():
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return None
        return value if isinstance(value, (dict, list)) else None

    def _extract_structured_output(self, text: str, schema: Any) -> Any:
        if not schema:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None

    def _truthy(self, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() in {"1", "true", "yes", "on", "enabled"}
        return bool(value)

    def _coerce_float(self, value: Any, fallback: float) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return fallback

    def _coerce_int(self, value: Any, fallback: int) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return fallback

    def _estimate_tokens(self, text: str) -> int:
        return max(1, len(text or "") // 3)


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
        template = self.resolved_config(context).get("template", self.upstream(context) or context.user_input)
        result = template if isinstance(template, str) else str(template)
        return NodeExecutionResult(output=result or "模板处理完成", inputs=context.inputs, outputs={"result": result})


class CodeNodeHandler(BaseNodeHandler):
    node_type = "code"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import json

        config = self.resolved_config(context)
        language = str(config.get("language") or "javascript").lower()
        code = str(config.get("code") or "")
        timeout_seconds = self._coerce_timeout_seconds(config.get("timeoutSeconds") or config.get("timeout"))

        if not code.strip():
            return NodeExecutionResult(
                status="failed",
                output="未提供代码。",
                error="代码执行节点必须提供 code 配置。",
                selected_handles={"error"},
            )

        upstream = self.upstream(context)
        input_data = dict(context.inputs)
        input_data["variables"] = dict(context.variables)

        try:
            sandbox_result = await run_code_in_sandbox(
                language=language,
                code=code,
                input_data=input_data,
                timeout_seconds=timeout_seconds,
            )
        except CodeSandboxError as exc:
            message = f"代码沙箱执行失败：{exc}"
            return NodeExecutionResult(
                status="failed",
                output=message,
                inputs={**context.inputs, "language": language, "sandboxInput": input_data},
                outputs={"result": None, "stdout": "", "error": str(exc)},
                error=message,
                selected_handles={"error"},
            )

        if not sandbox_result.ok:
            message = sandbox_result.error or "代码执行失败"
            return NodeExecutionResult(
                status="failed",
                output=f"## {context.node.get('title', '代码执行')}（{language}）\n\n**错误**:\n```\n{message}\n```",
                inputs={**context.inputs, "language": language, "sandboxInput": input_data},
                outputs={
                    "result": None,
                    "stdout": sandbox_result.stdout,
                    "error": message,
                    "traceback": sandbox_result.traceback,
                },
                error=message,
                selected_handles={"error"},
            )

        result = sandbox_result.result
        if result is not None:
            context.variables[f"{context.node['id']}_result"] = result

        result_text = (
            json.dumps(result, ensure_ascii=False, indent=2)
            if isinstance(result, (dict, list))
            else "" if result is None else str(result)
        )
        sections = []
        if sandbox_result.stdout:
            sections.append(f"**输出**:\n```\n{sandbox_result.stdout}\n```")
        if result is not None:
            sections.append(f"**返回值**:\n```\n{result_text}\n```")
        output = (
            f"## {context.node.get('title', '代码执行')}（{language} / Docker 沙箱）\n\n" + "\n\n".join(sections)
            if sections
            else f"## {context.node.get('title', '代码执行')}（{language} / Docker 沙箱）\n\n执行完成，无输出。"
        )
        return NodeExecutionResult(
            output=output,
            inputs={**context.inputs, "language": language, "sandboxInput": input_data},
            outputs={
                "result": result,
                "stdout": sandbox_result.stdout,
            },
            selected_handles={"output"},
        )

    def _coerce_timeout_seconds(self, value: Any) -> float | None:
        try:
            timeout = float(value)
        except (TypeError, ValueError):
            return None
        return timeout if timeout > 0 else None


class VariableNodeHandler(BaseNodeHandler):
    node_type = "variable"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.resolved_config(context)
        variable_name = config.get("variableName") or config.get("name") or "value"
        value = config.get("value", self.upstream(context) or context.user_input)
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

    TIMEZONE_OFFSETS = {
        "utc": 0,
        "beijing": 8,
        "tokyo": 9,
        "newyork": -5,
        "london": 0,
    }

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        from datetime import UTC, datetime
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        config = self.resolved_config(context)
        format_type = config.get("format") or "%Y-%m-%d %H:%M:%S"
        timezone_name = config.get("timezone") or "Asia/Shanghai"

        if format_type == "custom":
            format_string = config.get("customFormat", "%Y-%m-%d %H:%M:%S")
            if not format_string:
                format_string = "%Y-%m-%d %H:%M:%S"
        else:
            format_string = format_type

        timezone_aliases = {
            "utc": "UTC",
            "beijing": "Asia/Shanghai",
            "tokyo": "Asia/Tokyo",
            "newyork": "America/New_York",
            "london": "Europe/London",
        }
        resolved_timezone_name = timezone_aliases.get(str(timezone_name), str(timezone_name))
        try:
            tz = UTC if resolved_timezone_name == "UTC" else ZoneInfo(resolved_timezone_name)
        except ZoneInfoNotFoundError:
            return NodeExecutionResult(
                status="failed",
                output=f"Invalid timezone: {timezone_name}",
                error=f"Invalid timezone: {timezone_name}",
            )
        now = datetime.now(tz)

        try:
            datetime_string = now.strftime(format_string)
        except Exception:
            format_string = "%Y-%m-%d %H:%M:%S"
            datetime_string = now.strftime("%Y-%m-%d %H:%M:%S")

        timestamp = int(now.timestamp())

        context.variables["datetime"] = datetime_string
        context.variables["timestamp"] = timestamp
        context.variables[f"{context.node['id']}_datetime"] = datetime_string
        context.variables[f"{context.node['id']}_timestamp"] = timestamp

        output = (
            f"## {context.node['title']}\n\n"
            f"**时区**: {timezone_name.title()}\n\n"
            f"**日期时间**: `{datetime_string}`\n\n"
            f"**时间戳**: `{timestamp}`"
        )

        return NodeExecutionResult(
            output=output,
            inputs={
                "format": format_string,
                "timezone": timezone_name,
            },
            outputs={
                "datetime": datetime_string,
                "timestamp": timestamp,
            },
        )


class CalculatorNodeHandler(BaseNodeHandler):
    node_type = "calculator"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import math

        config = self.config(context)
        expression = render_template(config.get("expression", ""), context.user_input, context.step_outputs, context.variables)

        if not expression:
            return NodeExecutionResult(
                status="failed",
                output="未提供表达式",
                error="计算器节点必须提供数学表达式",
            )

        safe_math = {
            "abs": abs,
            "round": round,
            "min": min,
            "max": max,
            "sum": sum,
            "pow": pow,
            "int": int,
            "float": float,
            "pi": math.pi,
            "e": math.e,
            "sqrt": math.sqrt,
            "log": math.log,
            "log10": math.log10,
            "log2": math.log2,
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "asin": math.asin,
            "acos": math.acos,
            "atan": math.atan,
            "ceil": math.ceil,
            "floor": math.floor,
            "factorial": math.factorial,
            "gcd": math.gcd,
            "radians": math.radians,
            "degrees": math.degrees,
        }

        try:
            result = eval(expression, {"__builtins__": {}}, safe_math)

            result_str = f"{result:.6g}" if isinstance(result, float) else str(result)

            output = (
                f"## {context.node['title']}\n\n"
                f"**表达式**: `{expression}`\n\n"
                f"**结果**: `{result_str}`"
            )

            context.variables[f"{context.node['id']}_result"] = result

            return NodeExecutionResult(
                output=output,
                outputs={"expression": expression, "result": result},
            )
        except ZeroDivisionError:
            error = f"除零错误：{expression}"
            return NodeExecutionResult(status="failed", output=error, error=error)
        except Exception as exc:
            error = f"计算失败：{expression} -> {type(exc).__name__}: {str(exc)[:100]}"
            return NodeExecutionResult(status="failed", output=error, error=error)


class ApiNodeHandler(BaseNodeHandler):
    """HTTP 请求节点，对齐 Sim 的 api block + http_request tool。

    功能覆盖：
    - method: GET/POST/PUT/PATCH/DELETE
    - url: 支持模板变量
    - headers: JSON 格式
    - body: 支持 JSON/Text/XML，模板变量渲染
    - useInput: 是否将上游输出作为请求体
    - cookies: JSON 格式
    - authentication: none/basic/bearer/api_key
    - authUsername/authPassword: Basic Auth 凭据
    - saveTo: 保存响应到变量
    - output: fullResponse/selectedData/none
    - timeout: 请求超时秒数
    """
    node_type = "api"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import json

        import httpx

        config = self.config(context)
        method = config.get("method", "GET").upper()
        url = render_template(config.get("url", ""), context.user_input, context.step_outputs, context.variables)

        if not url:
            return NodeExecutionResult(
                status="failed",
                output="未配置 URL",
                error="HTTP 请求节点必须配置 URL",
            )

        # --- Headers ---
        headers_raw = config.get("headers", "")
        headers: dict[str, str] = {}
        if headers_raw:
            try:
                parsed = json.loads(headers_raw) if isinstance(headers_raw, str) else headers_raw
                if isinstance(parsed, dict):
                    headers = {str(k): str(v) for k, v in parsed.items()}
            except (json.JSONDecodeError, TypeError):
                pass

        # --- Body ---
        body: str | dict | list | None = None
        raw_body = config.get("body", "")
        if raw_body:
            rendered = render_template(str(raw_body), context.user_input, context.step_outputs, context.variables)
            try:
                body = json.loads(rendered)
            except (json.JSONDecodeError, TypeError):
                body = rendered

        # --- useInput: 将上游输出作为请求体 ---
        use_input = coerce_bool(config.get("useInput", True), True)
        if use_input and context.step_outputs:
            upstream = get_upstream_output(str(context.node.get("id") or ""), context.step_outputs, context.edges)
            if upstream:
                try:
                    body = json.loads(upstream)
                except (json.JSONDecodeError, TypeError):
                    body = upstream

        # --- Cookies ---
        cookies_raw = config.get("cookies", "")
        cookies: dict[str, str] = {}
        if cookies_raw:
            try:
                parsed = json.loads(cookies_raw) if isinstance(cookies_raw, str) else cookies_raw
                if isinstance(parsed, dict):
                    cookies = {str(k): str(v) for k, v in parsed.items()}
            except (json.JSONDecodeError, TypeError):
                pass

        # --- Authentication ---
        auth_type = str(config.get("authentication", "none")).lower()
        auth_username = config.get("authUsername", "")
        auth_password = config.get("authPassword", "")
        auth: httpx.Auth | None = None
        if auth_type == "basic" and auth_username:
            auth = httpx.BasicAuth(str(auth_username), str(auth_password or ""))
        elif auth_type == "bearer":
            token = str(auth_password or auth_username or "")
            if token:
                headers["Authorization"] = f"Bearer {token}"
        elif auth_type == "api_key":
            key = str(auth_password or auth_username or "")
            if key:
                headers["x-api-key"] = key

        # --- Timeout ---
        timeout_seconds = float(config.get("timeout", 30))

        try:
            async with httpx.AsyncClient(
                timeout=timeout_seconds, follow_redirects=True, auth=auth
            ) as client:
                request_kwargs: dict[str, Any] = {"method": method, "url": url, "headers": headers}
                if cookies:
                    request_kwargs["cookies"] = cookies

                # --- Body encoding ---
                if method not in ("GET", "HEAD") and body is not None:
                    if isinstance(body, (dict, list)):
                        request_kwargs["json"] = body
                        headers.setdefault("Content-Type", "application/json")
                    else:
                        body_str = str(body)
                        # 自动检测内容类型
                        ct_lower = headers.get("Content-Type", "").lower()
                        if "xml" in ct_lower:
                            request_kwargs["content"] = body_str.encode("utf-8")
                            headers.setdefault("Content-Type", "application/xml")
                        else:
                            # JSON 字符串
                            try:
                                request_kwargs["json"] = json.loads(body_str)
                                headers.setdefault("Content-Type", "application/json")
                            except (json.JSONDecodeError, TypeError):
                                request_kwargs["content"] = body_str.encode("utf-8")
                                headers.setdefault("Content-Type", "text/plain; charset=utf-8")

                response = await client.request(**request_kwargs)
                response_text = response.text

                # 解析响应
                try:
                    response_data = response.json()
                except (json.JSONDecodeError, ValueError):
                    response_data = None

                # --- output 模式 ---
                output_mode = str(config.get("output", "fullResponse")).lower()
                if output_mode == "none":
                    output_value = None
                elif output_mode == "selectedData" and isinstance(response_data, dict):
                    output_value = response_data
                else:
                    output_value = response_data if response_data is not None else response_text[:5000]

                # --- saveTo: 保存到变量 ---
                save_to = config.get("saveTo", "")
                if save_to:
                    context.variables[str(save_to)] = output_value if output_value is not None else response_text[:5000]
                # 同时保存到节点级变量，供 {{nodeId.status}} 等引用
                context.variables[f"{context.node['id']}_status"] = response.status_code
                context.variables[f"{context.node['id']}_response"] = output_value if output_value is not None else response_text[:5000]

                # --- 构建输出 ---
                output_data = {
                    "status": response.status_code,
                    "headers": dict(response.headers),
                    "output": output_value,
                }

                display = (
                    f"## {context.node['title']}\n"
                    f"**{method}** `{url}`\n\n"
                    f"**状态码**: {response.status_code}\n\n"
                )
                if output_value is not None:
                    body_str = json.dumps(output_value, ensure_ascii=False, indent=2) if isinstance(output_value, (dict, list)) else str(output_value)
                    display += f"**响应**:\n```\n{body_str[:2000]}\n```"
                else:
                    display += "**响应**: 已忽略"

                return NodeExecutionResult(
                    output=display,
                    outputs=output_data,
                )
        except httpx.TimeoutException:
            error = f"HTTP 请求超时（{timeout_seconds}s）：{method} {url}"
            return NodeExecutionResult(status="failed", output=error, error=error)
        except httpx.RequestError as exc:
            error = f"HTTP 请求失败：{str(exc)[:300]}"
            return NodeExecutionResult(status="failed", output=error, error=error)
        except Exception as exc:
            error = f"HTTP 请求异常：{str(exc)[:300]}"
            return NodeExecutionResult(status="failed", output=error, error=error)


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


class KnowledgeNodeHandler(BaseNodeHandler):
    """知识库检索节点（对标 Dify KnowledgeRetrieval 节点）。

    从工作流输入/上游获取查询文本，检索指定知识库，返回检索结果。
    配置项：
      - knowledgeBaseId: 知识库 ID
      - query: 查询文本（支持 {{变量}} 引用）
      - topK: 返回数量（默认 5）
      - scoreThreshold: 分数阈值（默认 0.0）
      - retrievalMethod: 检索方法（默认 hybrid_search）
    """

    node_type = "knowledge"

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        config = self.config(context)
        kb_id = config.get("knowledgeBaseId") or config.get("knowledgeBaseId", "")

        if not kb_id:
            return NodeExecutionResult(
                status="failed",
                output=f"{context.node['title']}：未配置知识库 ID。",
                error="Missing knowledgeBaseId",
            )

        # 查询文本：优先用 query 配置，fallback 到上游输出
        raw_query = config.get("query") or config.get("query") or ""
        query = render_template(raw_query, context.user_input, context.step_outputs, context.variables)
        if not query:
            query = context.user_input

        if not query or not query.strip():
            return NodeExecutionResult(
                status="failed",
                output=f"{context.node['title']}：查询文本为空。",
                error="Empty query",
            )

        top_k = config.get("topK", 5)
        score_threshold = config.get("scoreThreshold", 0.0)
        retrieval_method = config.get("retrievalMethod", "hybrid_search")

        try:
            from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
            from app.core.rag.entities.retrieval_config import RetrievalConfig, RetrievalMethod
            from app.core.rag.keyword.pg_keyword import PgKeywordStore
            from app.core.rag.retrieval.retrieval_service import RetrievalService
            from app.core.rag.vector_store.pgvector_store import PgVectorStore
            from app.models.knowledge import KnowledgeBase
            from app.services.model_service import ModelConfigService

            kb = await context.session.get(KnowledgeBase, kb_id) if context.session else None
            embedding_provider = getattr(kb, "embedding_provider", "") if kb else ""
            embedding_model = getattr(kb, "embedding_model", "") if kb else ""

            resolved = None
            if context.session:
                service = ModelConfigService(context.session)
                resolved = await service.resolve_config(
                    model_type="text-embedding",
                    provider_id=embedding_provider or None,
                    model=embedding_model or None,
                )

            if not resolved:
                raise ValueError("未找到可用的 text embedding 模型配置。")

            dimension = 1024 if "bge" in resolved.model.lower() else (3072 if "large" in resolved.model.lower() else 1536)
            embedding = OpenAIEmbedding(
                base_url=resolved.base_url,
                is_full_url=getattr(resolved, "is_full_url", False),
                api_key=resolved.api_key,
                model=resolved.model,
            )
            vector_store = PgVectorStore(collection_name=kb_id, dimension=dimension)
            keyword_store = PgKeywordStore(collection_name=kb_id)

            retrieval_svc = RetrievalService(
                vector_store=vector_store,
                keyword_store=keyword_store,
                embedding=embedding,
            )

            config_obj = RetrievalConfig(
                search_method=RetrievalMethod(retrieval_method),
                top_k=top_k,
                score_threshold=score_threshold,
                score_threshold_enabled=score_threshold > 0,
            )

            results = await retrieval_svc.retrieve(query, config_obj)

            if not results:
                output = f"{context.node['title']}：未检索到相关文档。"
            else:
                docs_text = "\n".join(
                    f"[{i+1}] {doc.page_content[:200]}..." if len(doc.page_content) > 200 else f"[{i+1}] {doc.page_content}"
                    for i, doc in enumerate(results)
                )
                output = f"{context.node['title']}：检索到 {len(results)} 条相关文档：\n\n{docs_text}"

            return NodeExecutionResult(
                output=output,
                inputs={"query": query, "knowledgeBaseId": kb_id},
                outputs={
                    "documents": [
                        {"content": doc.page_content, "score": doc.metadata.get("score", 0)}
                        for doc in results
                    ],
                    "count": len(results),
                },
            )
        except Exception as e:
            return NodeExecutionResult(
                status="failed",
                output=f"{context.node['title']}：知识库检索失败。",
                error=str(e),
            )


class SubflowNodeHandler(StaticMessageNodeHandler):
    node_type = "subflow"
    message = "子流程调用完成。"


class FileSearchNodeHandler(StaticMessageNodeHandler):
    node_type = "file-search"
    message = "文件检索完成（模拟）。"


class WeatherNodeHandler(StaticMessageNodeHandler):
    node_type = "weather"
    message = "天气查询完成（模拟）。"
