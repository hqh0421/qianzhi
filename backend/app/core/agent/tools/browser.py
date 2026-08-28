"""Browser-use backed tools for JavaScript-rendered pages.

The browser-use action registry changes between releases.  URLs are therefore
opened through ``BrowserSession.navigate_to`` instead of injecting the legacy
``go_to_url`` initial action into an agent run.
"""

from __future__ import annotations

import base64
import os
import shlex
import shutil
from pathlib import Path
from typing import Any

from pydantic import Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.schemas.model import BaseSchema


class BrowserUseRunTaskInput(BaseSchema):
    task: str = Field(description="自然语言描述的浏览器任务")
    url: str | None = Field(default=None, description="起始 URL（可选）")
    model: str | None = Field(default=None, description="LLM 模型，留空使用当前工作区默认模型")
    max_steps: int = Field(default=10, alias="maxSteps", ge=1, le=50, description="最大执行步数")
    headless: bool = Field(default=True, description="是否使用无头浏览器")


class BrowserUseExtractInput(BaseSchema):
    url: str = Field(description="要提取内容的网页 URL")
    instruction: str = Field(default="提取页面主要内容", description="提取指令")
    model: str | None = Field(default=None, description="LLM 模型，留空使用当前工作区默认模型")


class BrowserUseScreenshotInput(BaseSchema):
    url: str = Field(description="要截图的网页 URL")
    full_page: bool = Field(default=True, alias="fullPage", description="是否截取全页")


def _resolve_browser_executable() -> str | None:
    configured = os.environ.get("BROWSER_USE_EXECUTABLE_PATH", "").strip()
    if configured and os.path.isfile(configured):
        return configured
    for name in (
        "chromium",
        "chromium-browser",
        "google-chrome",
        "google-chrome-stable",
        "chrome",
        "msedge",
    ):
        resolved = shutil.which(name)
        if resolved:
            return resolved
    if os.name == "nt":
        candidates: list[Path] = []
        for base_name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(base_name, "").strip()
            if not base:
                continue
            root = Path(base)
            candidates.extend(
                [
                    root / "Google/Chrome/Application/chrome.exe",
                    root / "Microsoft/Edge/Application/msedge.exe",
                ]
            )
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
    return None


def _resolve_browser_proxy() -> dict[str, str] | None:
    server = (
        os.environ.get("BROWSER_PROXY_SERVER", "").strip()
        or os.environ.get("BROWSER_USE_PROXY_SERVER", "").strip()
    )
    if not server:
        return None
    proxy = {"server": server}
    optional_fields = {
        "bypass": "BROWSER_PROXY_BYPASS",
        "username": "BROWSER_PROXY_USERNAME",
        "password": "BROWSER_PROXY_PASSWORD",
    }
    for field, env_name in optional_fields.items():
        value = os.environ.get(env_name, "").strip()
        if value:
            proxy[field] = value
    return proxy


def _browser_launch_args(*, compatibility_mode: bool = False) -> list[str]:
    args: list[str] = []
    if _resolve_browser_proxy() is None:
        # Chrome inherits the Windows system proxy unless explicitly disabled.
        # Backend HTTP tools use direct connections by default, so keep browser
        # traffic consistent and require an explicit browser proxy setting.
        args.append("--no-proxy-server")
    if os.name != "nt":
        args.extend(["--no-sandbox", "--disable-dev-shm-usage"])
    if compatibility_mode:
        args.extend(["--disable-quic", "--disable-http2"])
    extra_args = os.environ.get("BROWSER_EXTRA_ARGS", "").strip()
    if extra_args:
        args.extend(shlex.split(extra_args, posix=os.name != "nt"))
    return list(dict.fromkeys(args))


async def _create_llm(model: str | None, session: Any | None) -> tuple[Any, str]:
    """Build a browser-use LLM from the request's configured workspace model."""
    configured_model: Any | None = None
    if session is not None:
        try:
            from app.api.v1.identity import current_workspace_id
            from app.services.model_service import ModelConfigService

            configured_model = await ModelConfigService(session).get_config(current_workspace_id())
        except Exception:
            configured_model = None

    selected_model = (model or getattr(configured_model, "model", "") or "gpt-4o").strip()
    provider_id = str(getattr(configured_model, "provider_id", "") or "").lower()
    api_key = str(getattr(configured_model, "api_key", "") or "")
    base_url = str(getattr(configured_model, "base_url", "") or "")

    model_key = selected_model.lower()
    if "claude" in model_key or provider_id in {"anthropic", "claude"}:
        from browser_use.llm.anthropic.chat import ChatAnthropic

        api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            raise RuntimeError("浏览器工具缺少 Anthropic API Key，请先在模型设置中配置默认模型。")
        return ChatAnthropic(model=selected_model, api_key=api_key), selected_model
    if "gemini" in model_key or provider_id in {"google", "gemini"}:
        from browser_use.llm.google.chat import ChatGoogle

        api_key = api_key or os.environ.get("GOOGLE_API_KEY", "")
        if not api_key:
            raise RuntimeError("浏览器工具缺少 Google API Key，请先在模型设置中配置默认模型。")
        return ChatGoogle(model=selected_model, api_key=api_key), selected_model

    from browser_use.llm.openai.chat import ChatOpenAI

    api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise RuntimeError("浏览器工具缺少默认模型 API Key，请先在模型设置中配置默认模型。")
    return (
        ChatOpenAI(
            model=selected_model,
            base_url=base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            api_key=api_key,
        ),
        selected_model,
    )


async def _open_browser(
    url: str | None,
    *,
    headless: bool,
    allowed_domains: list[str] | None = None,
):
    from browser_use.browser import BrowserSession
    from browser_use.browser.profile import ProxySettings

    browser_kwargs: dict[str, Any] = {
        "headless": headless,
        "chromium_sandbox": False,
        "enable_default_extensions": False,
        "args": _browser_launch_args(),
    }
    executable = _resolve_browser_executable()
    if executable:
        browser_kwargs["executable_path"] = executable
    proxy = _resolve_browser_proxy()
    if proxy:
        browser_kwargs["proxy"] = ProxySettings(**proxy)
    if allowed_domains:
        browser_kwargs["allowed_domains"] = allowed_domains
    browser = BrowserSession(**browser_kwargs)
    await browser.start()
    if url:
        # This bypasses browser-use's version-sensitive ``go_to_url`` action.
        await browser.navigate_to(url)
    return browser


def _history_errors(history: Any) -> list[str]:
    errors = getattr(history, "errors", None)
    try:
        value = errors() if callable(errors) else errors
    except Exception:
        return []
    return [str(error) for error in value or [] if error]


async def _run_browser_task(
    *,
    task: str,
    url: str | None,
    model: str | None,
    max_steps: int,
    headless: bool,
    session: Any | None,
    allowed_domains: list[str] | None = None,
) -> tuple[Any, list[str], str]:
    from browser_use import Agent

    llm, selected_model = await _create_llm(model, session)
    browser = await _open_browser(url, headless=headless, allowed_domains=allowed_domains)
    try:
        task_prefix = f"当前浏览器已打开 {url}。" if url else ""
        agent = Agent(task=f"{task_prefix}{task}", llm=llm, browser=browser)
        history = await agent.run(max_steps=max_steps)
        return history, _history_errors(history), selected_model
    finally:
        await browser.close()


async def _browser_use_run_task(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    task = str(payload.get("task") or "").strip()
    if not task:
        return AgentToolExecutionResult(ok=False, summary="未提供任务描述", errors=["task 参数不能为空"])

    try:
        history, errors, model = await _run_browser_task(
            task=task,
            url=str(payload.get("url") or "").strip() or None,
            model=payload.get("model"),
            max_steps=int(payload.get("max_steps") or 10),
            headless=bool(payload.get("headless", True)),
            session=session,
            allowed_domains=list(payload.get("allowed_domains") or []) or None,
        )
        result = history.final_result()
        return AgentToolExecutionResult(
            ok=result is not None and not errors,
            summary=f"浏览器任务已执行：{task[:100]}",
            data={
                "result": result,
                "errors": errors,
                "task": task,
                "model": model,
                "maxSteps": int(payload.get("max_steps") or 10),
                "steps": len(getattr(history, "history", []) or []),
            },
            errors=errors or None,
        )
    except ImportError as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary="browser-use 库未安装或依赖缺失",
            errors=[str(exc)],
        )
    except Exception as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"浏览器任务执行失败：{str(exc)[:200]}",
            errors=[str(exc)],
        )


async def _browser_use_extract(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    url = str(payload.get("url") or "").strip()
    if not url:
        return AgentToolExecutionResult(ok=False, summary="未提供 URL", errors=["url 参数不能为空"])

    instruction = str(payload.get("instruction") or "提取页面主要内容").strip()
    task = f"{instruction}。仅返回页面中实际可见的内容，不要执行提交、登录或其他会改变外部状态的操作。"
    try:
        history, errors, model = await _run_browser_task(
            task=task,
            url=url,
            model=payload.get("model"),
            max_steps=5,
            headless=True,
            session=session,
        )
        result = history.final_result()
        return AgentToolExecutionResult(
            ok=result is not None and not errors,
            summary=f"已提取网页内容：{url}",
            data={"url": url, "result": result, "errors": errors, "model": model},
            errors=errors or None,
        )
    except ImportError as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary="browser-use 库未安装或依赖缺失",
            errors=[str(exc)],
        )
    except Exception as exc:
        return AgentToolExecutionResult(ok=False, summary=f"网页提取失败：{str(exc)[:200]}", errors=[str(exc)])


async def _browser_use_screenshot(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    del session
    url = str(payload.get("url") or "").strip()
    if not url:
        return AgentToolExecutionResult(ok=False, summary="未提供 URL", errors=["url 参数不能为空"])

    try:
        browser = await _open_browser(url, headless=True)
        try:
            image = await browser.take_screenshot(full_page=bool(payload.get("full_page", True)))
        finally:
            await browser.close()
        return AgentToolExecutionResult(
            ok=True,
            summary=f"已截取网页截图：{url}",
            data={
                "url": url,
                "fullPage": bool(payload.get("full_page", True)),
                "imageBase64": base64.b64encode(image).decode("ascii"),
            },
        )
    except ImportError as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary="browser-use 库未安装或依赖缺失",
            errors=[str(exc)],
        )
    except Exception as exc:
        return AgentToolExecutionResult(ok=False, summary=f"截图失败：{str(exc)[:200]}", errors=[str(exc)])


def register_browser_tools(registry: AgentToolRegistry) -> None:
    registry.register(
        AgentToolDefinition(
            name="browser_use_run_task",
            title="执行浏览器任务",
            description="使用 Browser Use 执行 JavaScript 网页浏览和操作；起始 URL 会在任务执行前直接打开。",
            category="browser",
            input_model=BrowserUseRunTaskInput,
            executor=_browser_use_run_task,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="browser_use_extract",
            title="提取动态网页内容",
            description="渲染并提取 JavaScript 动态网页的可见内容。",
            category="browser",
            input_model=BrowserUseExtractInput,
            executor=_browser_use_extract,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="browser_use_screenshot",
            title="网页截图",
            description="渲染指定网页并返回截图。",
            category="browser",
            input_model=BrowserUseScreenshotInput,
            executor=_browser_use_screenshot,
        )
    )
