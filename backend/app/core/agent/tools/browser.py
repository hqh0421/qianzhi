"""Browser Use tool for agent workflow.

使用开源 Browser Use 库（MIT 许可证）实现浏览器自动化。
GitHub: https://github.com/browser-use/browser-use
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.schemas.model import BaseSchema


class BrowserUseRunTaskInput(BaseSchema):
    task: str = Field(description="自然语言描述的浏览器任务")
    url: str | None = Field(default=None, description="起始 URL（可选）")
    model: str = Field(default="gpt-4o", description="LLM 模型（默认 gpt-4o）")
    max_steps: int = Field(default=10, alias="maxSteps", description="最大执行步数")
    headless: bool = Field(default=True, description="是否使用无头浏览器")


class BrowserUseExtractInput(BaseSchema):
    url: str = Field(description="要提取内容的网页 URL")
    instruction: str = Field(default="提取页面主要内容", description="提取指令")
    model: str = Field(default="gpt-4o", description="LLM 模型")


class BrowserUseScreenshotInput(BaseSchema):
    url: str = Field(description="要截图的网页 URL")
    full_page: bool = Field(default=True, alias="fullPage", description="是否截取全页")


async def _browser_use_run_task(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    """使用 Browser Use 执行浏览器自动化任务。

    直接使用开源 browser-use 库，无需 API Key。
    """
    task = payload.get("task", "")
    url = payload.get("url")
    model = payload.get("model", "gpt-4o")
    max_steps = payload.get("max_steps", 10)
    headless = payload.get("headless", True)

    if not task:
        return AgentToolExecutionResult(
            ok=False,
            summary="未提供任务描述",
            errors=["task 参数不能为空"],
        )

    try:
        from browser_use import Agent
        from browser_use.browser import BrowserSession

        browser = BrowserSession()

        llm = _create_llm(model)

        agent_kwargs: dict[str, Any] = {
            "task": task,
            "llm": llm,
            "browser": browser,
            "max_steps": max_steps,
        }

        if url:
            agent_kwargs["initial_actions"] = [{"go_to_url": {"url": url}}]

        agent = Agent(**agent_kwargs)
        history = await agent.run()

        result = history.final_result()
        errors = history.errors()

        success = result is not None and len(errors) == 0

        await browser.close()

        return AgentToolExecutionResult(
            ok=success,
            summary=f"浏览器任务已执行：{task[:100]}",
            data={
                "result": result,
                "errors": errors,
                "task": task,
                "model": model,
                "maxSteps": max_steps,
                "steps": len(history.history) if hasattr(history, "history") else 0,
            },
        )
    except ImportError as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary="browser-use 库未安装或依赖缺失",
            errors=[f"请安装依赖: pip install browser-use && {str(exc)}"],
        )
    except Exception as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"浏览器任务执行失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )


async def _browser_use_extract(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    """使用 Browser Use 提取网页内容。"""
    url = payload.get("url", "")
    instruction = payload.get("instruction", "提取页面主要内容")
    model = payload.get("model", "gpt-4o")

    if not url:
        return AgentToolExecutionResult(
            ok=False,
            summary="未提供 URL",
            errors=["url 参数不能为空"],
        )

    try:
        from browser_use import Agent
        from browser_use.browser import BrowserSession

        browser = BrowserSession()
        llm = _create_llm(model)

        task = f"访问 {url}，然后{instruction}"

        agent = Agent(
            task=task,
            llm=llm,
            browser=browser,
            max_steps=5,
        )

        history = await agent.run()
        result = history.final_result()
        errors = history.errors()

        await browser.close()

        return AgentToolExecutionResult(
            ok=result is not None,
            summary=f"已提取网页内容: {url}",
            data={
                "url": url,
                "result": result,
                "errors": errors,
            },
        )
    except ImportError as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary="browser-use 库未安装或依赖缺失",
            errors=[f"请安装依赖: pip install browser-use && {str(exc)}"],
        )
    except Exception as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"网页提取失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )


async def _browser_use_screenshot(payload: dict[str, Any], session: Any | None) -> AgentToolExecutionResult:
    """使用 Browser Use 截取网页截图。"""
    url = payload.get("url", "")
    full_page = payload.get("full_page", True)

    if not url:
        return AgentToolExecutionResult(
            ok=False,
            summary="未提供 URL",
            errors=["url 参数不能为空"],
        )

    try:
        from browser_use import Agent
        from browser_use.browser import BrowserSession

        browser = BrowserSession()
        llm = _create_llm("gpt-4o-mini")

        task = f"访问 {url} 并截取{'全页' if full_page else '当前视口'}截图，保存截图后返回截图路径"

        agent = Agent(
            task=task,
            llm=llm,
            browser=browser,
            max_steps=3,
        )

        history = await agent.run()
        result = history.final_result()

        await browser.close()

        return AgentToolExecutionResult(
            ok=True,
            summary=f"已截取网页截图: {url}",
            data={
                "url": url,
                "result": result,
                "fullPage": full_page,
            },
        )
    except ImportError as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary="browser-use 库未安装或依赖缺失",
            errors=[f"请安装依赖: pip install browser-use && {str(exc)}"],
        )
    except Exception as exc:
        return AgentToolExecutionResult(
            ok=False,
            summary=f"截图失败: {str(exc)[:200]}",
            errors=[str(exc)],
        )


def _create_llm(model: str):
    """根据模型名称创建 LLM 实例。使用 browser-use 自带的 LLM 类。"""
    import os

    model_lower = model.lower()

    if "claude" in model_lower:
        from browser_use.llm.anthropic.chat import ChatAnthropic
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        return ChatAnthropic(model=model, api_key=api_key)
    elif "gemini" in model_lower:
        from browser_use.llm.google.chat import ChatGoogle
        api_key = os.environ.get("GOOGLE_API_KEY", "")
        return ChatGoogle(model=model, api_key=api_key)
    elif "deepseek" in model_lower:
        from browser_use.llm.openai.chat import ChatOpenAI
        api_key = _get_api_key_from_db() or os.environ.get("DEEPSEEK_API_KEY", "")
        base_url = _get_base_url_from_db() or "https://api.deepseek.com/v1"
        return ChatOpenAI(
            model=model,
            base_url=base_url,
            api_key=api_key,
        )
    else:
        from browser_use.llm.openai.chat import ChatOpenAI
        api_key = _get_api_key_from_db() or os.environ.get("OPENAI_API_KEY", "")
        base_url = _get_base_url_from_db() or "https://api.openai.com/v1"
        return ChatOpenAI(
            model=model,
            base_url=base_url,
            api_key=api_key,
        )


def _get_api_key_from_db() -> str:
    """从数据库获取 API Key。"""
    try:
        import asyncio

        from app.db.session_factory import session_factory

        async def _fetch():
            session = session_factory.create_session()
            try:
                from app.api.v1.identity import current_workspace_id
                from app.services.model_service import ModelConfigService
                service = ModelConfigService(session)
                config = await service.get_config(current_workspace_id())
                if config and hasattr(config, "api_key"):
                    return config.api_key
                return ""
            finally:
                await session.close()

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                return ""
            return loop.run_until_complete(_fetch())
        except RuntimeError:
            return asyncio.run(_fetch())
    except Exception:
        return ""


def _get_base_url_from_db() -> str:
    """从数据库获取 Base URL。"""
    try:
        import asyncio

        from app.db.session_factory import session_factory

        async def _fetch():
            session = session_factory.create_session()
            try:
                from app.api.v1.identity import current_workspace_id
                from app.services.model_service import ModelConfigService
                service = ModelConfigService(session)
                config = await service.get_config(current_workspace_id())
                if config and hasattr(config, "base_url"):
                    return config.base_url
                return ""
            finally:
                await session.close()

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                return ""
            return loop.run_until_complete(_fetch())
        except RuntimeError:
            return asyncio.run(_fetch())
    except Exception:
        return ""


def register_browser_tools(registry: AgentToolRegistry) -> None:
    """注册浏览器相关工具到 Agent 工具注册表。"""
    registry.register(
        AgentToolDefinition(
            name="browser_use_run_task",
            title="执行浏览器任务",
            description="使用 Browser Use（开源库）执行自然语言描述的浏览器自动化任务，如网页抓取、表单填写、数据提取等。无需 API Key，直接在本地运行。",
            category="browser",
            input_model=BrowserUseRunTaskInput,
            executor=_browser_use_run_task,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="browser_use_extract",
            title="提取网页内容",
            description="使用 Browser Use 提取指定网页的内容，支持自定义提取指令。",
            category="browser",
            input_model=BrowserUseExtractInput,
            executor=_browser_use_extract,
        )
    )
    registry.register(
        AgentToolDefinition(
            name="browser_use_screenshot",
            title="网页截图",
            description="使用 Browser Use 截取指定网页的截图。",
            category="browser",
            input_model=BrowserUseScreenshotInput,
            executor=_browser_use_screenshot,
        )
    )
