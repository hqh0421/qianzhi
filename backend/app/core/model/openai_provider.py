"""OpenAI 兼容 Provider：支持 DeepSeek、OpenAI、硅基流动等兼容 API。"""

import time

import httpx

from app.libs.logging import get_logger
from app.core.model.provider import ModelResponse

logger = get_logger("model.openai")


class OpenAICompatibleProvider:
    """OpenAI 兼容接口 Provider。"""

    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    async def chat_completion(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 1600,
    ) -> ModelResponse:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }

        logger.info("Model call: url=%s model=%s msgs=%d temp=%.1f maxTokens=%d", url, model, len(messages), temperature, max_tokens)
        started = time.time()

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
                response = await client.post(url, json=payload, headers=headers)
                duration_ms = (time.time() - started) * 1000

                if response.status_code != 200:
                    logger.error(
                        "Model call failed: status=%d duration=%.1fms body=%s",
                        response.status_code, duration_ms, response.text[:300],
                    )
                    response.raise_for_status()

                data = response.json()
        except httpx.TimeoutException as e:
            duration_ms = (time.time() - started) * 1000
            logger.error("Model call timeout: duration=%.1fms error=%r", duration_ms, e)
            raise
        except httpx.HTTPError as e:
            duration_ms = (time.time() - started) * 1000
            logger.error("Model call http error: duration=%.1fms error=%r", duration_ms, e)
            raise

        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)

        logger.info(
            "Model call done: model=%s inputTokens=%d outputTokens=%d duration=%.1fms",
            model, input_tokens, output_tokens, duration_ms,
        )
        logger.debug("Model output (first 200 chars): %s", content[:200])

        return ModelResponse(
            text=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_cents=None,
        )


def create_provider(provider_id: str, base_url: str, api_key: str):
    """工厂函数：根据 provider_id 创建对应的 Provider 实例。"""
    if provider_id == "mock":
        from app.core.model.mock_provider import MockProvider
        logger.info("Creating MockProvider")
        return MockProvider()

    logger.info("Creating OpenAICompatibleProvider base_url=%s", base_url)
    return OpenAICompatibleProvider(base_url=base_url, api_key=api_key)
