"""上下文预算：注入静态记忆、给超大工具结果做确定性截断。

两条职责都落在「即将发出的报文」上，不改图状态。

为什么截断而不是卸载到文件 + 分页回读
------------------------------------
早期版本把超大工具结果存进运行期工件表，正文换成指针，再提供一个
``read_agent_context`` 分页回读工具。这条路有三处成本，实测下来不值得：

1. 工件表要么进 checkpoint（历史每次变化，前缀缓存反复失效），要么就活不过
   中断恢复——两种都不对；
2. 回读工具必须进 ``AgentDefinition.tools``，等于给每个智能体永久加一个工具，
   而工具定义位于前缀最前端；
3. **每个工具本来就自带窄化参数**（``maxChars`` 等，默认 12000–20000 可调）。
   再叠一层分页回读是把同一件事做第二遍——模型重新用更窄的参数调一次即可，
   不需要第二套读取协议。

所以这里只做一件事：超过预算就留头留尾，中间明确标出省略了多少字符，并告诉模型
怎么拿全。截断是纯函数，同一份输入永远产生同一份字节，缓存稳定。

为什么不改状态
--------------
图状态保留完整工具结果：审计要看到真实产出，而不是被截断的版本。代价是每次模型
调用都重新截断一次——这是纯函数，字节完全一致，等于零额外成本。
"""

from __future__ import annotations

import hashlib
import json

from app.core.agent.engine import HookPatch, ModelCall, apply_patch
from app.core.agent.framework.middleware import AgentMiddleware

__all__ = ["ContextMiddleware"]

#: 注入的系统消息开头。用它识别「已经注入过」，也便于排查。
CONTEXT_MARKER = "<qianzhi_harness_context>"

#: 截断标记。占位长度可忽略，但必须稳定——它进报文。
_TRUNCATION = "\n\n[... 已省略 {omitted} / {total} 字符。需要完整内容时，请用更窄的参数重新调用该工具 ...]\n\n"


class ContextMiddleware(AgentMiddleware):
    """把上下文预算变成确定性补丁。

    ``memory`` / ``skills`` 是宿主已授权的静态内容：它们排在系统消息之后、且逐字节
    不变，所以属于缓存前缀的一部分，不会每轮重算。

    继承 ``AgentMiddleware`` 只为 Legacy 链路那条桥（``on_model_request``）能跑；
    判定逻辑只有 ``before_model`` 一份。Legacy 退役时把基类与桥一起删掉即可。
    """

    name = "context"
    harness_layer = "context"

    def __init__(self, *, memory: str = "", skills: dict[str, str] | None = None, max_tool_chars: int = 8000):
        # 0 表示不截断（部署可整体关掉这一层）；其余必须够大，否则标记本身占满预算。
        if max_tool_chars and max_tool_chars < 1000:
            raise ValueError("max_tool_chars must be 0 (disabled) or at least 1000")
        self.memory = memory
        self.skills = dict(skills or {})
        self.max_tool_chars = max_tool_chars
        self.configuration_key = hashlib.sha256(
            json.dumps([memory, self.skills, max_tool_chars], sort_keys=True).encode()
        ).hexdigest()
        self.binding_fingerprint = {"context": 1, "max_tool_chars": max_tool_chars}

    def before_model(self, call: ModelCall) -> HookPatch | None:
        contents: dict[int, str] = {}
        if self.max_tool_chars:
            for index, message in enumerate(call.messages):
                if message.get("role") != "tool":
                    continue
                content = message.get("content")
                if isinstance(content, str) and len(content) > self.max_tool_chars:
                    contents[index] = self._truncate(content)

        inserts: tuple[tuple[int, dict], ...] = ()
        prompt = self._prompt()
        if prompt:
            position = 1 if call.messages and call.messages[0].get("role") == "system" else 0
            inserts = ((position, {"role": "system", "content": CONTEXT_MARKER + "\n" + prompt}),)

        if not contents and not inserts:
            return None
        return HookPatch(contents=contents, inserts=inserts)

    async def on_model_request(self, context: dict, request: dict) -> dict:
        """Legacy 桥：同一份判定作用在同一个报文上，Legacy 退役时随之删除。"""
        call = ModelCall(messages=tuple(request.get("messages") or ()), tools=tuple(request.get("tools") or ()))
        patch = self.before_model(call)
        if patch is None or patch.empty:
            return request
        return {
            **request,
            "messages": apply_patch(
                call.messages,
                patch,
                with_content=lambda item, text: {**item, "content": text},
                make_message=dict,
            ),
        }

    def _prompt(self) -> str:
        parts = [part for part in (self.memory.strip(), self._skills_line()) if part]
        return "\n".join(parts)

    def _skills_line(self) -> str:
        if not self.skills:
            return ""
        return "可用技能：" + ", ".join(sorted(self.skills))

    def _truncate(self, content: str) -> str:
        marker = _TRUNCATION.format(omitted=len(content) - self.max_tool_chars, total=len(content))
        head = (self.max_tool_chars - len(marker)) * 7 // 10
        tail = self.max_tool_chars - len(marker) - head
        if head <= 0:
            raise ValueError("max_tool_chars is too small for the truncation marker")
        return content[:head] + marker + content[-tail:]
