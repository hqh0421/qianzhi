"""补齐悬空的工具调用：有 ``tool_calls`` 却没有对应结果的消息。

为什么必须有这一层
------------------
工具调用与结果必须成对出现，几乎所有 provider 都会在配对不完整时直接 400。而
「有调用没结果」在我们的链路上是**正常路径**，不是异常：

* 审批中断（``request_approval``）发生在工具内部，用户关掉页面后这次调用就永远
  没有结果；
* 用户主动中止、进程崩溃、预算耗尽，都会让图的 checkpoint 停在「模型已给出
  tool_calls、工具还没返回」的位置；
* 下一轮对话在同一 thread 上继续时，这段历史会被原样发给模型。

修复只在**本次请求**上做：图状态里的历史一字不改。原因有两条——审计要看到真实的
「这次调用没跑完」，而不是一条被悄悄补上的假结果；另外改写状态会让同一个 thread 的
历史每轮变化，前缀缓存反复失效。

补进去的内容刻意写成「没有产出」而不是编一个空结果：模型必须知道这次调用没发生，
否则它会把「空」当成事实继续推理，这比 400 更难查。
"""

from __future__ import annotations

from typing import Any

from qianzhi_harness.engine import HarnessHook, HookPatch, ModelCall

__all__ = ["PatchToolCallsMiddleware"]

#: 补出来的结果正文。不含任何业务事实，只陈述「没跑完」。
UNANSWERED_TOOL_NOTICE = (
    "This tool call did not complete and produced no output: the run was interrupted "
    "(approval pending, user abort, or process restart) before the tool returned. "
    "Nothing was executed or executed partially — do not treat this as an empty result. "
    "Re-issue the call if you still need it."
)


class PatchToolCallsMiddleware(HarnessHook):
    """在每次模型调用前，为缺失结果的工具调用补一条「未完成」结果。"""

    name = "patch_tool_calls"
    harness_layer = "repair"

    def before_model(self, call: ModelCall) -> HookPatch | None:
        messages = call.messages
        inserts: list[tuple[int, dict[str, Any]]] = []
        for index, message in enumerate(messages):
            if message.get("role") != "assistant":
                continue
            calls = message.get("tool_calls") or ()
            if not calls:
                continue
            # 结果只可能紧跟在助手消息之后；越过第一段工具消息就不再找了——更后面的
            # tool 消息属于另一轮，配上就意味着消息被伪造。
            cursor = index + 1
            answered: set[str] = set()
            while cursor < len(messages) and messages[cursor].get("role") == "tool":
                tool_call_id = messages[cursor].get("tool_call_id")
                if tool_call_id:
                    answered.add(str(tool_call_id))
                cursor += 1
            for item in calls:
                call_id = str(item.get("id") or "")
                if not call_id or call_id in answered:
                    continue
                function = item.get("function") or {}
                reply: dict[str, Any] = {"role": "tool"}
                if function.get("name"):
                    reply["name"] = function["name"]
                reply["tool_call_id"] = call_id
                reply["content"] = UNANSWERED_TOOL_NOTICE
                inserts.append((cursor, reply))
        if not inserts:
            return None
        return HookPatch(inserts=tuple(inserts))
