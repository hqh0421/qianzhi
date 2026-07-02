"""Mock Provider：本地模拟输出，不消耗模型额度。"""

from app.libs.logging import get_logger
from app.core.model.provider import ModelResponse

logger = get_logger("model.mock")


class MockProvider:
    """Mock 模型 Provider，用于开发测试。"""

    async def chat_completion(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 80000,
        tools: list[dict] | None = None,
        response_format: dict | None = None,
        reasoning_effort: str | None = None,
        verbosity: str | None = None,
        thinking_level: str | None = None,
        previous_interaction_id: str | None = None,
    ) -> ModelResponse:
        user_content = ""
        for msg in messages:
            if msg["role"] == "user":
                user_content = msg["content"]
                break

        tokens = max(100, len(user_content) // 2)
        output = (
            f"## Mock 输出\n\n"
            f"模型：{model}\n\n"
            f"输入前 100 字：{user_content[:100]}\n\n"
            f"本地 Mock 模拟输出，不消耗真实额度。"
        )

        logger.info("Mock output: model=%s inputLen=%d tokens=%d", model, len(user_content), tokens)

        return ModelResponse(
            text=output,
            input_tokens=tokens,
            output_tokens=tokens,
            cost_cents=0,
        )
