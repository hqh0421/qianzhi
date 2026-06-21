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
        import json
        import sys
        import traceback
        from io import StringIO

        config = self.config(context)
        language = config.get("language", "python")
        code = config.get("code", "")

        if not code:
            return NodeExecutionResult(
                status="failed",
                output="未提供代码",
                error="代码执行节点必须提供代码",
            )

        if language.lower() != "python":
            return NodeExecutionResult(
                output=f"当前仅支持 Python 代码执行，检测到语言：{language}",
                error=f"不支持的语言：{language}",
            )

        upstream = self.upstream(context)
        input_data = {
            "userInput": context.user_input,
            "upstreamOutput": upstream,
            "variables": dict(context.variables),
            "nodeId": context.node["id"],
            "nodeTitle": context.node.get("title", ""),
        }

        safe_builtins = {
            "print": print,
            "len": len,
            "range": range,
            "int": int,
            "float": float,
            "str": str,
            "bool": bool,
            "list": list,
            "dict": dict,
            "tuple": tuple,
            "set": set,
            "type": type,
            "isinstance": isinstance,
            "enumerate": enumerate,
            "zip": zip,
            "map": map,
            "filter": filter,
            "sorted": sorted,
            "reversed": reversed,
            "min": min,
            "max": max,
            "sum": sum,
            "abs": abs,
            "round": round,
            "json": json,
            "True": True,
            "False": False,
            "None": None,
        }

        old_stdout = sys.stdout
        sys.stdout = captured_output = StringIO()

        try:
            exec_globals = {"__builtins__": safe_builtins, "input": input_data}
            exec_locals = {}

            exec(code, exec_globals, exec_locals)

            result = exec_locals.get("result")
            output_var = exec_locals.get("output")
            error_var = exec_locals.get("error")

            if error_var:
                return NodeExecutionResult(
                    status="failed",
                    output=f"代码执行返回错误：{error_var}",
                    error=str(error_var),
                )

            printed = captured_output.getvalue()
            result_parts = []
            if printed:
                result_parts.append(f"**输出**:\n```\n{printed}\n```")
            if result is not None:
                result_str = json.dumps(result, ensure_ascii=False, indent=2) if isinstance(result, (dict, list)) else str(result)
                result_parts.append(f"**返回值**:\n```\n{result_str}\n```")

            output = f"## {context.node['title']}（Python）\n\n" + "\n\n".join(result_parts) if result_parts else f"## {context.node['title']}（Python）\n执行完成，无输出。"

            if result is not None:
                context.variables[f"{context.node['id']}_result"] = result

            for key, value in exec_locals.items():
                if key.startswith("_") or key in ("input",):
                    continue
                if isinstance(value, (str, int, float, bool, list, dict)):
                    context.variables[f"{context.node['id']}_{key}"] = value

            return NodeExecutionResult(output=output, outputs={"result": result, "stdout": printed})
        except Exception as exc:
            tb = traceback.format_exc()
            error_msg = f"代码执行失败：{type(exc).__name__}: {str(exc)[:200]}"
            return NodeExecutionResult(
                status="failed",
                output=f"## {context.node['title']}（Python）\n\n**错误**:\n```\n{tb[-1000:]}\n```",
                error=error_msg,
            )
        finally:
            sys.stdout = old_stdout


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

    TIMEZONE_OFFSETS = {
        "utc": 0,
        "beijing": 8,
        "tokyo": 9,
        "newyork": -5,
        "london": 0,
    }

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        import calendar
        from datetime import datetime, timedelta, timezone

        config = self.config(context)
        format_type = config.get("format", "%Y-%m-%d %H:%M:%S")
        timezone_name = config.get("timezone", "utc")

        if format_type == "custom":
            format_string = config.get("customFormat", "%Y-%m-%d %H:%M:%S")
            if not format_string:
                format_string = "%Y-%m-%d %H:%M:%S"
        else:
            format_string = format_type

        offset_hours = self.TIMEZONE_OFFSETS.get(timezone_name, 0)
        tz = timezone(timedelta(hours=offset_hours))
        now = datetime.now(tz)

        try:
            datetime_string = now.strftime(format_string)
        except Exception:
            datetime_string = now.strftime("%Y-%m-%d %H:%M:%S")

        timestamp = int(calendar.timegm(now.utctimetuple()))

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

        headers_raw = config.get("headers", "")
        headers = {}
        if headers_raw:
            try:
                headers = json.loads(headers_raw) if isinstance(headers_raw, str) else headers_raw
            except (json.JSONDecodeError, TypeError):
                pass

        body = config.get("body", "")
        if body:
            body = render_template(str(body), context.user_input, context.step_outputs, context.variables)
            try:
                body = json.loads(body)
            except (json.JSONDecodeError, TypeError):
                pass

        timeout_seconds = float(config.get("timeout", 30))

        try:
            async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True) as client:
                request_kwargs = {"method": method, "url": url, "headers": headers}
                if method in ("POST", "PUT", "PATCH") and body is not None:
                    request_kwargs["json"] = body if isinstance(body, (dict, list)) else None
                    if not isinstance(body, (dict, list)):
                        request_kwargs["content"] = str(body)
                        del request_kwargs["json"]
                        headers.setdefault("Content-Type", "text/plain")

                response = await client.request(**request_kwargs)
                response_text = response.text
                try:
                    response_data = response.json()
                    response_body = json.dumps(response_data, ensure_ascii=False, indent=2)
                except (json.JSONDecodeError, ValueError):
                    response_body = response_text

                output = (
                    f"## {context.node['title']}\n"
                    f"**{method}** `{url}`\n\n"
                    f"**状态码**: {response.status_code}\n\n"
                    f"**响应体**:\n```\n{response_body[:2000]}\n```"
                )

                context.variables[f"{context.node['id']}_status"] = response.status_code
                context.variables[f"{context.node['id']}_response"] = response_body[:5000]

                return NodeExecutionResult(
                    output=output,
                    outputs={
                        "statusCode": response.status_code,
                        "headers": dict(response.headers),
                        "body": response_data if isinstance(response_data, (dict, list)) else response_text[:5000],
                    },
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
            from app.core.rag.entities.retrieval_config import RetrievalConfig, RetrievalMethod
            from app.core.rag.retrieval.retrieval_service import RetrievalService
            from app.core.rag.embedding.openai_embedding import OpenAIEmbedding
            from app.core.rag.vector_store.pgvector_store import PgVectorStore
            from app.core.rag.keyword.pg_keyword import PgKeywordStore
            from app.config import settings

            # 构建 RAG 组件
            embedding = OpenAIEmbedding(
                base_url=getattr(settings, "model_base_url", "https://api.openai.com/v1"),
                api_key=getattr(settings, "model_api_key", ""),
                model="text-embedding-3-small",
            )
            vector_store = PgVectorStore(collection_name=kb_id, dimension=1536)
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
