"""Skill Runner 内网 HTTP 服务。"""

from __future__ import annotations

import asyncio
import hmac

from fastapi import Depends, FastAPI, Header, HTTPException
from starlette.concurrency import run_in_threadpool

from qianzhi_skill_runner.config import settings
from qianzhi_skill_runner.executor import SkillRunError, execute_skill
from qianzhi_skill_runner.models import SkillRunRequest, SkillRunResponse

app = FastAPI(title="Qianzhi Skill Runner", version="0.1.0", docs_url=None, redoc_url=None)
_run_lock = asyncio.Lock()


def require_internal_token(authorization: str = Header(default="")) -> None:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token or not hmac.compare_digest(token, settings.internal_token):
        raise HTTPException(status_code=401, detail="invalid runner token")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/runs", response_model=SkillRunResponse, dependencies=[Depends(require_internal_token)])
async def run_skill(request: SkillRunRequest) -> SkillRunResponse:
    try:
        async with _run_lock:
            return await run_in_threadpool(execute_skill, request, settings)
    except SkillRunError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
