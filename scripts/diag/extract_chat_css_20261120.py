"""FR-1 chat CSS 抽离扫描/执行脚本（模块 20 技术方案 §3.1，一次性工具）。

用法：
  python -I scripts/diag/extract_chat_css_20261120.py scan   # 只打印分类摘要与边界选择器
  python -I scripts/diag/extract_chat_css_20261120.py apply  # 写出 chat.css 并改写 page.css

规则（对齐技术方案，纯搬移不改值）：
- 顶层块（规则/@media/@keyframes/独立注释）逐块分类：CHAT（对话区前缀）/ DEAD（盘点确认死码）/ KEEP。
- @media 混合块按内部规则拆分：chat 部分连同同名 media 头移入 chat.css，其余留在 page.css 原位。
- 独立注释跟随其后第一个块（移动则随行，删除则丢弃）。
- 不改任何声明内容；文件输出保持原始行序（chat.css 内部为原文件相对顺序）。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "frontend" / "app" / "page.css"
DST = ROOT / "frontend" / "app" / "chat.css"

CHAT_PREFIXES = (
    "chatMessage", "chatView", "chatModule", "chatExperience", "chatMainColumn", "chatMessages",
    "chatHistoryToggle", "chatInput", "chatToolbar", "chatSendCircle", "chatComposer", "chatGreeting",
    "chatSuggestions", "chatApproval", "chatAssistantAction", "chatTyping", "typingDot", "chatLanding",
    "thinking", "completedThinking", "generationStep", "generationSteps", "reasoningDraft",
    "liveGeneration", "messageBubble", "messageUser", "messageAssistant", "messageCitations",
    "copilot", "toolStep", "copilotTool", "hostedBrowser", "citation", "skillArtifact",
    "selectedSkill", "attachedFile", "attachedImage", "agentApproval", "uploadError",
    "browserTaskSteps", "chat-",
)
DEAD_PREFIXES = (
    "thinkingLine", "thinkingSteps", "thinkingStep ", "thinkingStep.", "thinkingStep:",
    "citationToggle", "citationList", "citationItem", "citationBadge", "citationBody",
    "citationMeta", "citationTitle", "citationSnippet", "citationDrawerLayer",
    "copilotReviewToggle", "copilotTopActions",
)


def selector_class(selector_text: str) -> str:
    """对一段选择器文本（可含逗号分隔多个选择器）分类：chat/dead/keep。"""
    text = selector_text.strip()
    if not text:
        return "keep"
    # 变量块按名归 chat（--chat- 前缀已在 CHAT_PREFIXES 覆盖 :root{--chat-…}）
    if "--chat-" in text:
        return "chat"
    parts = [p.strip() for p in text.split(",")]
    classes = [_one_class(p) for p in parts]
    if "dead" in classes:
        return "dead"
    if "chat" in classes:
        return "chat"
    return "keep"


def _one_class(selector: str) -> str:
    # 任意复合段命中即归类：覆盖层（.chatLanding .x / .withReferences .x）首段就带 chat 标记
    segments = re.split(r"[>+~\s]+", selector.strip()) if selector.strip() else []
    if ":not(.chatLanding" in selector or ".chatLanding" in selector or ".withReferences" in selector:
        return "chat"
    for raw in segments:
        core = re.sub(r"::?[a-zA-Z-]+\(|::?[a-zA-Z-]+$", "", raw)
        core = re.sub(r"\[.*?\]", "", core).lstrip(".#&")
        for prefix in DEAD_PREFIXES:
            if core.startswith(prefix.strip()) and prefix.strip():
                return "dead"
        for prefix in CHAT_PREFIXES:
            if core.startswith(prefix) or core.startswith("--chat-"):
                return "chat"
    return "keep"


def parse_blocks(lines: list[str]):
    """按顶层块切分：返回 [(kind, start, end, header_or_None)]。

    多行选择器列表（如 ``.a,\\n.b {``）与独立注释一样先挂 pending，归属下一块。
    """
    blocks = []
    i = 0
    n = len(lines)
    pending = 0  # pending 起始行（注释/自由行），随下一块走

    def depth_of(line: str) -> int:
        return line.count("{") - line.count("}")

    while i < n:
        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("/*"):
            j = i
            while j < n and "*/" not in lines[j]:
                j += 1
            j = min(j, n - 1)
            if pending == i:
                pending = i
            blocks.append(("comment", pending, j + 1, None) if pending < i else ("comment", i, j + 1, None))
            i = j + 1
            pending = i
            continue
        if "{" not in stripped and not stripped.startswith("@"):
            # 选择器列表的续行（无 {）：并入 pending，等 { 所在块一并处理
            if pending >= i:
                pending = i
            i += 1
            continue
        header = stripped
        start = pending if pending < i else i
        if header.startswith("@media"):
            kind = "media"
        elif header.startswith("@keyframes") or header.startswith("@-webkit-keyframes"):
            kind = "keyframes"
        else:
            kind = "rule"
        depth = depth_of(lines[i])
        j = i
        while depth > 0 and j + 1 < n:
            j += 1
            depth += depth_of(lines[j])
        blocks.append((kind, start, j + 1, header if kind in {"media", "keyframes"} else None))
        i = j + 1
        pending = i
    return blocks


def block_text(lines: list[str], start: int, end: int) -> str:
    return "".join(lines[start:end])


def classify_media(lines: list[str], start: int, end: int):
    """混合 @media 拆分：返回 (chat_lines, keep_lines)。media 头随 chat 部分复制。"""
    header = lines[start].rstrip("\r\n")
    indent = header[: len(header) - len(header.lstrip())]
    inner_chat: list[str] = []
    inner_keep: list[str] = []
    inner = parse_blocks(lines[start + 1 : end - 1])
    offset = start + 1
    for kind, s, e, _h in inner:
        sel_text = _inner_selector_text(lines[offset + s : offset + e])
        cls = selector_class(sel_text)
        seg = block_text(lines, offset + s, offset + e)
        (inner_chat if cls in {"chat", "dead"} else inner_keep).append(seg)
    chat = f"{indent}@media{''.join(header.split('@media')[1:])}{{\n" if "{" not in header else header + "\n"
    out_chat = (chat + "".join(inner_chat) + f"{indent}}}\n") if inner_chat else []
    out_keep = (header + "\n" + "".join(inner_keep) + f"{indent}}}\n") if inner_keep else []
    return out_chat, out_keep


def _inner_selector_text(seg_lines: list[str]) -> str:
    """块的选择器全文（多行选择器列表拼接到 { 前为止）。"""
    parts: list[str] = []
    for line in seg_lines:
        s = line.strip()
        if not s or s.startswith("/*"):
            continue
        if "{" in s:
            parts.append(s.split("{")[0])
            break
        parts.append(s)
    return " ".join(p.strip() for p in parts if p)


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "scan"
    raw = SRC.read_bytes().decode("utf-8")
    lines = raw.splitlines(keepends=True)
    blocks = parse_blocks(lines)

    chat_out: list[str] = []
    keep_out: list[str] = []
    stats = {"chat": 0, "dead": 0, "keep": 0, "comment_moved": 0}
    pending_comment: list[str] = []
    borderlines: list[str] = []

    for idx, (kind, s, e, header) in enumerate(blocks):
        seg_lines = lines[s:e]
        seg = block_text(lines, s, e)
        if kind == "comment":
            pending_comment.append(seg)
            continue
        if kind in {"media"}:
            chat_part, keep_part = classify_media(lines, s, e)
            if chat_part:
                chat_out.extend(pending_comment)
                chat_out.extend(chat_part)
                stats["comment_moved"] += len(pending_comment)
                stats["chat"] += e - s
            if keep_part:
                keep_out.extend([] if chat_part else pending_comment)
                keep_out.extend(keep_part)
                stats["keep"] += e - s
            pending_comment = []
            continue
        sel_text = header if header else _inner_selector_text(seg_lines)
        cls = selector_class(sel_text) if kind in {"rule", "keyframes"} else "keep"
        if kind == "keyframes" and "typing" in sel_text:
            cls = "chat"
        if cls == "dead":
            stats["dead"] += e - s
            pending_comment = []
            continue
        if cls == "chat":
            chat_out.extend(pending_comment)
            chat_out.append(seg)
            stats["comment_moved"] += len(pending_comment)
            stats["chat"] += e - s
            pending_comment = []
        else:
            keep_out.extend(pending_comment)
            keep_out.append(seg)
            stats["keep"] += e - s
            pending_comment = []
            if kind == "rule" and idx < len(blocks) and len(borderlines) < 40:
                sel = sel_text.strip()
                if sel and not sel.startswith(("@", ":root")):
                    borderlines.append(sel)

    keep_out.extend(pending_comment)

    def balanced(text: str) -> bool:
        return text.count("{") == text.count("}")

    report = [
        f"blocks={len(blocks)}",
        f"chat_lines={stats['chat']} dead_lines={stats['dead']} keep_lines={stats['keep']}",
        f"chat.css_lines={len(''.join(chat_out).splitlines())} page.css_after={len(''.join(keep_out).splitlines())}",
        f"balanced(chat)={balanced(''.join(chat_out))} balanced(keep)={balanced(''.join(keep_out))}",
    ]
    if mode == "scan":
        print("\n".join(report))
        print("---- KEEP 边界选择器（前 40 个，人工核对是否误留） ----")
        for sel in borderlines:
            print(sel[:110])
        return
    if not (balanced("".join(chat_out)) and balanced("".join(keep_out))):
        print("BALANCE CHECK FAILED, abort, nothing written")
        sys.exit(1)
    header_note = (
        "/* ============================================================\n"
        " * Agent 对话区样式（模块 20 FR-1：自 page.css 等价抽离）\n"
        " * 规格基线：dsh 圆角阶梯/发丝线（见 doc/tech/frontend/AGENT_CHAT_UX_REDESIGN.md）\n"
        " * 令牌化进行中：新写/改写规则一律使用 --chat-* 令牌\n"
        " * ============================================================ */\n\n"
    )
    DST.write_text(header_note + "".join(chat_out), encoding="utf-8", newline="")
    SRC.write_text("".join(keep_out), encoding="utf-8", newline="")
    print("\n".join(report))
    print(f"written: {DST.name} + {SRC.name} updated")


if __name__ == "__main__":
    main()
