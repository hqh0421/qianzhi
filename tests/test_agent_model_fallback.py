"""Regression tests for agent model fallback and empty responses."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


class OpenAICompatibleProviderToolChoiceTest(unittest.IsolatedAsyncioTestCase):
    async def test_non_streaming_tools_default_to_auto(self):
        from app.core.model.openai_provider import OpenAICompatibleProvider

        create = AsyncMock(
            return_value=SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="直接回答", tool_calls=None),
                        finish_reason="stop",
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2),
            )
        )
        provider = OpenAICompatibleProvider("https://example.com/v1", "test-key")
        provider.client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )

        response = await provider.chat_completion(
            model="test-model",
            messages=[{"role": "user", "content": "你好"}],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "search",
                        "description": "搜索",
                        "parameters": {"type": "object", "properties": {}},
                    },
                }
            ],
        )

        self.assertEqual(response.text, "直接回答")
        self.assertEqual(create.await_args.kwargs["tool_choice"], "auto")


class AgentRuntimeEmptyResponseTest(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def _model_config():
        return SimpleNamespace(
            provider_id="openai",
            base_url="https://example.com/v1",
            api_key="test-key",
            is_full_url=False,
            temperature=0.3,
            max_tokens=1000,
        )

    @staticmethod
    def _empty_result():
        return "", {"prompt": 10, "completion": 0, "total": 10}, None, "tool_calls"

    async def test_stream_failure_empty_fallback_retries_once(self):
        from app.core.agent.runtime import AgentRuntime

        runtime = AgentRuntime()
        runtime._abortable_chat = AsyncMock(side_effect=RuntimeError("network unavailable"))
        runtime._call_model = AsyncMock(
            side_effect=[
                self._empty_result(),
                ("重试后的正常回复", {"prompt": 11, "completion": 4, "total": 15}, None, "stop"),
            ]
        )
        provider = SimpleNamespace(chat_completion_stream=True, is_full_url=False)

        with patch("app.core.agent.runtime.create_provider", return_value=provider):
            content, tokens, tool_calls, finish_reason = await runtime._call_model_streaming(
                [{"role": "user", "content": "你好"}],
                "test-model",
                self._model_config(),
                tools=[{"type": "function", "function": {"name": "search"}}],
            )

        self.assertEqual(content, "重试后的正常回复")
        self.assertEqual(tokens, {"prompt": 21, "completion": 4, "total": 25})
        self.assertIsNone(tool_calls)
        self.assertEqual(finish_reason, "stop")
        self.assertEqual(runtime._call_model.await_count, 2)

    async def test_repeated_empty_fallback_raises_diagnostic_error(self):
        from app.core.agent.runtime import AgentRuntime

        runtime = AgentRuntime()
        runtime._abortable_chat = AsyncMock(side_effect=RuntimeError("network unavailable"))
        runtime._call_model = AsyncMock(side_effect=[self._empty_result(), self._empty_result()])
        provider = SimpleNamespace(chat_completion_stream=True, is_full_url=False)

        with patch("app.core.agent.runtime.create_provider", return_value=provider):
            with self.assertRaisesRegex(RuntimeError, "模型连续返回空响应"):
                await runtime._call_model_streaming(
                    [{"role": "user", "content": "你好"}],
                    "test-model",
                    self._model_config(),
                    tools=[{"type": "function", "function": {"name": "search"}}],
                )

        self.assertEqual(runtime._call_model.await_count, 2)

    def test_runtime_fallback_is_user_facing_chinese(self):
        from app.core.agent.runtime import AgentRuntime

        content = AgentRuntime()._fallback_content([], [])

        self.assertEqual(content, "模型未返回有效内容，请稍后重试。")
        self.assertNotIn("Agent run completed", content)


if __name__ == "__main__":
    unittest.main()
