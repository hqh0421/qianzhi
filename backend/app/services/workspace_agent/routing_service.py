"""Conservative code-first routing for the workspace-agent entrypoint."""

from __future__ import annotations

import re

from app.schemas.agent_intent import IntentConstraintSignal
from app.services.workspace_agent.route_models import WorkspaceAgentRouteDecision

_SIDE_EFFECT_PATTERNS = (
    r"(?:创建|新建|新增|生成|搭建|修改|更新|编辑|插入|删除|清空|移除|重命名|移动|写入|保存|追加|导入).{0,12}(?:工作流|文件|文件夹|数据表|记录|技能|skill)",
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
_RPA_TERMS = (
    "rpa",
    "打开浏览器",
    "浏览器操作",
    "打开网站",
    "点击网页",
    "网页筛选",
    "网页翻页",
    "滚动网页",
    "展开网页",
    "网页下载",
    "已登录网页",
    "后台系统",
)
_FILE_TERMS = (
    "文件",
    "文件夹",
    "目录",
)
_DATA_TERMS = (
    "数据表",
    "表格",
    "数据行",
    "记录",
)
_SKILL_TERMS = (
    "skill",
    "技能",
)
_INTEGRATION_TERMS = (
    "mcp",
    "集成",
    "连接器",
)

# Restriction language is an abstention signal, not a permission decision.
# Conservative false positives cost one supervisor route; false negatives can
# trigger an unintended specialist. Never strip the user's original constraint.
_NEGATION = r"(?:不(?:需要|允许|要|用|必|需|得|可)?|禁止|请勿|无需|无须|避免|别)"
_NO_NETWORK = re.compile(
    _NEGATION + r"\s*(?:再\s*)?(?:使用\s*)?(?:联网|上网|访问(?:网络|互联网)|"
    r"(?:网络|网页|网上|互联网|外部)(?:访问|搜索|检索|查询)|搜索(?:网络|互联网))"
    r"|\b(?:do\s+not|don't|never|no\s+need\s+to|without|avoid)\s+"
    r"(?:use|using|access|accessing|browse|browsing|search|searching)?\s*(?:the\s+)?"
    r"(?:internet|web|online|network)(?:\b|$)",
    re.IGNORECASE,
)
_NO_TOOLS = re.compile(
    _NEGATION + r"\s*(?:再\s*)?(?:使用|调用|运行)?\s*(?:任何|外部)?\s*(?:工具|tool[s]?)"
    r"|\b(?:do\s+not|don't|never|no\s+need\s+to|without|avoid)\s+"
    r"(?:use|using|call|calling|invoke|invoking)?\s*(?:any\s+)?(?:tools?|tool\s+calls?)\b",
    re.IGNORECASE,
)
_RESTRICTION = re.compile(
    _NEGATION + r"\s*(?:再\s*)?(?:创建|新建|新增|生成|修改|更新|删除|清空|写入|保存|"
    r"执行|触发|发布|部署|发送|通知|上传|下载|访问|打开|搜索|查询|浏览)"
    r"|(?:仅限|仅允许|只允许|只(?:能|用|使用))"
    r"|\b(?:do\s+not|don't|never|without|avoid)\s+"
    r"(?:delete|write|send|upload|download|modify|create|open|search|browse|execute|run)\b"
    r"|\bonly\s+(?:use|access|read|allow)\b",
    re.IGNORECASE,
)
_CONCEPTUAL_REQUEST = re.compile(
    r"(?:解释|讲解|说明|什么是|是什么意思|是什么概念|原理|定义|区别|差异|比较概念)"
    r"|\b(?:what\s+is|what\s+are|explain|define|definition|difference\s+between)\b",
    re.IGNORECASE,
)


def recognize_intent_constraints(text: str) -> list[IntentConstraintSignal]:
    signals: list[IntentConstraintSignal] = []
    if _NO_NETWORK.search(text):
        signals.append("explicit_no_network")
    if _NO_TOOLS.search(text):
        signals.append("explicit_no_tools")
    if _RESTRICTION.search(text):
        signals.append("explicit_restriction")
    return signals


def is_conceptual_request(text: str) -> bool:
    return _CONCEPTUAL_REQUEST.search((text or "").strip().lower()) is not None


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
    signals = recognize_intent_constraints(text)
    if approval_resume:
        return WorkspaceAgentRouteDecision(reason="approval_resume", constraint_signals=signals)
    if not text:
        return WorkspaceAgentRouteDecision(reason="empty_request")
    if has_history:
        return WorkspaceAgentRouteDecision(reason="conversation_context", constraint_signals=signals)
    if signals:
        return WorkspaceAgentRouteDecision(reason="explicit_constraint", constraint_signals=signals)
    if any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in _SIDE_EFFECT_PATTERNS):
        return WorkspaceAgentRouteDecision(reason="side_effect_or_write")
    # Discussing a domain is not a request to act within that domain.
    # Let the supervisor interpret these questions rather than invoking a tool
    # based only on words like "网站" or "文件".
    if is_conceptual_request(text):
        return WorkspaceAgentRouteDecision(reason="conceptual_request")

    workflow_match = _contains_any(text, _WORKFLOW_TERMS)
    knowledge_match = _contains_any(text, _KNOWLEDGE_TERMS)
    rpa_match = _contains_any(text, _RPA_TERMS)
    research_match = _contains_any(text, _RESEARCH_TERMS) and not rpa_match
    file_match = _contains_any(text, _FILE_TERMS)
    data_match = _contains_any(text, _DATA_TERMS)
    skill_match = _contains_any(text, _SKILL_TERMS)
    integration_match = _contains_any(text, _INTEGRATION_TERMS)

    matched_domains = sum(
        (
            workflow_match,
            knowledge_match,
            research_match,
            rpa_match,
            file_match,
            data_match,
            skill_match,
            integration_match,
        )
    )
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
    if rpa_match:
        return WorkspaceAgentRouteDecision(
            executionMode="specialist",
            targetAgent="rpa",
            needsReview=False,
            reason="single_domain_controlled_browser",
            confidence=0.97,
        )
    if file_match:
        return WorkspaceAgentRouteDecision(
            executionMode="specialist",
            targetAgent="file",
            needsReview=False,
            reason="single_domain_read_only",
            confidence=0.93,
        )
    if data_match:
        return WorkspaceAgentRouteDecision(
            executionMode="specialist",
            targetAgent="data",
            needsReview=False,
            reason="single_domain_read_only",
            confidence=0.92,
        )
    if skill_match or integration_match:
        return WorkspaceAgentRouteDecision(reason="specialist_requires_supervision")
    return WorkspaceAgentRouteDecision(reason="no_high_confidence_route")
