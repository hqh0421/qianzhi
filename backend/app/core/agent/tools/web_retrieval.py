"""Two-path web retrieval and constrained browser workflow execution."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import tempfile
import uuid
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from typing import Any, Literal
from urllib.parse import urljoin, urlparse

import httpx
from redis.asyncio import Redis
from pydantic import Field, model_validator

from app.config import settings
from app.core.agent.tools.browser import (
    _browser_launch_args,
    _browser_use_extract,
    _browser_use_run_task,
    _resolve_browser_executable,
    _resolve_browser_proxy,
)
from app.core.agent.tools.dynamic_web import (
    _browser_network_discover,
    _close_browser_resources,
    _normalized_origin,
    _redact_url,
    _validate_public_http_url,
    _web_api_fetch,
    _web_site_search,
)
from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.agent.tools.web_fetch import _is_private_host, _web_fetch
from app.core.agent.tools.web_search import _web_search
from app.schemas.model import BaseSchema
from app.services.rpa_worker_service import RpaWorkerError, RpaWorkerService

RouteMode = Literal["auto", "simple", "rpa"]
RetrievalIntent = Literal["auto", "search", "read", "site_search", "interact", "download"]
WorkflowAction = Literal[
    "goto",
    "wait_for",
    "click",
    "fill_search",
    "select",
    "scroll",
    "paginate",
    "extract",
    "download_public_file",
]

_WRITE_ACTION_PATTERN = re.compile(
    r"(提交|确认提交|支付|付款|购买|下单|删除|发布|发送|上传|注册|注销|保存修改|"
    r"\bsubmit\b|\bpay\b|\bpurchase\b|\bdelete\b|\bpublish\b|\bupload\b|\bsign\s*up\b)",
    re.IGNORECASE,
)
_ACCESS_CONTROL_PATTERN = re.compile(
    r"(验证码|人机验证|二次验证|请先登录|需要登录|登录后|无权访问|访问被拒绝|"
    r"\bcaptcha\b|\blog[\s-]?in\b|\bsign[\s-]?in\b|\bunauthorized\b|\bforbidden\b|"
    r"\baccess denied\b)",
    re.IGNORECASE,
)
_TARGET_NETWORK_FAILURE_PATTERN = re.compile(
    r"(ERR_CONNECTION_CLOSED|ERR_CONNECTION_RESET|ERR_CONNECTION_TIMED_OUT|"
    r"ERR_NAME_NOT_RESOLVED|ERR_ADDRESS_UNREACHABLE|ECONNRESET|ETIMEDOUT|"
    r"TLS connection|SSL_connect)",
    re.IGNORECASE,
)
_BLOCKED_DOWNLOAD_SUFFIXES = {
    ".bat",
    ".cmd",
    ".com",
    ".dll",
    ".exe",
    ".jar",
    ".js",
    ".msi",
    ".ps1",
    ".scr",
    ".vbs",
}


def _bounded_env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(maximum, int(os.environ.get(name, str(default)))))
    except ValueError:
        return default


def _rpa_concurrency() -> int:
    return _bounded_env_int("RPA_MAX_CONCURRENCY", 1, 1, 4)


def _rpa_max_download_bytes() -> int:
    return _bounded_env_int("RPA_MAX_DOWNLOAD_BYTES", 10 * 1024 * 1024, 1024, 50 * 1024 * 1024)


_RPA_SEMAPHORE = asyncio.Semaphore(_rpa_concurrency())
_HOSTED_RPA_SESSIONS: dict[str, dict[str, Any]] = {}


def _shared_rpa_sessions_enabled() -> bool:
    return os.environ.get("RPA_SESSION_STORE", "memory").strip().lower() == "redis"


def _rpa_session_key(session_id: str) -> str:
    return f"qianzhi:rpa:session:{session_id}"


def _rpa_session_redis() -> Redis:
    timeout = float(os.environ.get("RPA_SESSION_REDIS_TIMEOUT_SECONDS", "3"))
    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
    )


async def _save_hosted_session(session_id: str, data: dict[str, Any], ttl_seconds: int) -> None:
    _HOSTED_RPA_SESSIONS[session_id] = data
    if not _shared_rpa_sessions_enabled():
        return
    client = _rpa_session_redis()
    try:
        await client.set(_rpa_session_key(session_id), json.dumps(data), ex=ttl_seconds)
        conversation_id = str(data.get("conversationId") or "")
        if conversation_id:
            await client.set(f"qianzhi:rpa:conversation:{conversation_id}", session_id, ex=ttl_seconds)
    except Exception as exc:
        # Redis outage degrades to the process-local cache; Steel remains usable.
        logger.warning("RPA shared session write failed; using process-local fallback: %s", type(exc).__name__)
        return
    finally:
        await client.aclose()


async def _get_hosted_session(session_id: str) -> dict[str, Any] | None:
    local = _HOSTED_RPA_SESSIONS.get(session_id)
    if local:
        return local
    if not _shared_rpa_sessions_enabled():
        return None
    client = _rpa_session_redis()
    try:
        raw = await client.get(_rpa_session_key(session_id))
        if not raw:
            return None
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        ttl = await client.ttl(_rpa_session_key(session_id))
        data["expiresAt"] = monotonic() + max(0, ttl)
        _HOSTED_RPA_SESSIONS[session_id] = data
        return data
    except Exception as exc:
        logger.warning("RPA shared session read failed: %s", type(exc).__name__)
        return None
    finally:
        await client.aclose()


async def _find_conversation_session(conversation_id: str) -> tuple[str, dict[str, Any]] | None:
    if not conversation_id:
        return None
    for session_id, data in _HOSTED_RPA_SESSIONS.items():
        if data.get("conversationId") == conversation_id:
            return session_id, data
    if not _shared_rpa_sessions_enabled():
        return None
    client = _rpa_session_redis()
    try:
        session_id = await client.get(f"qianzhi:rpa:conversation:{conversation_id}")
        if not session_id:
            return None
    except Exception as exc:
        logger.warning("RPA conversation session lookup failed: %s", type(exc).__name__)
        return None
    finally:
        await client.aclose()
    data = await _get_hosted_session(session_id)
    return (session_id, data) if data else None


async def _delete_hosted_session(session_id: str) -> dict[str, Any] | None:
    data = _HOSTED_RPA_SESSIONS.pop(session_id, None)
    if not _shared_rpa_sessions_enabled():
        return data
    client = _rpa_session_redis()
    try:
        if data is None:
            raw = await client.get(_rpa_session_key(session_id))
            if raw:
                parsed = json.loads(raw)
                data = parsed if isinstance(parsed, dict) else None
        await client.delete(_rpa_session_key(session_id))
        conversation_id = str((data or {}).get("conversationId") or "")
        if conversation_id:
            index_key = f"qianzhi:rpa:conversation:{conversation_id}"
            if await client.get(index_key) == session_id:
                await client.delete(index_key)
        return data
    except Exception as exc:
        logger.warning("RPA shared session cleanup failed: %s", type(exc).__name__)
        return data
    finally:
        await client.aclose()


async def _create_hosted_login_session(
    url: str,
    *,
    actor_user_id: str = "anonymous",
    workspace_id: str = "default",
    conversation_id: str = "",
) -> dict[str, str] | None:
    """Create a Steel session; the RPA Worker owns all subsequent CDP actions."""
    steel_url = os.environ.get("STEEL_BROWSER_URL", "").strip().rstrip("/")
    if not steel_url:
        return None

    runner = urlparse(steel_url)
    if runner.scheme not in {"http", "https"} or not runner.hostname:
        raise RuntimeError("STEEL_BROWSER_URL 必须是有效的 HTTP(S) 地址")
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("STEEL_API_KEY", "").strip()
    if api_key:
        headers["steel-api-key"] = api_key
    timeout_ms = _bounded_env_int("STEEL_SESSION_TIMEOUT_MS", 900_000, 60_000, 3_600_000)
    body: dict[str, Any] = {"timeout": timeout_ms, "inactivityTimeout": timeout_ms}
    async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
        created = await client.post(f"{steel_url}/v1/sessions", headers=headers, json=body)
        created.raise_for_status()
        session_data = created.json()
        session_id = str(session_data["id"])
        connect_url = str(session_data.get("websocketUrl") or session_data.get("connectUrl") or "")
        worker_connect_url = os.environ.get("STEEL_WORKER_CDP_URL", "").strip() or connect_url
        live_view_url = str(
            session_data.get("sessionViewerUrl")
            or session_data.get("debugUrl")
            or f"{steel_url}/v1/sessions/{session_id}/player"
        )
        if not connect_url:
            with suppress(httpx.HTTPError):
                await client.post(f"{steel_url}/v1/sessions/{session_id}/release", headers=headers, json={})
            raise RuntimeError("Steel Browser 未返回 CDP 连接地址")
        worker_cdp = urlparse(worker_connect_url)
        if worker_cdp.scheme not in {"http", "https", "ws", "wss"} or not worker_cdp.hostname:
            with suppress(httpx.HTTPError):
                await client.post(f"{steel_url}/v1/sessions/{session_id}/release", headers=headers, json={})
            raise RuntimeError("Steel Worker CDP地址必须是有效的 http/https/ws/wss URL")
        if api_key and "apiKey=" not in connect_url:
            separator = "&" if "?" in connect_url else "?"
            connect_url = f"{connect_url}{separator}apiKey={api_key}"
        if api_key and "apiKey=" not in worker_connect_url:
            separator = "&" if "?" in worker_connect_url else "?"
            worker_connect_url = f"{worker_connect_url}{separator}apiKey={api_key}"

    parsed = urlparse(live_view_url)
    if parsed.scheme != runner.scheme or parsed.netloc != runner.netloc:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as cleanup_client:
            with suppress(httpx.HTTPError):
                await cleanup_client.post(f"{steel_url}/v1/sessions/{session_id}/release", headers=headers, json={})
        raise RuntimeError("Steel Browser 返回了非本 Runner 来源的 Live View URL")
    separator = "&" if parsed.query else "?"
    stored_session = {
        "cdpUrl": worker_connect_url,
        "liveViewUrl": f"{live_view_url}{separator}interactive=true&showControls=true",
        "actorUserId": actor_user_id,
        "workspaceId": workspace_id,
        "conversationId": conversation_id,
        "targetUrl": url,
        "expiresAt": monotonic() + (timeout_ms / 1000),
    }
    await _save_hosted_session(session_id, stored_session, max(60, timeout_ms // 1000))
    return {
        "provider": "steel",
        "sessionId": session_id,
        "liveViewUrl": stored_session["liveViewUrl"],
    }


async def _release_hosted_session(session_id: str) -> None:
    session_data = await _delete_hosted_session(session_id)
    steel_url = os.environ.get("STEEL_BROWSER_URL", "").strip().rstrip("/")
    if not session_data or not steel_url:
        return
    headers: dict[str, str] = {"Content-Type": "application/json"}
    api_key = os.environ.get("STEEL_API_KEY", "").strip()
    if api_key:
        headers["steel-api-key"] = api_key
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        with suppress(httpx.HTTPError):
            response = await client.post(
                f"{steel_url}/v1/sessions/{session_id}/release",
                headers=headers,
                json={},
            )
            response.raise_for_status()


def _worker_commands(url: str, steps: list[dict[str, Any]], *, new_session: bool) -> list[dict[str, Any]]:
    commands: list[dict[str, Any]] = [{"action": "open", "url": url}] if new_session else []
    for step in steps:
        action = str(step.get("action") or "")
        selector = str(step.get("selector") or "")
        if action == "goto":
            commands.append({"action": "open", "url": str(step.get("url") or url)})
        elif action in {"click", "paginate"}:
            for _ in range(int(step.get("repeat") or 1)):
                commands.append({"action": "click", "selector": selector})
        elif action == "fill_search":
            commands.append({"action": "fill", "selector": selector, "value": str(step.get("value") or "")})
        elif action == "select":
            commands.append({"action": "select", "selector": selector, "value": str(step.get("value") or "")})
        elif action == "scroll":
            commands.append({"action": "scroll", "distance": int(step.get("distance") or 800)})
        elif action == "wait_for":
            commands.append({"action": "wait", "ms": int(step.get("wait_ms") or 500)})
        elif action == "extract":
            commands.append({"action": "snapshot"})
        else:
            raise RpaWorkerError(f"RPA Worker暂不支持动作：{action}")
    if not commands or commands[-1].get("action") != "snapshot":
        commands.append({"action": "snapshot"})
    return commands


class BrowserWorkflowStep(BaseSchema):
    action: WorkflowAction = Field(description="受约束浏览器动作")
    selector: str | None = Field(default=None, max_length=500, description="Playwright locator 选择器")
    value: str | None = Field(default=None, max_length=1000, description="搜索词或下拉选项值")
    url: str | None = Field(default=None, max_length=2000, description="goto 动作的同源 URL")
    repeat: int = Field(default=1, ge=1, le=10, description="paginate 重复次数")
    distance: int = Field(default=800, ge=-5000, le=5000, description="scroll 垂直距离")
    wait_ms: int = Field(default=500, alias="waitMs", ge=0, le=5000, description="动作完成后等待毫秒数")
    max_chars: int = Field(default=12000, alias="maxChars", ge=100, le=30000, description="extract 最大字符数")

    @model_validator(mode="after")
    def validate_action_fields(self) -> "BrowserWorkflowStep":
        if self.action == "goto" and not self.url:
            raise ValueError("goto 动作需要 url")
        if (
            self.action
            in {
                "wait_for",
                "click",
                "fill_search",
                "select",
                "paginate",
                "download_public_file",
            }
            and not self.selector
        ):
            raise ValueError(f"{self.action} 动作需要 selector")
        if self.action in {"fill_search", "select"} and self.value is None:
            raise ValueError(f"{self.action} 动作需要 value")
        return self


class BrowserWorkflowRunInput(BaseSchema):
    url: str = Field(description="公开网页的完整 http/https URL")
    steps: list[BrowserWorkflowStep] = Field(min_length=1, max_length=20, description="只读动作列表")
    timeout_seconds: int = Field(default=60, alias="timeoutSeconds", ge=10, le=120, description="总超时秒数")
    action_timeout_seconds: int = Field(
        default=10,
        alias="actionTimeoutSeconds",
        ge=2,
        le=30,
        description="单动作超时秒数",
    )
    capture_trace: bool = Field(
        default=False,
        alias="captureTrace",
        description="是否显式保留 Playwright trace；trace 可能包含页面内容",
    )


class WebRetrieveInput(BaseSchema):
    query: str = Field(default="", max_length=500, description="搜索词、站内关键词或读取目标")
    url: str | None = Field(default=None, max_length=2000, description="可选目标 URL")
    mode: RouteMode = Field(default="auto", description="auto/simple/rpa")
    intent: RetrievalIntent = Field(default="auto", description="auto/search/read/site_search/interact/download")
    steps: list[BrowserWorkflowStep] = Field(
        default_factory=list,
        max_length=20,
        description="复杂 RPA 路径的可选确定性动作；存在时直接进入 B 路径",
    )
    allow_ai_fallback: bool = Field(
        default=True,
        alias="allowAiFallback",
        description="确定性浏览器仍失败时是否允许调用一次 Browser Use",
    )
    max_results: int | None = Field(default=None, alias="maxResults", ge=1, le=20)
    timeout_seconds: int = Field(default=60, alias="timeoutSeconds", ge=10, le=120)
    max_chars: int = Field(default=12000, alias="maxChars", ge=1000, le=30000)

    @model_validator(mode="after")
    def validate_target(self) -> "WebRetrieveInput":
        if not self.query and not self.url:
            raise ValueError("query 和 url 至少提供一个")
        if self.mode == "simple" and self.steps:
            raise ValueError("simple 模式不允许提供 RPA steps")
        return self


class BrowserTaskInput(BaseSchema):
    objective: str = Field(min_length=1, max_length=1000, description="要在网页中完成的只读目标")
    url: str = Field(max_length=2000, description="起始公开网页 URL")
    steps: list[BrowserWorkflowStep] = Field(
        default_factory=list,
        max_length=20,
        description="可选确定性步骤；提供时优先使用 Playwright",
    )
    max_steps: int = Field(default=10, alias="maxSteps", ge=1, le=20, description="AI 浏览器最大步数")
    timeout_seconds: int = Field(default=60, alias="timeoutSeconds", ge=10, le=120)
    browser_session_id: str | None = Field(
        default=None,
        alias="browserSessionId",
        max_length=128,
        description="继续上一次Steel浏览器会话；只能使用工具先前返回的sessionId",
    )


class CancelBrowserTaskInput(BaseSchema):
    browser_session_id: str = Field(
        alias="browserSessionId",
        min_length=1,
        max_length=128,
        description="run_browser_task返回的云端浏览器sessionId",
    )


@dataclass
class _RpaResources:
    playwright: Any
    browser: Any
    context: Any
    page: Any
    blocked_urls: list[str]
    executable: str | None


def _remaining_budget_ms(deadline: float) -> int:
    return max(0, int((deadline - monotonic()) * 1000))


def _route_result(
    *,
    selected_route: Literal["simple", "rpa", "stop"],
    reason_code: str,
    escalated: bool,
    attempt: int,
    deadline: float,
) -> dict[str, Any]:
    return {
        "selectedRoute": selected_route,
        "reasonCode": reason_code,
        "escalated": escalated,
        "attempt": attempt,
        "remainingBudgetMs": _remaining_budget_ms(deadline),
    }


def _decide_initial_route(payload: dict[str, Any], *, deadline: float) -> dict[str, Any]:
    mode = str(payload.get("mode") or "auto")
    intent = str(payload.get("intent") or "auto")
    steps = list(payload.get("steps") or [])
    if mode == "simple":
        return _route_result(
            selected_route="simple",
            reason_code="explicit_simple_mode",
            escalated=False,
            attempt=1,
            deadline=deadline,
        )
    if mode == "rpa":
        return _route_result(
            selected_route="rpa",
            reason_code="explicit_rpa_mode",
            escalated=False,
            attempt=1,
            deadline=deadline,
        )
    if steps or intent in {"interact", "download"}:
        return _route_result(
            selected_route="rpa",
            reason_code="download_interaction_required" if intent == "download" else "interaction_required",
            escalated=False,
            attempt=1,
            deadline=deadline,
        )
    return _route_result(
        selected_route="simple",
        reason_code="simple_public_retrieval",
        escalated=False,
        attempt=1,
        deadline=deadline,
    )


def _simple_escalation_reason(result: AgentToolExecutionResult) -> str | None:
    data = result.data if isinstance(result.data, dict) else {}
    quality = data.get("quality") if isinstance(data.get("quality"), dict) else {}
    if bool(data.get("requiresBrowser")) or bool(quality.get("requiresBrowser")):
        return "javascript_render_required"
    reason = str(quality.get("reason") or "")
    if reason in {"search_adapter_not_found", "ui_state_required"}:
        return reason
    return None


def _recoverable_source_failure(result: AgentToolExecutionResult) -> bool:
    data = result.data if isinstance(result.data, dict) else {}
    return bool(data.get("recoverable")) and data.get("outcome") == "source_skipped"


def _access_control_blocked(result: AgentToolExecutionResult) -> bool:
    data = result.data if isinstance(result.data, dict) else {}
    if data.get("statusCode") in {401, 403}:
        return True
    messages = [result.summary, *(result.errors or [])]
    return bool(_ACCESS_CONTROL_PATTERN.search(" ".join(str(item) for item in messages)))


def _safe_step_arguments(step: dict[str, Any]) -> dict[str, Any]:
    safe = {
        "action": step.get("action"),
        "selector": step.get("selector"),
        "url": _redact_url(str(step.get("url"))) if step.get("url") else None,
        "repeat": step.get("repeat"),
        "distance": step.get("distance"),
        "waitMs": step.get("wait_ms"),
    }
    if step.get("value") is not None:
        safe["value"] = "[REDACTED_INPUT]"
    return {key: value for key, value in safe.items() if value is not None}


def _artifact_directory() -> Path:
    configured = os.environ.get("RPA_ARTIFACT_DIR", "").strip()
    root = Path(configured) if configured else Path(tempfile.gettempdir()) / "qianzhi-rpa-artifacts"
    target = root / uuid.uuid4().hex
    target.mkdir(parents=True, exist_ok=True)
    return target


async def _open_rpa_resources(url: str, *, capture_trace: bool) -> _RpaResources:
    from playwright.async_api import async_playwright

    playwright = browser = context = page = None
    blocked_urls: list[str] = []
    host_safety: dict[str, bool] = {}
    allowed_origin = _normalized_origin(url)
    try:
        playwright = await async_playwright().start()
        launch_kwargs: dict[str, Any] = {
            "headless": True,
            "args": _browser_launch_args(),
        }
        executable = _resolve_browser_executable()
        if executable:
            launch_kwargs["executable_path"] = executable
        proxy = _resolve_browser_proxy()
        if proxy:
            launch_kwargs["proxy"] = proxy
        browser = await playwright.chromium.launch(**launch_kwargs)
        context = await browser.new_context(locale="zh-CN", accept_downloads=True)
        if capture_trace:
            await context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = await context.new_page()

        async def route_request(route: Any, request: Any) -> None:
            parsed = urlparse(request.url)
            if parsed.scheme in {"data", "blob", "about"}:
                await route.continue_()
                return
            if parsed.scheme not in {"http", "https"}:
                if len(blocked_urls) < 20:
                    blocked_urls.append(_redact_url(request.url))
                await route.abort()
                return
            hostname = parsed.hostname or ""
            is_safe = host_safety.get(hostname)
            if is_safe is None:
                is_safe = not _is_private_host(hostname)
                host_safety[hostname] = is_safe
            is_main_navigation = bool(request.is_navigation_request()) and request.frame == page.main_frame
            if not is_safe or (is_main_navigation and _normalized_origin(request.url) != allowed_origin):
                if len(blocked_urls) < 20:
                    blocked_urls.append(_redact_url(request.url))
                await route.abort()
                return
            if request.resource_type in {"media", "font"}:
                await route.abort()
                return
            await route.continue_()

        await page.route("**/*", route_request)
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        return _RpaResources(
            playwright=playwright,
            browser=browser,
            context=context,
            page=page,
            blocked_urls=blocked_urls,
            executable=executable,
        )
    except BaseException:
        await _close_browser_resources(page, context, browser, playwright)
        raise


async def _ensure_same_origin(page: Any, allowed_origin: str) -> None:
    final_url = str(page.url)
    valid, reason = _validate_public_http_url(final_url)
    if not valid:
        raise ValueError(f"页面导航到不允许的地址：{reason}")
    if _normalized_origin(final_url) != allowed_origin:
        raise ValueError("RPA 工作流拒绝跨源导航")


async def _assert_read_only_locator(locator: Any) -> None:
    element_type = str(await locator.get_attribute("type") or "").lower()
    with suppress(Exception):
        visible_text = str(await locator.inner_text(timeout=1500) or "")[:200]
    visible_text = locals().get("visible_text", "")
    if element_type in {"submit", "file"} or _WRITE_ACTION_PATTERN.search(visible_text):
        raise ValueError("RPA 工作流拒绝可能产生写入或不可逆副作用的控件")


async def _close_extra_pages(context: Any, primary_page: Any) -> None:
    for candidate in list(getattr(context, "pages", []) or []):
        if candidate is primary_page:
            continue
        with suppress(BaseException):
            await candidate.close()


async def _save_public_download(download: Any, *, allowed_origin: str) -> dict[str, Any]:
    source_url = str(download.url or "")
    valid, reason = _validate_public_http_url(source_url)
    if not valid:
        raise ValueError(f"下载来源不是公开 URL：{reason}")
    if _normalized_origin(source_url) != allowed_origin:
        raise ValueError("RPA 工作流拒绝保存跨源下载")
    filename = Path(str(download.suggested_filename or "download.bin")).name
    if Path(filename).suffix.lower() in _BLOCKED_DOWNLOAD_SUFFIXES:
        raise ValueError("RPA 工作流拒绝保存可执行或脚本类型下载")
    artifact_dir = _artifact_directory()
    target = artifact_dir / filename
    await download.save_as(str(target))
    size = target.stat().st_size
    if size > _rpa_max_download_bytes():
        with suppress(OSError):
            target.unlink()
        raise ValueError(f"下载文件超过 {_rpa_max_download_bytes()} 字节限制")
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    return {
        "filename": filename,
        "path": str(target),
        "sizeBytes": size,
        "sha256": digest,
        "sourceUrl": _redact_url(source_url),
    }


async def _stop_trace(resources: _RpaResources) -> str:
    trace_target = _artifact_directory() / "trace.zip"
    await resources.context.tracing.stop(path=str(trace_target))
    return str(trace_target)


async def _execute_workflow_step(
    resources: _RpaResources,
    step: dict[str, Any],
    *,
    allowed_origin: str,
    action_timeout_ms: int,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    page = resources.page
    action = str(step["action"])
    selector = str(step.get("selector") or "")
    locator = page.locator(selector).first if selector else None
    payload: dict[str, Any] | None = None

    if action == "goto":
        target_url = urljoin(str(page.url), str(step.get("url") or ""))
        valid, reason = _validate_public_http_url(target_url)
        if not valid or _normalized_origin(target_url) != allowed_origin:
            raise ValueError(reason or "goto 动作只允许同源公开 URL")
        await page.goto(target_url, wait_until="domcontentloaded", timeout=action_timeout_ms)
    elif action == "wait_for":
        await locator.wait_for(state="visible", timeout=action_timeout_ms)
    elif action == "click":
        await _assert_read_only_locator(locator)
        await locator.click(timeout=action_timeout_ms)
    elif action == "fill_search":
        await locator.fill(str(step.get("value") or ""), timeout=action_timeout_ms)
    elif action == "select":
        await locator.select_option(str(step.get("value") or ""), timeout=action_timeout_ms)
    elif action == "scroll":
        await page.mouse.wheel(0, int(step.get("distance") or 800))
    elif action == "paginate":
        await _assert_read_only_locator(locator)
        for _ in range(int(step.get("repeat") or 1)):
            await locator.click(timeout=action_timeout_ms)
            await page.wait_for_timeout(int(step.get("wait_ms") or 0))
            await _ensure_same_origin(page, allowed_origin)
    elif action == "extract":
        text = str(await locator.inner_text(timeout=action_timeout_ms) or "")
        max_chars = int(step.get("max_chars") or 12000)
        payload = {
            "type": "extract",
            "selector": selector,
            "text": text[:max_chars],
            "textChars": min(len(text), max_chars),
            "rawTextChars": len(text),
            "truncated": len(text) > max_chars,
        }
    elif action == "download_public_file":
        await _assert_read_only_locator(locator)
        async with page.expect_download(timeout=action_timeout_ms) as download_info:
            await locator.click(timeout=action_timeout_ms)
        payload = {
            "type": "download",
            **await _save_public_download(await download_info.value, allowed_origin=allowed_origin),
        }
    else:
        raise ValueError(f"不支持的 RPA action：{action}")

    if action not in {"paginate"} and int(step.get("wait_ms") or 0):
        await page.wait_for_timeout(int(step.get("wait_ms") or 0))
    await _close_extra_pages(resources.context, page)
    await _ensure_same_origin(page, allowed_origin)
    return {
        "action": action,
        "status": "completed",
        "url": _redact_url(str(page.url)),
    }, payload


async def _browser_workflow_run(
    payload: dict[str, Any],
    session: Any | None,
) -> AgentToolExecutionResult:
    del session
    url = str(payload.get("url") or "").strip()
    valid, reason = _validate_public_http_url(url)
    if not valid:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"browser_workflow_run 拒绝访问：{reason}",
            errors=[reason],
        )

    steps = list(payload.get("steps") or [])
    timeout_seconds = int(payload.get("timeout_seconds") or 60)
    action_timeout_ms = int(payload.get("action_timeout_seconds") or 10) * 1000
    capture_trace = bool(payload.get("capture_trace"))
    deadline = monotonic() + timeout_seconds
    resources: _RpaResources | None = None
    trace_path: str | None = None
    reports: list[dict[str, Any]] = []
    extracts: list[dict[str, Any]] = []
    downloads: list[dict[str, Any]] = []
    allowed_origin = _normalized_origin(url)
    failure = ""

    try:
        async with asyncio.timeout(timeout_seconds):
            async with _RPA_SEMAPHORE:
                resources = await _open_rpa_resources(url, capture_trace=capture_trace)
                for index, raw_step in enumerate(steps):
                    step = dict(raw_step)
                    started = monotonic()
                    try:
                        report, artifact = await _execute_workflow_step(
                            resources,
                            step,
                            allowed_origin=allowed_origin,
                            action_timeout_ms=min(action_timeout_ms, max(1, _remaining_budget_ms(deadline))),
                        )
                    except Exception as exc:
                        reports.append(
                            {
                                "index": index,
                                "action": step.get("action"),
                                "status": "failed",
                                "durationMs": int((monotonic() - started) * 1000),
                                "error": str(exc)[:500],
                            }
                        )
                        raise
                    report.update(
                        {
                            "index": index,
                            "durationMs": int((monotonic() - started) * 1000),
                        }
                    )
                    reports.append(report)
                    if artifact and artifact.get("type") == "extract":
                        extracts.append(artifact)
                    elif artifact and artifact.get("type") == "download":
                        downloads.append(artifact)

                title = await resources.page.title()
                final_url = str(resources.page.url)
                if capture_trace:
                    trace_path = await _stop_trace(resources)
                return AgentToolExecutionResult(
                    ok=True,
                    summary=f"受约束 RPA 工作流完成 {len(reports)} 个步骤",
                    data={
                        "url": url,
                        "finalUrl": final_url,
                        "title": title,
                        "route": {
                            "selectedRoute": "rpa",
                            "reasonCode": "constrained_workflow_completed",
                        },
                        "steps": reports,
                        "extracts": extracts,
                        "downloads": downloads,
                        "tracePath": trace_path,
                        "blockedUrls": resources.blocked_urls,
                        "browserDiagnostics": {
                            "executable": (
                                os.path.basename(resources.executable) if resources.executable else "playwright-managed"
                            ),
                            "proxyMode": "explicit" if _resolve_browser_proxy() else "direct",
                        },
                        "quality": {
                            "level": "high" if extracts or downloads else "medium",
                            "completedSteps": len(reports),
                            "browserRequired": True,
                        },
                    },
                )
    except TimeoutError:
        failure = "RPA 工作流超过总时间预算"
    except ImportError as exc:
        failure = f"Playwright 未安装或浏览器运行时不可用：{exc}"
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        failure = str(exc)
    finally:
        if resources is not None:
            if capture_trace and trace_path is None:
                with suppress(BaseException):
                    trace_path = await asyncio.shield(_stop_trace(resources))
            await _close_browser_resources(
                resources.page,
                resources.context,
                resources.browser,
                resources.playwright,
            )

    return AgentToolExecutionResult(
        ok=False,
        summary=f"受约束 RPA 工作流失败：{failure[:200]}",
        data={
            "url": url,
            "route": {
                "selectedRoute": "rpa",
                "reasonCode": "workflow_failed",
            },
            "steps": reports,
            "extracts": extracts,
            "downloads": downloads,
            "tracePath": trace_path,
            "blockedUrls": resources.blocked_urls if resources else [],
            "quality": {
                "level": "low",
                "completedSteps": sum(1 for item in reports if item.get("status") == "completed"),
                "browserRequired": True,
            },
        },
        errors=[failure],
    )


def _nested_tool_call(
    name: str,
    arguments: dict[str, Any],
    result: AgentToolExecutionResult,
) -> dict[str, Any]:
    if name == "browser_workflow_run":
        arguments = {
            "url": arguments.get("url"),
            "steps": [_safe_step_arguments(step) for step in list(arguments.get("steps") or [])],
        }
    return {
        "name": name,
        "arguments": arguments,
        "result": result.to_dict(),
    }


def _wrap_retrieval_result(
    *,
    result: AgentToolExecutionResult,
    route: dict[str, Any],
    tool_calls: list[dict[str, Any]],
) -> AgentToolExecutionResult:
    result_data = result.data if isinstance(result.data, dict) else {}
    return AgentToolExecutionResult(
        ok=result.ok,
        summary=f"[{route['selectedRoute'].upper()}] {result.summary}",
        data={
            "route": route,
            "result": result_data,
            "quality": result_data.get("quality") or {"level": "high" if result.ok else "low"},
            "toolCalls": tool_calls,
            "recoverable": _recoverable_source_failure(result),
            "outcome": result_data.get("outcome"),
        },
        errors=result.errors,
    )


async def _run_simple_path(
    payload: dict[str, Any],
    session: Any | None,
) -> tuple[str, dict[str, Any], AgentToolExecutionResult]:
    query = str(payload.get("query") or "").strip()
    url = str(payload.get("url") or "").strip()
    intent = str(payload.get("intent") or "auto")
    max_chars = int(payload.get("max_chars") or 12000)
    # A single unreachable source must not consume most of the research budget.
    # The controlling research agent can move on to another independent URL.
    timeout_seconds = min(15, int(payload.get("timeout_seconds") or 60))

    if not url:
        arguments = {
            "query": query,
            "max_results": payload.get("max_results"),
            "recall_mode": "auto",
        }
        return "web_search", arguments, await _web_search(arguments, session)
    if query and intent in {"auto", "search", "site_search"}:
        arguments = {
            "site_url": url,
            "query": query,
            "search_mode": "title",
            "page_no": 1,
            "page_size": min(20, int(payload.get("max_results") or 10)),
            "timeout_seconds": timeout_seconds,
        }
        return "web_site_search", arguments, await _web_site_search(arguments, session)
    arguments = {
        "url": url,
        "max_chars": max_chars,
        "timeout_seconds": timeout_seconds,
    }
    return "web_fetch", arguments, await _web_fetch(arguments, session)


def _candidate_api_arguments(
    candidate: dict[str, Any],
    *,
    timeout_seconds: int,
    max_chars: int,
) -> dict[str, Any] | None:
    url = str(candidate.get("url") or "")
    method = str(candidate.get("method") or "GET").upper()
    if not candidate.get("sameOrigin") or "[REDACTED]" in url or method not in {"GET", "POST"}:
        return None
    arguments: dict[str, Any] = {
        "url": url,
        "method": method,
        "headers": dict(candidate.get("headers") or {}),
        "timeout_seconds": min(30, timeout_seconds),
        "max_chars": min(50000, max_chars),
    }
    post_data = candidate.get("postData")
    if method == "POST" and isinstance(post_data, dict):
        arguments["json_body"] = post_data
    return arguments


async def _run_complex_path(
    payload: dict[str, Any],
    session: Any | None,
    *,
    reason_code: str,
    escalated: bool,
    deadline: float,
    tool_calls: list[dict[str, Any]],
) -> AgentToolExecutionResult:
    url = str(payload.get("url") or "").strip()
    if not url:
        route = _route_result(
            selected_route="stop",
            reason_code="rpa_requires_url",
            escalated=escalated,
            attempt=2 if escalated else 1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(
            result=AgentToolExecutionResult(ok=False, summary="复杂 RPA 路径需要目标 URL"),
            route=route,
            tool_calls=tool_calls,
        )

    steps = list(payload.get("steps") or [])
    if steps:
        arguments = {
            "url": url,
            "steps": steps,
            "timeout_seconds": max(10, min(120, _remaining_budget_ms(deadline) // 1000)),
            "action_timeout_seconds": 10,
            "capture_trace": False,
        }
        workflow_result = await _browser_workflow_run(arguments, session)
        tool_calls.append(_nested_tool_call("browser_workflow_run", arguments, workflow_result))
        route = _route_result(
            selected_route="rpa",
            reason_code=reason_code,
            escalated=escalated,
            attempt=2 if escalated else 1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(result=workflow_result, route=route, tool_calls=tool_calls)

    discovery_arguments = {
        "url": url,
        "timeout_seconds": min(45, max(5, _remaining_budget_ms(deadline) // 1000)),
        "max_chars": int(payload.get("max_chars") or 12000),
    }
    discovery_result = await _browser_network_discover(discovery_arguments, session)
    tool_calls.append(_nested_tool_call("browser_network_discover", discovery_arguments, discovery_result))
    discovery_data = discovery_result.data if isinstance(discovery_result.data, dict) else {}

    if _access_control_blocked(discovery_result):
        route = _route_result(
            selected_route="stop",
            reason_code="access_control_blocked",
            escalated=escalated,
            attempt=2 if escalated else 1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(result=discovery_result, route=route, tool_calls=tool_calls)

    for candidate in list(discovery_data.get("candidateApis") or [])[:5]:
        if not isinstance(candidate, dict):
            continue
        api_arguments = _candidate_api_arguments(
            candidate,
            timeout_seconds=max(3, _remaining_budget_ms(deadline) // 1000),
            max_chars=int(payload.get("max_chars") or 12000),
        )
        if api_arguments is None:
            continue
        api_result = await _web_api_fetch(api_arguments, session)
        tool_calls.append(_nested_tool_call("web_api_fetch", api_arguments, api_result))
        if api_result.ok:
            route = _route_result(
                selected_route="rpa",
                reason_code=reason_code,
                escalated=escalated,
                attempt=2 if escalated else 1,
                deadline=deadline,
            )
            route["outcomeCode"] = "public_api_discovered"
            return _wrap_retrieval_result(result=api_result, route=route, tool_calls=tool_calls)

    quality = discovery_data.get("quality") if isinstance(discovery_data.get("quality"), dict) else {}
    if discovery_result.ok and quality.get("level") in {"high", "medium"}:
        route = _route_result(
            selected_route="rpa",
            reason_code=reason_code,
            escalated=escalated,
            attempt=2 if escalated else 1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(result=discovery_result, route=route, tool_calls=tool_calls)

    if bool(payload.get("allow_ai_fallback", True)) and _remaining_budget_ms(deadline) > 5000:
        instruction = str(payload.get("query") or "提取页面主要公开内容")
        ai_arguments = {
            "url": url,
            "instruction": instruction,
        }
        ai_result = await _browser_use_extract(ai_arguments, session)
        tool_calls.append(_nested_tool_call("browser_use_extract", ai_arguments, ai_result))
        route = _route_result(
            selected_route="rpa",
            reason_code=reason_code,
            escalated=escalated,
            attempt=2 if escalated else 1,
            deadline=deadline,
        )
        route["outcomeCode"] = "ai_browser_fallback"
        return _wrap_retrieval_result(result=ai_result, route=route, tool_calls=tool_calls)

    route = _route_result(
        selected_route="stop",
        reason_code="complex_path_exhausted",
        escalated=escalated,
        attempt=2 if escalated else 1,
        deadline=deadline,
    )
    return _wrap_retrieval_result(result=discovery_result, route=route, tool_calls=tool_calls)


async def _run_web_retrieve(
    payload: dict[str, Any],
    session: Any | None,
    *,
    deadline: float,
    tool_calls: list[dict[str, Any]],
) -> AgentToolExecutionResult:
    initial_route = _decide_initial_route(payload, deadline=deadline)

    if initial_route["selectedRoute"] == "rpa":
        return await _run_complex_path(
            payload,
            session,
            reason_code=str(initial_route["reasonCode"]),
            escalated=False,
            deadline=deadline,
            tool_calls=tool_calls,
        )

    simple_name, simple_arguments, simple_result = await _run_simple_path(payload, session)
    tool_calls.append(_nested_tool_call(simple_name, simple_arguments, simple_result))
    escalation_reason = _simple_escalation_reason(simple_result)
    if _access_control_blocked(simple_result):
        route = _route_result(
            selected_route="stop",
            reason_code="access_control_blocked",
            escalated=False,
            attempt=1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(result=simple_result, route=route, tool_calls=tool_calls)
    if _recoverable_source_failure(simple_result):
        route = _route_result(
            selected_route="stop",
            reason_code="source_unreachable",
            escalated=False,
            attempt=1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(result=simple_result, route=route, tool_calls=tool_calls)
    if not escalation_reason or str(payload.get("mode") or "auto") == "simple":
        route = _route_result(
            selected_route="simple",
            reason_code="simple_quality_sufficient" if simple_result.ok else "simple_path_failed",
            escalated=False,
            attempt=1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(result=simple_result, route=route, tool_calls=tool_calls)

    return await _run_complex_path(
        payload,
        session,
        reason_code=escalation_reason,
        escalated=True,
        deadline=deadline,
        tool_calls=tool_calls,
    )


async def _web_retrieve(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    timeout_seconds = int(payload.get("timeout_seconds") or 60)
    deadline = monotonic() + timeout_seconds
    tool_calls: list[dict[str, Any]] = []
    try:
        async with asyncio.timeout(timeout_seconds):
            return await _run_web_retrieve(
                payload,
                session,
                deadline=deadline,
                tool_calls=tool_calls,
            )
    except TimeoutError:
        route = _route_result(
            selected_route="stop",
            reason_code="retrieval_budget_exhausted",
            escalated=any(
                call.get("name") in {"browser_network_discover", "browser_workflow_run", "browser_use_extract"}
                for call in tool_calls
            ),
            attempt=2 if len(tool_calls) > 1 else 1,
            deadline=deadline,
        )
        return _wrap_retrieval_result(
            result=AgentToolExecutionResult(
                ok=False,
                summary="联网获取超过总时间预算",
                errors=["Web retrieval total timeout exceeded."],
            ),
            route=route,
            tool_calls=tool_calls,
        )


async def _run_browser_task(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    """Run one read-only browser objective through deterministic or semantic OSS engines."""
    objective = str(payload.get("objective") or "").strip()
    url = str(payload.get("url") or "").strip()
    valid, reason = _validate_public_http_url(url)
    if not valid:
        return AgentToolExecutionResult(ok=False, summary=f"浏览器任务拒绝访问：{reason}", errors=[reason])
    steps = list(payload.get("steps") or [])
    if settings.rpa_worker_enabled and os.environ.get("STEEL_BROWSER_URL", "").strip():
        actor_user_id = str(payload.get("actor_user_id") or "anonymous")
        workspace_id = str(payload.get("workspace_id") or "default")
        conversation_id = str(payload.get("conversation_id") or "")
        browser_session_id = str(payload.get("browser_session_id") or "").strip()
        if not browser_session_id and conversation_id:
            active_session = await _find_conversation_session(conversation_id)
            if active_session:
                browser_session_id = active_session[0]
        new_session = not browser_session_id
        if new_session:
            create_kwargs = {"actor_user_id": actor_user_id, "workspace_id": workspace_id}
            if conversation_id:
                create_kwargs["conversation_id"] = conversation_id
            hosted = await _create_hosted_login_session(url, **create_kwargs)
            if not hosted:
                return AgentToolExecutionResult(ok=False, summary="自托管Steel Browser未配置")
            browser_session_id = hosted["sessionId"]
        session_data = await _get_hosted_session(browser_session_id)
        if session_data and float(session_data.get("expiresAt") or 0) <= monotonic():
            await _release_hosted_session(browser_session_id)
            session_data = None
        if not session_data or (
            session_data.get("actorUserId") != actor_user_id
            or session_data.get("workspaceId") != workspace_id
            or (session_data.get("conversationId") and session_data.get("conversationId") != conversation_id)
        ):
            return AgentToolExecutionResult(
                ok=False,
                summary="浏览器会话不存在、已过期或不属于当前用户",
                data={"status": "failed", "reasonCode": "browser_session_not_available"},
            )
        commands = _worker_commands(url, steps, new_session=new_session)
        run_id = uuid.uuid4().hex
        worker = RpaWorkerService()
        try:
            async with _RPA_SEMAPHORE:
                worker_result = await worker.run(
                    run_id=run_id,
                    workspace_id=re.sub(r"[^A-Za-z0-9_-]", "-", workspace_id)[:128] or "default",
                    user_id=re.sub(r"[^A-Za-z0-9_-]", "-", actor_user_id)[:128] or "anonymous",
                    browser_session_id=browser_session_id,
                    cdp_url=session_data["cdpUrl"],
                    allowed_domains=[urlparse(url).hostname or ""],
                    commands=commands,
                    timeout_seconds=int(payload.get("timeout_seconds") or 60),
                )
        except asyncio.CancelledError:
            with suppress(RpaWorkerError):
                await worker.cancel(run_id)
            await _release_hosted_session(browser_session_id)
            raise
        except RpaWorkerError as exc:
            await _release_hosted_session(browser_session_id)
            return AgentToolExecutionResult(
                ok=False,
                summary="RPA执行服务不可用，浏览器会话已安全回收",
                data={
                    "status": "failed",
                    "reasonCode": "rpa_worker_unavailable",
                    "engine": "agent_browser",
                    "sessionReleased": True,
                },
                errors=[str(exc)],
            )
        output_text = " ".join(
            str(step.get("stdout") or "") + " " + str(step.get("stderr") or "")
            for step in worker_result.get("steps") or []
        )
        public_browser = {
            "provider": "steel",
            "sessionId": browser_session_id,
            "liveViewUrl": session_data["liveViewUrl"],
        }
        if _ACCESS_CONTROL_PATTERN.search(output_text):
            return AgentToolExecutionResult(
                ok=True,
                summary="该网站需要用户登录；请在下方安全浏览器中完成登录，完成后告诉我继续",
                data={
                    "status": "waiting_login",
                    "reasonCode": "user_login_required",
                    "requiresUserAction": True,
                    "userAction": "login_in_hosted_browser",
                    "targetOrigin": _normalized_origin(url),
                    "objective": objective,
                    "readOnly": True,
                    "engine": "agent_browser",
                    "browserSessionId": browser_session_id,
                    "hostedBrowser": public_browser,
                    "steps": worker_result.get("steps") or [],
                },
            )
        if worker_result.get("status") != "succeeded":
            await _release_hosted_session(browser_session_id)
            timed_out = any(bool(step.get("timedOut")) for step in worker_result.get("steps") or [])
            target_unreachable = bool(_TARGET_NETWORK_FAILURE_PATTERN.search(output_text))
            return AgentToolExecutionResult(
                ok=False,
                summary=(
                    "云端浏览器执行超时，浏览器会话已回收"
                    if timed_out
                    else (
                        "目标网站当前无法从云端浏览器访问，已跳过该站点并回收浏览器会话"
                        if target_unreachable
                        else "云端浏览器执行失败，浏览器会话已回收"
                    )
                ),
                data={
                    "status": "timed_out" if timed_out else "failed",
                    "reasonCode": (
                        "rpa_worker_timeout"
                        if timed_out
                        else "target_site_unreachable" if target_unreachable else "rpa_worker_failed"
                    ),
                    "engine": "agent_browser",
                    "steps": worker_result.get("steps") or [],
                    "sessionReleased": True,
                },
                errors=[
                    "target site is unreachable from the browser runner"
                    if target_unreachable
                    else "agent-browser command failed"
                ],
            )
        completed = bool(steps and str(steps[-1].get("action") or "") == "extract")
        if completed:
            with suppress(RpaWorkerError):
                await worker.run(
                    run_id=uuid.uuid4().hex,
                    workspace_id=re.sub(r"[^A-Za-z0-9_-]", "-", workspace_id)[:128] or "default",
                    user_id=re.sub(r"[^A-Za-z0-9_-]", "-", actor_user_id)[:128] or "anonymous",
                    browser_session_id=browser_session_id,
                    cdp_url=session_data["cdpUrl"],
                    allowed_domains=[urlparse(url).hostname or ""],
                    commands=[{"action": "close"}],
                    timeout_seconds=10,
                )
            await _release_hosted_session(browser_session_id)
        return AgentToolExecutionResult(
            ok=True,
            summary=(
                "云端浏览器任务已完成，浏览器会话已回收"
                if completed
                else "已观察当前网页；请根据快照继续提供点击、筛选或提取步骤"
            ),
            data={
                "status": "succeeded" if completed else "partial",
                "reasonCode": "agent_browser_completed" if completed else "browser_observation_ready",
                "engine": "agent_browser",
                "objective": objective,
                "url": url,
                "readOnly": True,
                "browserSessionId": None if completed else browser_session_id,
                "hostedBrowser": {} if completed else public_browser,
                "steps": worker_result.get("steps") or [],
                "sessionReleased": completed,
            },
        )

    if steps:
        result = await _browser_workflow_run(
            {
                "url": url,
                "steps": steps,
                "timeout_seconds": int(payload.get("timeout_seconds") or 60),
            },
            session,
        )
        return AgentToolExecutionResult(
            ok=result.ok,
            summary=result.summary,
            data={"status": "succeeded" if result.ok else "failed", "engine": "playwright", "readOnly": True, **(result.data or {})},
            errors=result.errors,
        )

    safe_task = (
        "只执行只读浏览任务。允许点击、筛选、滚动、翻页和提取；"
        "禁止填写敏感信息、提交表单、发送、上传、购买、删除、修改权限或离开起始站点。"
        f"目标：{objective}"
    )
    result = await _browser_use_run_task(
        {
            "task": safe_task,
            "url": url,
            "max_steps": int(payload.get("max_steps") or 10),
            "headless": True,
            "allowed_domains": [urlparse(url).hostname],
        },
        session,
    )
    result_text = " ".join(
        [result.summary, *(result.errors or []), str((result.data or {}).get("result") or "")]
    )
    if not result.ok and _ACCESS_CONTROL_PATTERN.search(result_text):
        hosted_session: dict[str, str] | None = None
        hosted_error = ""
        try:
            hosted_session = await _create_hosted_login_session(url)
        except Exception as exc:
            hosted_error = str(exc)[:300]
        return AgentToolExecutionResult(
            ok=True,
            summary=(
                "该网站需要用户登录；请在下方安全浏览器中完成登录"
                if hosted_session
                else "该网站需要用户登录；已暂停 RPA，当前尚未配置托管浏览器"
            ),
            data={
                "status": "waiting_login",
                "reasonCode": "user_login_required",
                "requiresUserAction": True,
                "userAction": "login_in_hosted_browser",
                "targetOrigin": _normalized_origin(url),
                "objective": objective,
                "readOnly": True,
                "hostedBrowser": hosted_session or {},
                "hostedBrowserError": hosted_error,
            },
        )
    return AgentToolExecutionResult(
        ok=result.ok,
        summary=result.summary,
        data={
            "status": "succeeded" if result.ok else "failed",
            "engine": "browser_use",
            "objective": objective,
            "url": url,
            "readOnly": True,
            **(result.data or {}),
        },
        errors=result.errors,
    )


async def _cancel_browser_task(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    del session
    browser_session_id = str(payload.get("browser_session_id") or "").strip()
    actor_user_id = str(payload.get("actor_user_id") or "anonymous")
    workspace_id = str(payload.get("workspace_id") or "default")
    session_data = await _get_hosted_session(browser_session_id)
    if not session_data or (
        session_data.get("actorUserId") != actor_user_id
        or session_data.get("workspaceId") != workspace_id
    ):
        return AgentToolExecutionResult(
            ok=False,
            summary="浏览器会话不存在、已结束或不属于当前用户",
            data={"status": "failed", "reasonCode": "browser_session_not_available"},
        )
    with suppress(RpaWorkerError):
        await RpaWorkerService().run(
            run_id=uuid.uuid4().hex,
            workspace_id=re.sub(r"[^A-Za-z0-9_-]", "-", workspace_id)[:128] or "default",
            user_id=re.sub(r"[^A-Za-z0-9_-]", "-", actor_user_id)[:128] or "anonymous",
            browser_session_id=browser_session_id,
            cdp_url=session_data["cdpUrl"],
            allowed_domains=[urlparse(session_data["targetUrl"]).hostname or ""],
            commands=[{"action": "close"}],
            timeout_seconds=10,
        )
    await _release_hosted_session(browser_session_id)
    return AgentToolExecutionResult(
        ok=True,
        summary="RPA任务已取消，云端浏览器会话已回收",
        data={
            "status": "cancelled",
            "reasonCode": "user_cancelled",
            "browserSessionId": browser_session_id,
            "sessionReleased": True,
        },
    )


def register_web_retrieval_tools(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="cancel_browser_task",
            title="取消浏览器任务",
            description="取消处于partial或waiting_login状态的RPA任务，并立即回收agent-browser与Steel会话。",
            category="browser",
            input_model=CancelBrowserTaskInput,
            executor=_cancel_browser_task,
            defer_loading=False,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="run_browser_task",
            title="执行只读浏览器任务",
            description=(
                "执行一个受控云端浏览器目标。默认通过agent-browser远程CDP连接自托管Steel；"
                "首次调用返回页面快照和browserSessionId，后续携带该ID与动作步骤继续，最后以extract完成并回收会话。"
                "当前仅允许同站点的读取、点击、筛选、翻页和提取。"
            ),
            category="browser",
            input_model=BrowserTaskInput,
            executor=_run_browser_task,
            defer_loading=False,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="web_retrieve",
            title="双路径联网获取",
            description=(
                "统一执行简单联网 A 与复杂 RPA B。搜索、静态正文和公开接口优先走 A；"
                "仅在明确交互或确定性动态信号下单向升级到 B，并返回路由原因和嵌套工具记录。"
            ),
            category="search",
            input_model=WebRetrieveInput,
            executor=_web_retrieve,
            defer_loading=False,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="browser_workflow_run",
            title="执行受约束 RPA 工作流",
            description=(
                "使用 Playwright 执行同源、只读、动作白名单浏览器步骤；限制步骤、超时、下载、"
                "跨源导航和写操作，并在任何退出路径关闭浏览器资源。"
            ),
            category="browser",
            input_model=BrowserWorkflowRunInput,
            executor=_browser_workflow_run,
        )
    )
