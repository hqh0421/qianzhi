"""Mock Server backend for Agent Harness."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from pydantic import BaseModel, Field, create_model

from app.core.agent.harness.backends.protocol import BackendProtocol
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult
from app.libs.logging import get_logger

logger = get_logger("agent.harness.backends.mock")

_PARAM_PATTERN = re.compile(r"\{(\w+)\}")


@dataclass
class MockRouteParam:
    name: str
    type: str = "string"
    default: Any = None
    optional: bool = True
    location: str = "query"  # query | body | path


@dataclass
class MockRoute:
    name: str
    method: str
    path: str
    description: str = ""
    params: list[MockRouteParam] = field(default_factory=list)
    write: bool = False

    @property
    def tool_category(self) -> str:
        return "mock"


class MockBackend(BackendProtocol):
    """把 mock-server 路由转换为 Agent 工具。"""

    def __init__(
        self,
        scenario: str,
        base_url: str = "http://mock-server:4100",
        routes: list[dict[str, Any]] | None = None,
        reset_path: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.scenario = scenario
        self.base_url = base_url.rstrip("/")
        self.explicit_routes = routes or []
        self.reset_path = reset_path
        self.timeout = timeout
        self._tools: list[AgentToolDefinition] | None = None

    def list_tools(self) -> list[AgentToolDefinition]:
        if self._tools is not None:
            return self._tools
        discovered = self._discover_routes()
        route_map = {r.name: r for r in discovered}
        for raw in self.explicit_routes:
            route = _parse_route(raw)
            route_map[route.name] = route
        self._tools = [_build_tool_definition(self, route) for route in route_map.values()]
        return self._tools

    def reset(self) -> None:
        if not self.reset_path:
            logger.info("MockBackend reset skipped: no reset_path configured")
            return
        url = f"{self.base_url}{self.reset_path}"
        try:
            response = httpx.post(
                url,
                headers={"X-Mock-Scenario": self.scenario},
                timeout=self.timeout,
            )
            response.raise_for_status()
            logger.info(
                "MockBackend reset ok: scenario=%s url=%s status=%s",
                self.scenario,
                url,
                response.status_code,
            )
        except Exception as exc:
            logger.warning(
                "MockBackend reset failed: scenario=%s url=%s error=%s",
                self.scenario,
                url,
                exc,
            )

    async def execute_tool(
        self,
        tool_name: str,
        params: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        tools = {tool.name: tool for tool in self.list_tools()}
        tool = tools.get(tool_name)
        if not tool or not tool.params or "route" not in tool.params:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"Mock 工具 {tool_name} 不存在或缺少路由元数据",
                errors=["missing route metadata"],
            ).to_dict()
        route = _route_from_dict(tool.params["route"])
        return await self._execute_route(route, params)

    def _discover_routes(self) -> list[MockRoute]:
        url = f"{self.base_url}/_mock/scenarios/{self.scenario}/routes"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.get(url)
            response.raise_for_status()
            data = response.json()
            routes = data.get("routes", [])
            result: list[MockRoute] = []
            for raw in routes:
                name = raw.get("name") or _derive_tool_name(
                    raw.get("method", ""), raw.get("path", "")
                )
                result.append(
                    MockRoute(
                        name=name,
                        method=raw.get("method", "GET"),
                        path=raw.get("path", ""),
                        description=raw.get("description", ""),
                    )
                )
            logger.info(
                "MockBackend discovered %d routes for scenario %s",
                len(result),
                self.scenario,
            )
            return result
        except Exception as exc:
            logger.warning("MockBackend route discovery failed: %s", exc)
            return []

    async def _execute_route(
        self, route: MockRoute, params: dict[str, Any]
    ) -> dict[str, Any]:
        url = f"{self.base_url}{route.path}"
        query_params: dict[str, Any] = {}
        body_params: dict[str, Any] = {}
        for param in route.params:
            value = params.get(param.name, param.default)
            if value is None:
                continue
            if param.location == "path":
                url = url.replace(f"{{{param.name}}}", str(value))
            elif param.location == "query":
                query_params[param.name] = value
            else:
                body_params[param.name] = value

        headers = {"X-Mock-Scenario": self.scenario}
        method = route.method.upper()
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout, follow_redirects=True
            ) as client:
                if method == "GET":
                    response = await client.get(
                        url, headers=headers, params=query_params
                    )
                else:
                    response = await client.request(
                        method,
                        url,
                        headers=headers,
                        params=query_params,
                        json=body_params,
                    )
            response_text = response.text
            try:
                response_data = response.json()
            except (json.JSONDecodeError, ValueError):
                response_data = response_text
            ok = response.status_code < 400
            summary = f"{method} {route.path} -> HTTP {response.status_code}"
            result = AgentToolExecutionResult(
                ok=ok,
                summary=summary,
                data={
                    "status": response.status_code,
                    "headers": dict(response.headers),
                    "output": response_data,
                },
                errors=[] if ok else [response_text[:500] or summary],
            )
            return result.to_dict()
        except Exception as exc:
            return AgentToolExecutionResult(
                ok=False,
                summary=f"Mock 工具执行失败: {route.name}",
                errors=[str(exc)[:500]],
            ).to_dict()


def _derive_tool_name(method: str, path: str) -> str:
    parts = [p for p in path.strip("/").split("/") if p and not p.startswith("{")]
    prefix = method.lower()
    return f"{prefix}_" + "_".join(parts) if parts else f"{prefix}_mock"


def _parse_route(raw: dict[str, Any]) -> MockRoute:
    method = str(raw.get("method", "GET")).upper()
    path = raw.get("path", "")
    name = raw.get("name") or _derive_tool_name(method, path)
    description = raw.get("description", "")
    params: list[MockRouteParam] = []
    for match in _PARAM_PATTERN.finditer(path):
        params.append(MockRouteParam(name=match.group(1), location="path", optional=False))
    req = raw.get("request") or {}
    for pname, pdef in req.get("query", {}).items():
        params.append(_parse_param(pname, pdef, "query"))
    for pname, pdef in req.get("body", {}).items():
        params.append(_parse_param(pname, pdef, "body"))
    write = method in {"POST", "PUT", "PATCH", "DELETE"}
    return MockRoute(
        name=name,
        method=method,
        path=path,
        description=description,
        params=params,
        write=write,
    )


def _parse_param(name: str, pdef: dict[str, Any] | str, location: str) -> MockRouteParam:
    if isinstance(pdef, dict):
        return MockRouteParam(
            name=name,
            type=pdef.get("type", "string"),
            default=pdef.get("default"),
            optional=pdef.get("optional", True),
            location=location,
        )
    return MockRouteParam(name=name, type="string", default=None, optional=True, location=location)


def _build_tool_definition(backend: MockBackend, route: MockRoute) -> AgentToolDefinition:
    fields: dict[str, Any] = {}
    for param in route.params:
        field_default = param.default if param.default is not None else None
        annotation = _type_annotation(param.type)
        fields[param.name] = (
            annotation,
            Field(default=field_default, description=f"{param.location} parameter"),
        )
    if not fields:
        fields["placeholder"] = (str | None, Field(default=None, description="no parameters"))
    input_model = create_model(
        f"{_to_camel(route.name)}Input",
        __base__=BaseModel,
        **fields,
    )
    input_model.model_config = {"extra": "ignore", "populate_by_name": True}

    async def executor(payload: dict[str, Any], session: Any) -> AgentToolExecutionResult:
        result_dict = await backend.execute_tool(route.name, payload)
        return AgentToolExecutionResult(
            ok=result_dict.get("ok", False),
            summary=result_dict.get("summary", ""),
            data=result_dict.get("data"),
            workflow_diff=result_dict.get("workflowDiff"),
            errors=result_dict.get("errors"),
        )

    return AgentToolDefinition(
        name=route.name,
        title=route.name.replace("_", " ").title(),
        description=route.description or f"{route.method} {route.path}",
        category=route.tool_category,
        input_model=input_model,
        executor=executor,
        params={"route": _route_to_dict(route)},
        defer_loading=False,
    )


def _type_annotation(type_name: str) -> type:
    mapping = {
        "string": str,
        "number": float,
        "boolean": bool,
        "array": list,
    }
    return mapping.get(type_name, str)


def _to_camel(snake: str) -> str:
    parts = snake.split("_")
    return "".join(p.capitalize() for p in parts)


def _route_to_dict(route: MockRoute) -> dict[str, Any]:
    return {
        "name": route.name,
        "method": route.method,
        "path": route.path,
        "description": route.description,
        "params": [
            {
                "name": p.name,
                "type": p.type,
                "default": p.default,
                "optional": p.optional,
                "location": p.location,
            }
            for p in route.params
        ],
        "write": route.write,
    }


def _route_from_dict(data: dict[str, Any]) -> MockRoute:
    return MockRoute(
        name=data["name"],
        method=data["method"],
        path=data["path"],
        description=data.get("description", ""),
        params=[MockRouteParam(**p) for p in data.get("params", [])],
        write=data.get("write", False),
    )
