import asyncio

from app.core.model.openai_provider import OpenAICompatibleProvider


class _Response:
    def raise_for_status(self):
        return None

    def json(self):
        return {
            "message": {"content": '{"candidates": []}'},
            "prompt_eval_count": 17,
            "eval_count": 6,
            "done_reason": "stop",
        }


class _Client:
    def __init__(self):
        self.calls = []

    async def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return _Response()

    async def aclose(self):
        return None


def test_ollama_native_provider_disables_thinking_and_preserves_json_mode():
    provider = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        provider_id="ollama",
    )
    original_client = provider.http_client
    fake_client = _Client()
    provider.http_client = fake_client

    async def run():
        try:
            return await provider.chat_completion(
                model="qwen3.5:9b",
                messages=[{"role": "user", "content": "Return JSON."}],
                temperature=0.0,
                max_tokens=128,
                response_format={"type": "json_object"},
            )
        finally:
            await original_client.aclose()

    response = asyncio.run(run())

    assert response.text == '{"candidates": []}'
    assert response.input_tokens == 17
    assert response.output_tokens == 6
    assert response.cost_cents == 0
    url, kwargs = fake_client.calls[0]
    assert url == "http://localhost:11434/api/chat"
    assert kwargs["json"]["think"] is False
    assert kwargs["json"]["format"] == "json"
    assert kwargs["json"]["options"]["num_predict"] == 128
