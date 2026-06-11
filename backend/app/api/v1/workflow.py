"""工作流 API：列表、生成、执行。"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.db.session_factory import session_factory
from app.libs.logging import get_logger
from app.schemas.workflow import (
    WorkflowGenerateRequest,
    WorkflowListResponse,
    WorkflowRunRequest,
)
from app.services import workflow_service
from app.services.model_service import ModelConfigService

logger = get_logger("api.workflow")
router = APIRouter()


class WorkflowGenerateWrapper(BaseModel):
    workflow: dict | None = None


class WorkflowRunWrapper(BaseModel):
    run: dict | None = None


@router.get("", response_model=WorkflowListResponse)
async def list_workflows():
    workflows = workflow_service.list_workflows()
    logger.info("GET /workflows -> %d workflows", len(workflows))
    return WorkflowListResponse(workflows=workflows)


@router.get("/{workflow_id}")
async def get_workflow(workflow_id: str):
    logger.info("GET /workflows/%s", workflow_id)
    workflow = workflow_service.get_workflow(workflow_id)
    if not workflow:
        logger.warning("Workflow %s not found", workflow_id)
        return {"error": f"Workflow {workflow_id} not found"}
    return workflow


async def _load_model_config():
    """尝试从 DB 读取模型配置，失败返回 None。"""
    session = session_factory.create_session()
    try:
        service = ModelConfigService(session)
        config = await service.get_config()
        await session.commit()
        return config
    except Exception as e:
        await session.rollback()
        logger.warning("Failed to load model config: %s", str(e)[:100])
        return None
    finally:
        await session.close()


@router.post("/generate")
async def generate_workflow(body: WorkflowGenerateRequest):
    logger.info("POST /workflows/generate prompt=%s", body.prompt[:100])
    config = await _load_model_config()
    if config:
        logger.info("Model: provider=%s model=%s", config.provider_id, config.model)

    workflow = await workflow_service.generate_workflow(body.prompt, model_config=config)
    logger.info(
        "Workflow generated: id=%s name=%s nodes=%d edges=%d",
        workflow.get("id"), workflow.get("name"),
        len(workflow.get("nodes", [])), len(workflow.get("edges", [])),
    )
    return WorkflowGenerateWrapper(workflow=workflow)


@router.post("/run")
async def run_workflow(body: WorkflowRunRequest):
    logger.info("POST /workflows/run workflowId=%s input=%s", body.workflow_id, body.input[:80])
    config = await _load_model_config()

    result = await workflow_service.run_workflow(body.workflow_id, body.input, model_config=config)
    logger.info(
        "Workflow run done: id=%s status=%s steps=%d tokens=%d duration=%dms",
        result.get("id"), result.get("status"),
        len(result.get("steps", [])), result.get("tokens", 0), result.get("durationMs", 0),
    )
    return WorkflowRunWrapper(run=result)
