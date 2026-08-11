"""Capture real PgVector/Graph RAG retrieval and optional answer responses."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any, Mapping

from app.schemas.knowledge import RetrieveRequest


def build_retrieve_request(
    case: Mapping[str, Any],
    *,
    graph_enabled_override: bool | None = None,
) -> RetrieveRequest:
    query = str(case.get("query", "")).strip()
    if not query:
        raise ValueError("Every capture case must provide a non-empty query.")
    graph_enabled = (
        bool(case.get("graph_enabled", True))
        if graph_enabled_override is None
        else graph_enabled_override
    )
    return RetrieveRequest.model_validate(
        {
            "query": query,
            "top_k": int(case.get("top_k", 10)),
            "search_method": str(case.get("search_method", "hybrid_search")),
            "graphEnabled": graph_enabled,
            "graphHops": int(case.get("graph_hops", 1)),
            "graphMaxNodes": int(case.get("graph_max_nodes", 50)),
            "graphMaxResults": int(case.get("graph_max_results", 20)),
            "graphTimeoutMs": int(case.get("graph_timeout_ms", 1500)),
            "graphContextMaxTokens": int(case.get("graph_context_max_tokens", 2000)),
            "graphConflictPolicy": str(case.get("graph_conflict_policy", "all")),
        }
    )


def _answer_context(payload: Mapping[str, Any]) -> str:
    merged = str(payload.get("context") or "").strip()
    if merged:
        return merged
    blocks = []
    for index, item in enumerate(payload.get("results", []), start=1):
        if not isinstance(item, Mapping):
            continue
        content = str(item.get("content") or "").strip()
        if content:
            blocks.append(f"[V{index}] {content}")
    return "\n\n".join(blocks)


async def _generate_answer(
    *,
    provider: Any,
    model: str,
    query: str,
    context: str,
    max_tokens: int,
) -> dict[str, Any]:
    if not context:
        return {
            "answer": "",
            "answer_latency_ms": 0.0,
            "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "cost_cents": 0},
        }
    started = time.perf_counter()
    response = await provider.chat_completion(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "仅依据给定检索上下文回答问题；答案简洁、保留关键实体和数值，"
                    "不得补充上下文之外的事实。"
                ),
            },
            {
                "role": "user",
                "content": f"问题：{query}\n\n检索上下文：\n{context}",
            },
        ],
        temperature=0.0,
        max_tokens=max_tokens,
    )
    input_tokens = int(response.input_tokens or 0)
    output_tokens = int(response.output_tokens or 0)
    cost_cents = float(response.cost_cents or 0)
    return {
        "answer": response.text.strip(),
        "answer_latency_ms": round((time.perf_counter() - started) * 1000, 2),
        "token_count": input_tokens + output_tokens,
        "cost_cents": cost_cents,
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "cost_cents": cost_cents,
        },
    }


async def capture_dataset(
    cases: list[Mapping[str, Any]],
    *,
    default_workspace_id: str,
    service: Any | None = None,
    graph_enabled_override: bool | None = None,
    answer_provider: Any | None = None,
    answer_model: str = "",
    answer_max_tokens: int = 512,
) -> dict[str, dict[str, Any]]:
    """Run the same unified retrieval service used by the production API."""
    if service is None:
        from app.services.knowledge_service import KnowledgeService

        retrieval_service = KnowledgeService()
    else:
        retrieval_service = service
    if answer_provider is not None and not answer_model.strip():
        raise ValueError("answer_model is required when answer_provider is configured.")

    results: dict[str, dict[str, Any]] = {}
    for index, case in enumerate(cases):
        case_id = str(case.get("id", index))
        knowledge_base_id = str(case.get("knowledge_base_id", "")).strip()
        if not knowledge_base_id:
            raise ValueError(f"Capture case {case_id} must provide knowledge_base_id.")
        workspace_id = str(case.get("workspace_id") or default_workspace_id).strip()
        if not workspace_id:
            raise ValueError(f"Capture case {case_id} must resolve a workspace_id.")
        request = build_retrieve_request(
            case,
            graph_enabled_override=graph_enabled_override,
        )
        started = time.perf_counter()
        response = await retrieval_service.retrieve(
            knowledge_base_id,
            workspace_id,
            request,
        )
        payload = response.model_dump(mode="json")
        payload["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
        if answer_provider is not None:
            payload.update(
                await _generate_answer(
                    provider=answer_provider,
                    model=answer_model,
                    query=request.query,
                    context=_answer_context(payload),
                    max_tokens=max(32, min(int(answer_max_tokens), 4000)),
                )
            )
        payload["end_to_end_latency_ms"] = round(
            float(payload["latency_ms"]) + float(payload.get("answer_latency_ms") or 0),
            2,
        )
        payload["capture"] = {
            "workspace_id": workspace_id,
            "knowledge_base_id": knowledge_base_id,
            "uses_unified_retrieval_service": True,
            "graph_enabled": request.graph_enabled,
            "answer_generation_included": answer_provider is not None,
            "answer_model": answer_model if answer_provider is not None else "",
        }
        results[case_id] = payload
    return results


def load_cases(path: Path) -> list[Mapping[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or any(not isinstance(item, Mapping) for item in payload):
        raise ValueError("Capture input must be a JSON array of case objects.")
    return payload


async def _run_cli(args: argparse.Namespace) -> dict[str, dict[str, Any]]:
    from sqlalchemy import select

    from app.core.model.openai_provider import create_provider
    from app.db.session_factory import configure, get_engine, session_factory
    from app.models.model_config import ModelConfig

    configure()
    provider = None
    try:
        answer_model = ""
        if args.answer_model_config_id:
            async with session_factory.create_session() as session:
                config = await session.scalar(
                    select(ModelConfig).where(
                        ModelConfig.id == args.answer_model_config_id,
                        ModelConfig.workspace_id == args.workspace_id,
                        ModelConfig.model_type == "llm",
                        ModelConfig.enabled.is_(True),
                    )
                )
            if config is None:
                raise ValueError("Answer model config is unavailable in the selected workspace.")
            if config.provider_id == "mock":
                raise ValueError("Answer capture requires a non-mock model config.")
            provider = create_provider(
                config.provider_id,
                config.base_url,
                config.api_key,
                is_full_url=config.is_full_url,
            )
            answer_model = config.model

        graph_override = {"case": None, "vector": False, "hybrid": True}[args.graph_mode]
        return await capture_dataset(
            load_cases(args.eval_path),
            default_workspace_id=args.workspace_id,
            graph_enabled_override=graph_override,
            answer_provider=provider,
            answer_model=answer_model,
            answer_max_tokens=args.answer_max_tokens,
        )
    finally:
        if provider is not None:
            http_client = getattr(provider, "http_client", None)
            if http_client is not None:
                await http_client.aclose()
        await get_engine().dispose()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capture real PgVector and Graph RAG retrieval responses"
    )
    parser.add_argument("eval_path", type=Path)
    parser.add_argument("output_path", type=Path)
    parser.add_argument("--workspace-id", default="default")
    parser.add_argument("--graph-mode", choices=("case", "vector", "hybrid"), default="case")
    parser.add_argument("--answer-model-config-id", default="")
    parser.add_argument("--answer-max-tokens", type=int, default=512)
    args = parser.parse_args()

    results = asyncio.run(_run_cli(args))
    args.output_path.parent.mkdir(parents=True, exist_ok=True)
    args.output_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "captured_cases": len(results),
                "graph_mode": args.graph_mode,
                "answer_generation_included": bool(args.answer_model_config_id),
                "output_path": str(args.output_path),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
