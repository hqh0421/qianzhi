"""Skill Runner 内部 API 数据契约。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SkillRunRequest(BaseModel):
    run_id: str = Field(alias="runId", min_length=1, max_length=64)
    workspace_id: str = Field(alias="workspaceId", min_length=1, max_length=64)
    skill_id: str = Field(alias="skillId", min_length=1, max_length=64)
    skill_name: str = Field(alias="skillName", min_length=1, max_length=128)
    package_sha256: str = Field(alias="packageSha256", pattern=r"^[0-9a-f]{64}$")
    package_base64: str = Field(alias="packageBase64", min_length=1)
    runtime: Literal["python"]
    entrypoint: str = Field(min_length=1, max_length=1000)
    parameters: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=60, alias="timeoutSeconds", ge=1)

    model_config = {"populate_by_name": True}


class SkillRunArtifact(BaseModel):
    path: str
    mime_type: str = Field(alias="mimeType")
    size: int
    sha256: str
    content_base64: str = Field(alias="contentBase64")

    model_config = {"populate_by_name": True}


class SkillRunResponse(BaseModel):
    run_id: str = Field(alias="runId")
    status: Literal["succeeded", "failed"]
    exit_code: int | None = Field(alias="exitCode")
    duration_ms: int = Field(alias="durationMs")
    stdout: str = ""
    stderr: str = ""
    artifacts: list[SkillRunArtifact] = Field(default_factory=list)
    error: str = ""

    model_config = {"populate_by_name": True}

