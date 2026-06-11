"""Agent API：列表、执行。"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.agent import AgentInput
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


@router.get("")
async def list_agents():
    agents = agent_service.list_agents()
    logger.info("GET /agents -> %d agents", len(agents))
    return AgentsWrapper(agents=agents)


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
    except Exception as e:
        await session.rollback()
        logger.warning("Failed to load model config: %s", str(e)[:100])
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
