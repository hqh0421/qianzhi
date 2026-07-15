"""文件补丁工具 - 对文件内容进行局部修改。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent.tools.registry import AgentToolDefinition, AgentToolExecutionResult, AgentToolRegistry
from app.core.file_system.service import FileService
from app.libs.logging import get_logger

logger = get_logger("file_system.tools.file_patch")


class _InputModel(BaseModel):
    file_id: str = Field(description="目标文件 ID")
    workspace_id: str | None = Field(default=None, alias="workspaceId", description="工作区 ID")
    strategy: str = Field(description="补丁策略：search_replace 或 anchored")
    search: str | None = Field(default=None, description="search_replace 策略下要查找的文本")
    replacement: str = Field(default="", description="替换文本")
    replace_all: bool = Field(default=False, description="search_replace 策略下是否替换所有匹配")
    anchor: str | None = Field(default=None, description="anchored 策略 insert_after 模式的锚点文本")
    before_anchor: str | None = Field(default=None, description="anchored 策略 replace_between/delete_between 的前置锚点")
    after_anchor: str | None = Field(default=None, description="anchored 策略 replace_between/delete_between 的后置锚点")
    mode: str = Field(default="replace_between", description="anchored 策略模式：replace_between / insert_after / delete_between")
    occurrence: int = Field(default=1, ge=1, description="使用第几个匹配（1-based）")

    model_config = ConfigDict(populate_by_name=True)


def _find_nth(content: str, needle: str, n: int) -> int:
    """查找 needle 在 content 中第 n 次（1-based）出现的起始位置，未找到返回 -1。"""
    if not needle:
        return -1
    start = 0
    count = 0
    while True:
        idx = content.find(needle, start)
        if idx == -1:
            return -1
        count += 1
        if count == n:
            return idx
        start = idx + len(needle)


def _count_occurrences(content: str, needle: str) -> int:
    """统计 needle 在 content 中非重叠出现的次数。"""
    if not needle:
        return 0
    count = 0
    start = 0
    while True:
        idx = content.find(needle, start)
        if idx == -1:
            break
        count += 1
        start = idx + len(needle)
    return count


def _apply_search_replace(content: str, search: str, replacement: str, replace_all: bool) -> str:
    """应用 search_replace 策略。"""
    occurrences = _count_occurrences(content, search)
    if occurrences == 0:
        raise ValueError(f"未找到搜索文本: {search[:100]}")
    if not replace_all and occurrences > 1:
        raise ValueError(f"搜索文本匹配不唯一（找到 {occurrences} 处），请提供更精确的搜索文本或设置 replace_all=true")

    if replace_all:
        return content.replace(search, replacement)
    idx = content.find(search)
    return content[:idx] + replacement + content[idx + len(search):]


def _apply_anchored(
    content: str,
    anchor: str | None,
    before_anchor: str | None,
    after_anchor: str | None,
    mode: str,
    replacement: str,
    occurrence: int,
) -> str:
    """应用 anchored 策略。"""
    if mode == "insert_after":
        effective_anchor = anchor or before_anchor
        if not effective_anchor:
            raise ValueError("insert_after 模式需要 anchor 或 before_anchor 参数")
        idx = _find_nth(content, effective_anchor, occurrence)
        if idx == -1:
            raise ValueError(f"未找到锚点文本: {effective_anchor[:100]}")
        insert_pos = idx + len(effective_anchor)
        return content[:insert_pos] + replacement + content[insert_pos:]

    if mode in ("replace_between", "delete_between"):
        if not before_anchor:
            raise ValueError(f"{mode} 模式需要 before_anchor 参数")
        if not after_anchor:
            raise ValueError(f"{mode} 模式需要 after_anchor 参数")

        before_idx = _find_nth(content, before_anchor, occurrence)
        if before_idx == -1:
            raise ValueError(f"未找到前置锚点: {before_anchor[:100]}")

        search_start = before_idx + len(before_anchor)
        after_idx = content.find(after_anchor, search_start)
        if after_idx == -1:
            raise ValueError(f"未找到后置锚点: {after_anchor[:100]}")

        between_start = before_idx + len(before_anchor)
        between_end = after_idx

        if mode == "replace_between":
            return content[:between_start] + replacement + content[between_end:]
        # delete_between
        return content[:between_start] + content[between_end:]

    raise ValueError(f"不支持的 mode: {mode}，支持 replace_between / insert_after / delete_between")


async def _executor(payload: dict[str, Any], session=None) -> AgentToolExecutionResult:
    file_id = payload.get("file_id", "").strip()
    strategy = payload.get("strategy", "").strip()
    workspace_id = payload.get("workspace_id") or payload.get("workspaceId")

    if not file_id:
        return AgentToolExecutionResult(ok=False, summary="缺少 file_id 参数")
    if not strategy:
        return AgentToolExecutionResult(ok=False, summary="缺少 strategy 参数")

    try:
        service = FileService(session)

        # 1. 获取文件内容
        content_bytes = await service.get_file_content(file_id, workspace_id)
        content = content_bytes.decode("utf-8")

        # 2. 根据策略应用补丁
        if strategy == "search_replace":
            search = payload.get("search")
            if not search:
                return AgentToolExecutionResult(ok=False, summary="search_replace 策略需要 search 参数")
            replacement = payload.get("replacement", "")
            replace_all = payload.get("replace_all", False)
            new_content = _apply_search_replace(content, search, replacement, replace_all)
        elif strategy == "anchored":
            anchor = payload.get("anchor")
            before_anchor = payload.get("before_anchor")
            after_anchor = payload.get("after_anchor")
            mode = payload.get("mode", "replace_between")
            replacement = payload.get("replacement", "")
            occurrence = payload.get("occurrence", 1)
            new_content = _apply_anchored(
                content, anchor, before_anchor, after_anchor, mode, replacement, occurrence,
            )
        else:
            return AgentToolExecutionResult(ok=False, summary=f"不支持的 strategy: {strategy}")

        # 3. 写回文件
        await service.update_file_content(file_id, new_content, workspace_id)

        # 4. 获取更新后的文件信息
        record = await service.get_file(file_id, workspace_id)
        return AgentToolExecutionResult(
            ok=True,
            summary="文件内容已更新",
            data={
                "id": file_id,
                "name": record.name if record else "",
                "size": record.size if record else len(new_content.encode("utf-8")),
                "patched": True,
            },
        )
    except Exception as exc:
        logger.error("文件补丁失败: file_id=%s error=%s", file_id, str(exc)[:200])
        return AgentToolExecutionResult(ok=False, summary=f"文件补丁失败：{str(exc)[:200]}", errors=[str(exc)])


def register_file_patch_tool(registry: AgentToolRegistry) -> None:
    registry.register(AgentToolDefinition(
        name="file_patch",
        title="文件补丁",
        description=(
            "对文件内容进行局部修改。支持 search_replace（查找替换）和 anchored（锚点定位）两种策略。"
            "search_replace 策略：查找指定文本并替换，多匹配时可选择全部替换或报错。"
            "anchored 策略：通过锚点定位修改位置，支持 replace_between / insert_after / delete_between 三种模式。"
        ),
        input_model=_InputModel,
        executor=_executor,
        category="file",
    ))
