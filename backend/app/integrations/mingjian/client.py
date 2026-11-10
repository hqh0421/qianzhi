"""明鉴（MingJian / Opik 2.2.42）REST 对接客户端。

契约基线：`MingJian v1@28099d2 / version.txt 2.2.42`，逐字段核对来源：
`apps/qianzhi-backend/src/main/java/com/comet/opik/api/{Dataset,DatasetItem,DatasetItemBatch,
Experiment,EvaluationJob,EvaluationJobCreateRequest,EvaluationJobMapping,EvaluationJobExecution}.java`
与 `api/resources/v1/priv/{DatasetsResource,EvaluationJobsResource}.java`。

只覆盖 RSI 期一需要的四件事：数据集固化、评测任务下发与查询、连通性探测。
不做通用 Opik SDK 封装——封装得越全，明鉴升级时越难判断"到底哪里坏了"。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Iterable, Sequence
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.integrations.mingjian.errors import (
    MingjianContractError,
    MingjianDisabledError,
    MingjianRejectedError,
    MingjianUnavailableError,
)
from app.libs.outbound_url import OutboundUrlError, validate_outbound_url

logger = logging.getLogger(__name__)

DATASETS_PATH = "/v1/private/datasets"
DATASET_ITEMS_PATH = "/v1/private/datasets/items"
EVALUATION_JOBS_PATH = "/v1/private/evaluation-jobs"

# 我们的任务集用 rubric 型判定，没有真值列，因此不映射 expected_output。
TASK_MAPPING = {"input": "$.userMessage"}

# 明鉴指标注册表里与开放世界研究任务相关的子集（缺失记 N/A，不记 0）。
DEFAULT_METRICS = ("agent_task_completion", "trajectory_accuracy", "latency", "success")

TERMINAL_JOB_STATUSES = frozenset(
    {"succeeded", "partially_succeeded", "failed", "cancelled"}
)


@dataclass(frozen=True)
class DatasetRef:
    dataset_id: str
    name: str
    created: bool


@dataclass(frozen=True)
class EvaluationJobRef:
    job_id: str
    experiment_id: str | None
    status: str
    total: int
    completed: int
    failed: int

    @property
    def is_terminal(self) -> bool:
        return self.status in TERMINAL_JOB_STATUSES


class MingjianClient:
    """明鉴 REST 客户端。所有方法只抛 `Mingjian*` 异常，不泄漏 httpx 异常。"""

    def __init__(
        self,
        base_url: str,
        *,
        workspace: str = "default",
        api_key: str = "",
        project_name: str = "",
        timeout: float = 20.0,
        transport: httpx.AsyncBaseTransport | None = None,
        allow_private_network: bool = True,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._workspace = workspace or "default"
        self._api_key = api_key
        self._project_name = project_name
        self._timeout = timeout
        self._transport = transport
        self._allow_private_network = allow_private_network

    # ── 构造 ────────────────────────────────────────────────────────────
    @classmethod
    def from_settings(cls, **kwargs: Any) -> MingjianClient:
        if not settings.mingjian_eval_enabled:
            raise MingjianDisabledError("未启用明鉴对接（MINGJIAN_EVAL_ENABLED=false）")
        return cls(
            settings.mingjian_api_base_url,
            workspace=settings.mingjian_workspace,
            api_key=settings.mingjian_api_key,
            project_name=settings.mingjian_project_name,
            timeout=settings.mingjian_timeout_seconds,
            allow_private_network=settings.mingjian_allow_private_network,
            **kwargs,
        )

    @property
    def base_url(self) -> str:
        return self._base_url

    # ── 数据集 ──────────────────────────────────────────────────────────
    async def find_dataset(self, name: str) -> DatasetRef | None:
        """按名字查数据集。查不到返回 None（不抛异常）。"""
        params: dict[str, Any] = {"name": name, "size": 1}
        if self._project_name:
            params["project_name"] = self._project_name
        payload = await self._request("GET", DATASETS_PATH, params=params, expect={200})
        content = payload.get("content") if isinstance(payload, dict) else None
        if not isinstance(content, list):
            raise MingjianContractError("数据集查询响应缺少 content 列表")
        for row in content:
            if not isinstance(row, dict):
                continue
            # 明鉴的 name 过滤是模糊/前缀语义时会返回同类名，必须精确比对。
            if str(row.get("name") or "") != name:
                continue
            dataset_id = str(row.get("id") or "")
            if not dataset_id:
                raise MingjianContractError("数据集命中但缺少 id")
            return DatasetRef(dataset_id=dataset_id, name=name, created=False)
        return None

    async def create_dataset(self, name: str, *, description: str = "") -> DatasetRef:
        body: dict[str, Any] = {"name": name}
        if description:
            body["description"] = description[:255]
        if self._project_name:
            body["project_name"] = self._project_name
        try:
            _, headers = await self._request_raw(
                "POST", DATASETS_PATH, json_body=body, expect={201}
            )
        except MingjianRejectedError as exc:
            # 并发建同名数据集：明鉴返回 409 时按"已存在"处理，避免把重复创建当失败。
            if exc.status_code == 409:
                existing = await self.find_dataset(name)
                if existing is not None:
                    return existing
            raise
        location = headers.get("location") or headers.get("Location") or ""
        dataset_id = location.rstrip("/").rsplit("/", 1)[-1] if location else ""
        if not dataset_id:
            existing = await self.find_dataset(name)
            if existing is None:
                raise MingjianContractError("数据集创建成功但未返回 Location/id，且按名字查不到")
            return DatasetRef(dataset_id=existing.dataset_id, name=name, created=True)
        return DatasetRef(dataset_id=dataset_id, name=name, created=True)

    async def ensure_dataset(
        self,
        name: str,
        *,
        items: Sequence[dict[str, Any]] = (),
        description: str = "",
        insert_when_exists: bool = False,
    ) -> DatasetRef:
        """幂等地保证数据集存在。

        默认**不往已存在的数据集追加条目**：任务集内容变了应当是新的 Dataset 名
        （见 `dataset.dataset_name` 的内容哈希），而不是就地长出新条目——否则
        历史实验引用的题目集会被悄悄换掉。
        """
        existing = await self.find_dataset(name)
        if existing is not None:
            if insert_when_exists and items:
                await self.insert_dataset_items(name, items)
            return existing
        created = await self.create_dataset(name, description=description)
        if items:
            await self.insert_dataset_items(name, items)
        return created

    async def insert_dataset_items(
        self,
        dataset_name: str,
        items: Iterable[dict[str, Any]],
        *,
        batch_size: int = 500,
    ) -> int:
        batch: list[dict[str, Any]] = []
        total = 0
        for item in items:
            if not isinstance(item, dict) or "caseId" not in item:
                raise ValueError("Dataset item 缺少 caseId，拒绝写入")
            entry: dict[str, Any] = {"source": "sdk", "data": item}
            tags = [tag for tag in (item.get("tags") or []) if isinstance(tag, str)]
            if tags:
                entry["tags"] = tags
            batch.append(entry)
            if len(batch) >= batch_size:
                total += await self._flush_items(dataset_name, batch)
                batch = []
        if batch:
            total += await self._flush_items(dataset_name, batch)
        return total

    async def _flush_items(self, dataset_name: str, batch: list[dict[str, Any]]) -> int:
        body: dict[str, Any] = {"dataset_name": dataset_name, "items": batch}
        if self._project_name:
            body["project_name"] = self._project_name
        await self._request("PUT", DATASET_ITEMS_PATH, json_body=body, expect={204})
        return len(batch)

    # ── 评测任务 ────────────────────────────────────────────────────────
    async def create_evaluation_job(
        self,
        *,
        connection_id: str,
        agent_id: str,
        dataset_id: str,
        metrics: Sequence[str] = DEFAULT_METRICS,
        agent_version: str | None = None,
        mapping: dict[str, Any] | None = None,
        concurrency: int = 2,
        timeout_seconds: int = 120,
        max_retries: int = 1,
        pass_threshold: float | None = None,
        preflight: bool = False,
    ) -> EvaluationJobRef:
        body: dict[str, Any] = {
            "provider": "qianzhi",
            "connection_id": connection_id,
            "agent": {"id": agent_id},
            "dataset_id": dataset_id,
            "mapping": mapping or dict(TASK_MAPPING),
            "metrics": list(metrics),
            "execution": {
                "concurrency": concurrency,
                "timeout_seconds": timeout_seconds,
                "max_retries": max_retries,
            },
        }
        if agent_version:
            body["agent"]["version"] = agent_version
        if pass_threshold is not None:
            body["pass_threshold"] = pass_threshold

        path = f"{EVALUATION_JOBS_PATH}/preflight" if preflight else EVALUATION_JOBS_PATH
        payload = await self._request("POST", path, json_body=body, expect={200, 201})
        if preflight:
            # preflight 不落库，返回的是校验结果，没有 job id 可言。
            return EvaluationJobRef(
                job_id="", experiment_id=None, status="preflight", total=0, completed=0, failed=0
            )
        return _parse_job(payload)

    async def get_evaluation_job(self, job_id: str) -> EvaluationJobRef:
        payload = await self._request("GET", f"{EVALUATION_JOBS_PATH}/{job_id}", expect={200})
        return _parse_job(payload)

    async def cancel_evaluation_job(self, job_id: str) -> EvaluationJobRef:
        payload = await self._request(
            "POST", f"{EVALUATION_JOBS_PATH}/{job_id}/cancel", expect={200}
        )
        return _parse_job(payload)

    async def completed_items(self, job_id: str) -> list[str]:
        payload = await self._request(
            "GET", f"{EVALUATION_JOBS_PATH}/{job_id}/completed-items", expect={200}
        )
        if not isinstance(payload, dict):
            raise MingjianContractError("completed-items 响应应为对象")
        ids = payload.get("dataset_item_ids")
        if ids is None:
            return []
        if not isinstance(ids, list):
            raise MingjianContractError("completed-items 的 dataset_item_ids 应为列表")
        return [str(item) for item in ids]

    # ── 连通性 ──────────────────────────────────────────────────────────
    async def probe(self) -> dict[str, Any]:
        """只读探测：明鉴是否可达、契约是否兼容。用于联调与运维自检。"""
        payload = await self._request(
            "GET", DATASETS_PATH, params={"size": 1}, expect={200}
        )
        if not isinstance(payload, dict) or "content" not in payload:
            raise MingjianContractError("数据集列表响应缺少 content，契约可能已变更")
        return {"reachable": True, "base_url": self._base_url, "workspace": self._workspace}

    # ── HTTP 管道 ───────────────────────────────────────────────────────
    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        expect: set[int],
    ) -> dict[str, Any]:
        payload, _ = await self._request_raw(
            method, path, params=params, json_body=json_body, expect=expect
        )
        return payload

    async def _request_raw(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        expect: set[int],
    ) -> tuple[dict[str, Any], dict[str, str]]:
        url = f"{self._base_url}{path}"
        await self._guard_url(url)

        headers = {"Comet-Workspace": self._workspace, "Accept": "application/json"}
        if self._api_key:
            # 明鉴自托管 AUTH_ENABLED=false 时不校验；云端/远程鉴权用原始 key，不加 Bearer 前缀。
            headers["Authorization"] = self._api_key
        kwargs: dict[str, Any] = {"headers": headers}
        if self._transport is not None:
            kwargs["transport"] = self._transport

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, trust_env=False, **kwargs
            ) as client:
                response = await client.request(method, url, params=params, json=json_body)
        except httpx.TimeoutException as exc:
            raise MingjianUnavailableError(f"明鉴请求超时: {method} {path}") from exc
        except httpx.HTTPError as exc:
            raise MingjianUnavailableError(f"明鉴连接失败: {method} {path}: {exc}") from exc

        if response.status_code >= 500:
            raise MingjianUnavailableError(
                f"明鉴服务端错误 {response.status_code}: {method} {path}",
                status_code=response.status_code,
            )
        if response.status_code not in expect:
            detail = _error_detail(response)
            raise MingjianRejectedError(
                f"明鉴拒绝请求 {response.status_code}: {method} {path}",
                status_code=response.status_code,
                detail=detail,
            )

        if response.status_code == 204 or not response.content:
            return {}, dict(response.headers)
        try:
            payload = response.json()
        except ValueError as exc:
            raise MingjianContractError(f"明鉴响应非 JSON: {method} {path}") from exc
        if not isinstance(payload, dict):
            raise MingjianContractError(f"明鉴响应应为 JSON 对象: {method} {path}")
        return payload, dict(response.headers)

    async def _guard_url(self, url: str) -> None:
        """出站地址校验。URL 由部署方配置，非租户输入，故默认允许内网地址。"""
        try:
            await validate_outbound_url(url, allow_private_network=self._allow_private_network)
        except OutboundUrlError as exc:
            raise MingjianRejectedError(
                f"明鉴地址不合规: {urlsplit(url).netloc}", status_code=0, detail=str(exc)
            ) from exc


def _parse_job(payload: dict[str, Any]) -> EvaluationJobRef:
    if not isinstance(payload, dict):
        raise MingjianContractError("评测任务响应应为对象")
    job_id = str(payload.get("id") or "")
    if not job_id:
        raise MingjianContractError("评测任务响应缺少 id")
    status = str(payload.get("status") or "").lower()
    if not status:
        raise MingjianContractError("评测任务响应缺少 status")
    return EvaluationJobRef(
        job_id=job_id,
        experiment_id=str(payload["experiment_id"]) if payload.get("experiment_id") else None,
        status=status,
        total=int(payload.get("total") or 0),
        completed=int(payload.get("completed") or 0),
        failed=int(payload.get("failed") or 0),
    )


def _error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:300]
    if isinstance(payload, dict):
        for key in ("detail", "message", "error"):
            value = payload.get(key)
            if value:
                return str(value)[:300]
    return str(payload)[:300]


__all__ = [
    "DEFAULT_METRICS",
    "TERMINAL_JOB_STATUSES",
    "DatasetRef",
    "EvaluationJobRef",
    "MingjianClient",
]
