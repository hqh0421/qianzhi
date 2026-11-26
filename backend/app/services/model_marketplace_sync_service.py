"""模型市场目录同步服务：把 models.dev 开源数据库定时同步进全局清单表。

数据源（双通道，自动降级）：
1. 国内主通道：npmmirror 上的 ``@opencode-ai/models`` 官方 SDK 包（MIT），
   包内 ``dist/snapshot.js`` 是 models.dev 全量数据的离线快照（每日更新）。
   实测 npmmirror CDN 拉取 803KB tarball 约 3 秒；直连 models.dev 仅约 3KB/s
   且周期性 stall，因此国内部署默认走本通道。
2. 备用通道：直连 ``https://models.dev/api.json``（海外/代理环境），
   可通过 ``catalog_sync_proxy_url`` 配置专用代理。

同步只写入 model_marketplace_* 三张全局表（整体替换），供前端预设选择器
读取；工作区的 model_provider_configs / model_configs 永不被本服务修改。
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import tarfile
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import delete, select

from app.config import settings
from app.libs.logging import get_logger
from app.models.model_marketplace import (
    ModelMarketplaceModel,
    ModelMarketplaceProvider,
    ModelMarketplaceSync,
)
from app.services.model_provider_catalog import ALL_MODEL_TYPES

logger = get_logger("service.model_marketplace_sync")

# snapshot.js 由 models.dev 的构建脚本生成：const data = JSON.parse("<json>")
_SNAPSHOT_JS_PATTERN = re.compile(r'JSON\.parse\("(.*)"\)', re.S)

# 千智内置供应商 ID -> models.dev 供应商 ID（按优先级排列；空元组表示 models.dev
# 暂无对应数据源，预设继续回退到打包的 RAGFlow 静态目录）。
QIANZHI_TO_MODELSDV: dict[str, tuple[str, ...]] = {
    "openai": ("openai",),
    "anthropic": ("anthropic",),
    "gemini": ("google", "google-vertex"),
    "google-cloud": ("google-vertex",),
    "deepseek": ("deepseek",),
    "moonshot": ("moonshotai", "moonshotai-cn"),
    "tongyi-qianwen": ("alibaba", "alibaba-cn"),
    # Z.AI（zai）是智谱较新品牌，models.dev 两侧都有条目且 zai 更全（glm-5.3-flashx 等）；
    # 并入取并集，同名 model_id 按 release_date 排序去重
    "zhipu-ai": ("zhipuai", "zai"),
    "xai": ("xai",),
    "mistral": ("mistral",),
    "minimax": ("minimax", "minimax-cn"),
    "volcengine": ("volcengine",),
    "siliconflow": ("siliconflow-cn",),
    "siliconflow-intl": ("siliconflow",),
    "groq": ("groq",),
    "openrouter": ("openrouter",),
    "togetherai": ("togetherai",),
    "upstage": ("upstage",),
    "novitaai": ("novita-ai",),
    "nvidia": ("nvidia",),
    "cohere": ("cohere",),
    "perplexity": ("perplexity",),
    "modelscope": ("modelscope",),
    "huggingface": ("huggingface",),
    "azure-openai": ("azure",),
    "bedrock": ("amazon-bedrock",),
    "stepfun": ("stepfun",),
    "xiaomi": ("xiaomi",),
    # v2.9.1 增补：models.dev 市场源中升一级的官方厂商/云平台
    "qiniu-ai": ("qiniu-ai",),
    "nearai": ("nearai",),
    "cloudflare-workers-ai": ("cloudflare-workers-ai",),
    "chutes": ("chutes",),
    "byteplus": ("byteplus",),
    "sambanova": ("sambanova",),
    "ai21": ("ai21",),
    "longcat": ("longcat",),
    "ai-302": ("302ai",),
    "jiekou-ai": ("jiekou",),
    "deepinfra": ("deepinfra",),
}

# models.dev 的 ModelType -> 千智模型分类；不在表内的类型归入 other
# （realtime / transcription / decision 当前运行时不执行，也不进入前端选择器）。
MODEL_TYPE_MAP: dict[str, str] = {
    "chat": "llm",
    "embedding": "text-embedding",
    "reranking": "rerank",
    "image": "image-generation",
    "video": "video-generation",
    "speech": "tts",
}


class MarketplaceSyncError(RuntimeError):
    """同步流程失败（所有通道不可用或数据无法解析）。"""


# ── 解析层（纯函数，可单测） ──────────────────────────────────────────


def extract_snapshot_payload(snapshot_js: str) -> dict:
    """从 SDK 的 snapshot.js 中提取快照 JSON（``{providers: {...}}``）。"""
    match = _SNAPSHOT_JS_PATTERN.search(snapshot_js)
    if match is None:
        raise MarketplaceSyncError("snapshot.js 中未找到 JSON.parse 载荷")
    try:
        # JS 双引号字符串的转义与 JSON 兼容；先还原字符串值，再解析 JSON 文本。
        text = json.loads('"' + match.group(1) + '"')
        payload = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise MarketplaceSyncError(f"snapshot.js 载荷解析失败：{exc}") from exc
    if not isinstance(payload, dict):
        raise MarketplaceSyncError("snapshot.js 载荷不是 JSON 对象")
    return payload


def extract_provider_map(payload: dict) -> dict:
    """兼容两种顶层形态：SDK 快照 ``{providers: {...}}`` 与 api.json 的 ProviderMap。"""
    if not isinstance(payload, dict) or not payload:
        raise MarketplaceSyncError("快照中没有供应商数据")
    if "providers" in payload:
        providers = payload.get("providers")
        if not isinstance(providers, dict) or not providers:
            raise MarketplaceSyncError("快照 providers 字段不是有效对象")
        return providers
    return payload


def normalize_marketplace(providers: dict) -> tuple[list[dict], list[dict]]:
    """把 models.dev 供应商/模型归一化为可入库的行（纯函数）。"""
    provider_rows: list[dict] = []
    model_rows: list[dict] = []
    for source_provider_id, raw_provider in providers.items():
        if not isinstance(raw_provider, dict):
            continue
        provider_id = str(source_provider_id).strip()[:64]
        if not provider_id:
            continue
        raw_models = raw_provider.get("models") or {}
        model_count = 0
        for raw_model in raw_models.values():
            row = _normalize_model(provider_id, raw_model)
            if row is not None:
                model_rows.append(row)
                model_count += 1
        alias_targets = MODEL_TYPE_REVERSE_ALIAS.get(provider_id) or ()
        provider_rows.append({
            "provider_id": provider_id,
            "name": str(raw_provider.get("name") or provider_id)[:200],
            "doc_url": str(raw_provider.get("doc") or "")[:500],
            "api_base_url": str(raw_provider.get("api") or "")[:500],
            "env_keys": [str(item) for item in (raw_provider.get("env") or []) if str(item).strip()],
            "qianzhi_provider_id": alias_targets[0] if alias_targets else "",
            "source": "models.dev",
            "model_count": model_count,
        })
    return provider_rows, model_rows


def _normalize_model(provider_id: str, raw_model: object) -> dict | None:
    if not isinstance(raw_model, dict):
        return None
    model_id = str(raw_model.get("id") or "").strip()[:255]
    if not model_id:
        return None
    raw_type = str(raw_model.get("type") or "chat").strip()
    limit = raw_model.get("limit") if isinstance(raw_model.get("limit"), dict) else {}
    modalities = raw_model.get("modalities") if isinstance(raw_model.get("modalities"), dict) else {}
    input_modalities = [str(item).lower() for item in (modalities.get("input") or [])]
    cost = raw_model.get("cost") if isinstance(raw_model.get("cost"), dict) else {}
    status = str(raw_model.get("status") or "").strip()[:16] or None
    return {
        "provider_id": provider_id,
        "model_id": model_id,
        "name": str(raw_model.get("name") or model_id)[:255],
        "description": str(raw_model.get("description") or ""),
        "model_type": MODEL_TYPE_MAP.get(raw_type, "other"),
        "context_window": _positive_int(limit.get("context")),
        "max_output_tokens": _positive_int(limit.get("output")),
        "reasoning": bool(raw_model.get("reasoning")),
        "tool_call": bool(raw_model.get("tool_call")),
        "structured_output": bool(raw_model.get("structured_output")),
        "attachment": bool(raw_model.get("attachment")),
        "supports_image_input": "image" in input_modalities,
        "supports_audio_input": "audio" in input_modalities,
        "knowledge_cutoff": str(raw_model.get("knowledge") or "")[:16],
        "release_date": str(raw_model.get("release_date") or "")[:16],
        "last_updated": str(raw_model.get("last_updated") or "")[:16],
        "price_input": _price(cost.get("input")),
        "price_output": _price(cost.get("output")),
        "price_cache_read": _price(cost.get("cache_read")),
        "open_weights": bool(raw_model.get("open_weights")),
        "status": status,
        "canonical_model_id": str(raw_model.get("canonical_model_id") or "")[:255],
    }


def _positive_int(value: object) -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _price(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _reverse_alias() -> dict[str, tuple[str, ...]]:
    reverse: dict[str, list[str]] = {}
    for qianzhi_id, source_ids in QIANZHI_TO_MODELSDV.items():
        for source_id in source_ids:
            reverse.setdefault(source_id, []).append(qianzhi_id)
    return {source_id: tuple(targets) for source_id, targets in reverse.items()}


MODEL_TYPE_REVERSE_ALIAS = _reverse_alias()


# ── 拉取层（双通道） ──────────────────────────────────────────────────


async def fetch_catalog_snapshot() -> tuple[dict, str, str]:
    """拉取快照并返回 ``(providers, channel, source_version)``；通道自动降级。"""
    channels = ("npm-mirror", "direct")
    errors: list[str] = []
    timeout = settings.catalog_sync_timeout_seconds
    proxy = settings.catalog_sync_proxy_url or None
    async with httpx.AsyncClient(timeout=timeout, trust_env=False, proxy=proxy) as client:
        for channel in channels:
            try:
                if channel == "npm-mirror":
                    providers, version = await _fetch_via_npm_mirror(client)
                else:
                    providers, version = await _fetch_via_direct(client)
                return providers, channel, version
            except Exception as exc:
                message = f"通道 {channel} 失败：{str(exc)[:200]}"
                errors.append(message)
                logger.warning("Marketplace sync channel failed: %s", message)
    raise MarketplaceSyncError("；".join(errors) or "所有同步通道均失败")


async def _fetch_via_npm_mirror(client: httpx.AsyncClient) -> tuple[dict, str]:
    base = settings.catalog_sync_npm_registry.rstrip("/")
    package = settings.catalog_sync_npm_package
    encoded = package.replace("/", "%2F")
    latest_response = await client.get(f"{base}/{encoded}/latest")
    latest_response.raise_for_status()
    manifest = latest_response.json()
    version = str(manifest.get("version") or "").strip()
    tarball_url = str((manifest.get("dist") or {}).get("tarball") or "").strip()
    if not version or not tarball_url:
        raise MarketplaceSyncError(f"npm 元数据缺少 version/tarball：{base}/{encoded}/latest")
    tar_response = await client.get(tarball_url, follow_redirects=True)
    tar_response.raise_for_status()
    with tarfile.open(fileobj=io.BytesIO(tar_response.content), mode="r:gz") as tar:
        member = tar.extractfile("package/dist/snapshot.js")
        if member is None:
            raise MarketplaceSyncError(f"npm 包 {package}@{version} 内缺少 dist/snapshot.js")
        snapshot_js = member.read().decode("utf-8")
    return extract_provider_map(extract_snapshot_payload(snapshot_js)), f"npm:{version}"


async def _fetch_via_direct(client: httpx.AsyncClient) -> tuple[dict, str]:
    response = await client.get(settings.catalog_sync_direct_url)
    response.raise_for_status()
    return extract_provider_map(response.json()), "direct:api.json"


# ── 落库与调度 ────────────────────────────────────────────────────────


async def run_marketplace_sync_once() -> dict:
    """执行一次同步：拉取 -> 归一化 -> 整体替换三张表 -> 写同步日志。

    返回统计 dict（ok/channel/source_version/provider_count/model_count/error）。
    """
    from app.db.session_factory import session_factory

    started_at = datetime.now(timezone.utc)
    providers: dict = {}
    channel = ""
    source_version = ""
    error = ""
    provider_rows: list[dict] = []
    model_rows: list[dict] = []
    ok = False
    try:
        providers, channel, source_version = await fetch_catalog_snapshot()
        provider_rows, model_rows = normalize_marketplace(providers)
        if not provider_rows:
            raise MarketplaceSyncError("归一化后没有任何供应商数据，放弃落库")
        ok = True
    except Exception as exc:
        error = str(exc)[:500]
        logger.warning("Marketplace catalog sync failed: %s", error)

    finished_at = datetime.now(timezone.utc)
    async with session_factory.create_session() as session:
        try:
            if ok:
                # 整体替换：无外键引用这些表，且事务保证读者要么看到旧快照要么看到新快照。
                await session.execute(delete(ModelMarketplaceModel))
                await session.execute(delete(ModelMarketplaceProvider))
                session.add_all(ModelMarketplaceProvider(**row, source_version=source_version) for row in provider_rows)
                for start in range(0, len(model_rows), 2000):
                    session.add_all(
                        ModelMarketplaceModel(**row)
                        for row in model_rows[start:start + 2000]
                    )
            session.add(ModelMarketplaceSync(
                started_at=started_at,
                finished_at=finished_at,
                ok=ok,
                channel=channel,
                source_version=source_version,
                provider_count=len(provider_rows) if ok else 0,
                model_count=len(model_rows) if ok else 0,
                error=error,
            ))
            await session.commit()
        except Exception:
            await session.rollback()
            raise

    stats = {
        "ok": ok,
        "channel": channel,
        "source_version": source_version,
        "provider_count": len(provider_rows) if ok else 0,
        "model_count": len(model_rows) if ok else 0,
        "error": error,
    }
    logger.info(
        "Marketplace catalog sync done: ok=%s channel=%s version=%s providers=%d models=%d error=%s",
        ok, channel, source_version, stats["provider_count"], stats["model_count"], error[:80],
    )
    return stats


async def get_last_successful_sync(session) -> ModelMarketplaceSync | None:
    result = await session.execute(
        select(ModelMarketplaceSync)
        .where(ModelMarketplaceSync.ok.is_(True))
        .order_by(ModelMarketplaceSync.finished_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _sync_due(session) -> bool:
    last = await get_last_successful_sync(session)
    if last is None or last.finished_at is None:
        return True
    age = datetime.now(timezone.utc) - last.finished_at
    return age >= timedelta(hours=settings.catalog_sync_interval_hours)


async def catalog_sync_loop() -> None:
    """lifespan 周期任务：定时检查并同步模型市场目录（单实例假设，与 scheduler_loop 一致）。"""
    if not settings.catalog_sync_enabled:
        logger.info("Marketplace catalog sync disabled (catalog_sync_enabled=false)")
        return
    logger.info(
        "Marketplace catalog sync loop started: interval=%sh channel=npm-mirror->direct",
        settings.catalog_sync_interval_hours,
    )
    await asyncio.sleep(settings.catalog_sync_first_check_delay_seconds)
    while True:
        try:
            from app.db.session_factory import session_factory

            async with session_factory.create_session() as session:
                due = await _sync_due(session)
            if due:
                await run_marketplace_sync_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Marketplace catalog sync tick failed")
        await asyncio.sleep(settings.catalog_sync_check_interval_seconds)


# ── 读取侧（前端预设选择器） ──────────────────────────────────────────


async def get_provider_presets(provider_id: str) -> dict:
    """返回千智供应商对应的预设模型清单（已映射、去重、过滤下线模型）。"""
    from app.db.session_factory import session_factory

    provider_id = provider_id.strip().lower()
    source_ids = QIANZHI_TO_MODELSDV.get(provider_id, ())
    async with session_factory.create_session() as session:
        last_sync = await get_last_successful_sync(session)
        rows: list[ModelMarketplaceModel] = []
        if source_ids:
            result = await session.execute(
                select(ModelMarketplaceModel)
                .where(
                    ModelMarketplaceModel.provider_id.in_(source_ids),
                    ModelMarketplaceModel.status.is_distinct_from("deprecated"),
                    ModelMarketplaceModel.model_type.in_(ALL_MODEL_TYPES),
                )
                .order_by(ModelMarketplaceModel.release_date.desc(), ModelMarketplaceModel.model_id.asc())
            )
            rows = list(result.scalars().all())
        synced_at = ""
        if last_sync is not None and last_sync.finished_at is not None:
            synced_at = last_sync.finished_at.isoformat()

    presets: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if row.model_id in seen:
            continue
        seen.add(row.model_id)
        presets.append({
            "model_id": row.model_id,
            "name": row.name or row.model_id,
            # 字段名与 ModelPresetItem 严格对齐（type/thinking_mode），错位会让
            # 响应模型校验 500，前端预设选择器拿不到任何模型。
            "type": row.model_type,
            "context_window": row.context_window,
            "max_output_tokens": row.max_output_tokens,
            "thinking_mode": row.reasoning,
            "tool_call": row.tool_call,
            "multimodal": row.supports_image_input,
            "knowledge_cutoff": row.knowledge_cutoff,
            "release_date": row.release_date,
            "price_input": row.price_input,
            "price_output": row.price_output,
            "status": row.status or "",
            "open_weights": row.open_weights,
        })
    return {
        "provider_id": provider_id,
        "mapped": bool(source_ids),
        "presets": presets,
        "synced_at": synced_at,
    }
