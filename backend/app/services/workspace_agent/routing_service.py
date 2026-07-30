"""Conservative code-first routing for the workspace-agent entrypoint."""

from __future__ import annotations

import re

from app.services.workspace_agent.route_models import WorkspaceAgentRouteDecision

_SIDE_EFFECT_PATTERNS = (
    r"(?:创建|新建|生成|搭建|修改|编辑|删除|移除|重命名|移动|写入|保存|追加).{0,12}(?:工作流|文件|文件夹|数据表|记录|技能|skill)",
    r"(?:运行|执行|触发|发布|部署|安装|发送|通知|上传|下载|压缩|解压).{0,12}(?:工作流|脚本|技能|skill|文件|消息|邮件)",
)

_WORKFLOW_TERMS = (
    "工作流",
    "节点",
    "画布",
    "workflow",
)
_KNOWLEDGE_TERMS = (
    "知识库",
    "内部知识",
    "企业知识",
    "knowledge base",
)
_RESEARCH_TERMS = (
    "联网",
    "上网",
    "网页",
    "网站",
    "搜索",
    "新闻",
    "最新",
    "实时",
    "当前行情",
    "今日行情",
    "今天大盘",
    "市场走势",
    "事实核查",
    "查证",
    "调研",
)
_CROSS_DOMAIN_TERMS = (
    "文件",
    "文件夹",
    "数据表",
    "表格",
    "skill",
    "技能",
    "mcp",
    "浏览器操作",
)


def _contains_any(text: str, values: tuple[str, ...]) -> bool:
    return any(value in text for value in values)


def route_workspace_agent_request(
    prompt: str,
    *,
    has_attachments: bool = False,
    has_resource_refs: bool = False,
    has_history: bool = False,
    approval_resume: bool = False,
) -> WorkspaceAgentRouteDecision:
    """Choose a fast specialist only when a single read-only domain is clear."""
    text = (prompt or "").strip().lower()
    if approval_resume:
        return WorkspaceAgentRouteDecision(reason="approval_resume")
    if not text:
        return WorkspaceAgentRouteDecision(reason="empty_request")
    if has_history:
        return WorkspaceAgentRouteDecision(reason="conversation_context")
    if any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in _SIDE_EFFECT_PATTERNS):
        return WorkspaceAgentRouteDecision(reason="side_effect_or_write")

    workflow_match = _contains_any(text, _WORKFLOW_TERMS)
    knowledge_match = _contains_any(text, _KNOWLEDGE_TERMS)
    research_match = _contains_any(text, _RESEARCH_TERMS)
    cross_domain_match = _contains_any(text, _CROSS_DOMAIN_TERMS)

    matched_domains = sum((workflow_match, knowledge_match, research_match, cross_domain_match))
    if matched_domains > 1:
        return WorkspaceAgentRouteDecision(reason="multiple_domains")
    if has_attachments or has_resource_refs:
        return WorkspaceAgentRouteDecision(reason="attached_or_scoped_resources")
    if workflow_match:
        return WorkspaceAgentRouteDecision(reason="workflow_requires_supervision")
    if knowledge_match:
        return WorkspaceAgentRouteDecision(
            executionMode="specialist",
            targetAgent="knowledge",
            needsReview=False,
            reason="single_domain_read_only",
            confidence=0.96,
        )
    if research_match:
        return WorkspaceAgentRouteDecision(
            executionMode="specialist",
            targetAgent="research",
            needsReview=False,
            reason="single_domain_read_only",
            confidence=0.94,
        )
    return WorkspaceAgentRouteDecision(reason="no_high_confidence_route")
