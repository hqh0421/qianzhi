"""Agent APIs."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.agent.runtime import AgentRuntime
from app.core.agent.tool_catalog import build_exposed_tool_catalog
from app.core.agent.tools import create_default_agent_tool_registry
from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.agent import AgentInput
from app.schemas.agent_runtime import AgentRuntimeRunRequest, AgentRuntimeRunResponse
from app.schemas.agent_tool import AgentToolExecuteRequest, AgentToolExecuteResponse, AgentToolListResponse, AgentToolSchema
from app.services import agent_service
from app.services.model_service import ModelConfigService

logger = get_logger("api.agent")
router = APIRouter()


class AgentsWrapper(BaseModel):
    agents: list[dict]


class AgentRunWrapper(BaseModel):
    run: dict


class RunInputBody(BaseModel):
    input: AgentInput


class BatchToolCallItem(BaseModel):
    tool: str
    payload: dict = Field(default_factory=dict)


class BatchToolCallRequest(BaseModel):
    calls: list[BatchToolCallItem]
    stop_on_failure: bool = Field(default=True, alias="stopOnFailure")


class BatchToolCallResponse(BaseModel):
    results: list[AgentToolExecuteResponse]
    all_ok: bool = Field(alias="allOk")
    total: int
    succeeded: int
    failed: int


@router.get("")
async def list_agents():
    agents = agent_service.list_agents()
    logger.info("GET /agents -> %d agents", len(agents))
    return AgentsWrapper(agents=agents)


@router.get("/tools", response_model=AgentToolListResponse)
async def list_agent_tools():
    registry = create_default_agent_tool_registry()
    return AgentToolListResponse(
        tools=[AgentToolSchema.model_validate(tool) for tool in build_exposed_tool_catalog(registry)]
    )


@router.get("/tools/categories")
async def list_tool_categories():
    registry = create_default_agent_tool_registry()
    categories: dict[str, list[dict]] = {}
    for tool in build_exposed_tool_catalog(registry):
        cat = str(tool.get("category") or "other")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(tool)
    return {"categories": categories, "totalCount": sum(len(items) for items in categories.values())}


@router.post("/tools/{tool_name}/invoke", response_model=AgentToolExecuteResponse)
async def invoke_agent_tool(tool_name: str, body: AgentToolExecuteRequest):
    logger.info("POST /agents/tools/%s/invoke", tool_name)
    registry = create_default_agent_tool_registry()
    session = session_factory.create_session()
    try:
        result = await registry.execute(tool_name, body.payload, session=session)
        if result.ok and body.payload.get("dryRun") is not True:
            await session.commit()
        else:
            await session.rollback()
        return AgentToolExecuteResponse(tool=tool_name, **result.to_dict())
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Invoke agent tool failed: %s", tool_name)
        raise
    finally:
        await session.close()


@router.post("/tools/batch", response_model=BatchToolCallResponse)
async def batch_invoke_tools(body: BatchToolCallRequest):
    logger.info("POST /agents/tools/batch: %d calls", len(body.calls))
    registry = create_default_agent_tool_registry()
    session = session_factory.create_session()
    results: list[AgentToolExecuteResponse] = []
    succeeded = 0
    failed = 0
    should_stop = False
    try:
        for i, call in enumerate(body.calls):
            if should_stop:
                results.append(AgentToolExecuteResponse(
                    tool=call.tool,
                    ok=False,
                    summary="已跳过（前序调用失败）",
                    errors=["前序调用失败，已停止执行"],
                ))
                continue
            try:
                result = await registry.execute(call.tool, call.payload, session=session)
                if result.ok:
                    succeeded += 1
                else:
                    failed += 1
                    if body.stop_on_failure:
                        should_stop = True
                results.append(AgentToolExecuteResponse(tool=call.tool, **result.to_dict()))
            except ValueError as exc:
                failed += 1
                results.append(AgentToolExecuteResponse(
                    tool=call.tool,
                    ok=False,
                    summary=f"参数错误: {str(exc)[:100]}",
                    errors=[str(exc)],
                ))
                if body.stop_on_failure:
                    should_stop = True
            except Exception as exc:
                failed += 1
                logger.exception("Batch tool call failed: %s", call.tool)
                results.append(AgentToolExecuteResponse(
                    tool=call.tool,
                    ok=False,
                    summary=f"执行异常: {str(exc)[:100]}",
                    errors=[str(exc)],
                ))
                if body.stop_on_failure:
                    should_stop = True
        all_success = all(r.ok for r in results)
        if all_success and not should_stop:
            await session.commit()
        else:
            await session.rollback()
        return BatchToolCallResponse(
            results=results,
            allOk=all_success,
            total=len(body.calls),
            succeeded=succeeded,
            failed=failed,
        )
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/runtime/run", response_model=AgentRuntimeRunResponse)
async def run_agent_runtime(body: AgentRuntimeRunRequest):
    logger.info("POST /agents/runtime/run messages=%d tools=%d", len(body.messages), len(body.tools))
    config = None
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config()
        runtime = AgentRuntime()
        result = await runtime.run(body, model_config=config, session=session)
        if result.status == "succeeded":
            await session.commit()
        else:
            await session.rollback()
        return result
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        logger.exception("Agent runtime failed")
        raise
    finally:
        await session.close()


@router.get("/{agent_id}")
async def get_agent(agent_id: str):
    logger.info("GET /agents/%s", agent_id)
    agent = agent_service.get_agent(agent_id)
    if not agent:
        logger.warning("Agent %s not found", agent_id)
        return {"error": f"Agent {agent_id} not found"}
    return agent


@router.post("/{agent_id}/run")
async def run_agent(agent_id: str, body: RunInputBody):
    logger.info("POST /agents/%s/run goal=%s", agent_id, body.input.goal[:80])

    config = None
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config()
        await session.commit()
    except Exception as exc:
        await session.rollback()
        logger.warning("Failed to load model config: %s", str(exc)[:100])
    finally:
        await session.close()

    if config:
        logger.info("Model config: provider=%s model=%s", config.provider_id, config.model)
    else:
        logger.info("No model config, using mock")

    result = await agent_service.run_agent(agent_id, body.input, model_config=config)
    logger.info(
        "Agent run done: id=%s status=%s tokens=%d duration=%dms",
        result.get("id"), result.get("status"), result.get("tokens", 0), result.get("durationMs", 0),
    )
    return AgentRunWrapper(run=result)
