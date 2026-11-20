"""模型通道失败分类与退避重试（19/FR-3）验收。

provider 层已内建分类（`_is_retryable_error` + 指数退避，可重试=超时/网络/408/409/429/5xx；
不可重试=鉴权/参数/余额等）；本文件补齐分类矩阵与重试语义的测试证据：
①分类矩阵；②402 余额不足快速失败不重试；③可重试错误退避重试一次后成功。
"""

from __future__ import annotations

import httpx
import pytest

from app.core.model.openai_provider import _is_retryable_error, _retry_delay_ms


class _HttpxStatusError(httpx.HTTPStatusError):
    def __init__(self, status_code: int, headers: dict | None = None):
        request = httpx.Request("POST", "https://models.example/v1/chat/completions")
        response = httpx.Response(status_code, request=request, headers=headers or {})
        super().__init__(f"status {status_code}", request=request, response=response)


@pytest.mark.parametrize(
    ("error", "retryable"),
    [
        (httpx.ConnectTimeout("connect timeout"), True),
        (httpx.ReadTimeout("read timeout"), True),
        (httpx.ConnectError("connection refused"), True),
        (_HttpxStatusError(429), True),
        (_HttpxStatusError(503), True),
        (_HttpxStatusError(504), True),
        (_HttpxStatusError(401), False),
        (_HttpxStatusError(400), False),
        (_HttpxStatusError(402), False),
        (_HttpxStatusError(403), False),
        (_HttpxStatusError(422), False),
        (ValueError("bad payload"), False),
    ],
)
def test_retryable_error_classification_matrix(error, retryable):
    """可重试=超时/网络/408/429/5xx；不可重试=鉴权/参数/余额/编造。重试只发生在这一侧。"""
    verdict, _reason, _after = _is_retryable_error(error)
    assert verdict is retryable


def test_retry_after_header_is_honored():
    """上游显式 Retry-After 头优先于本地退避曲线。"""
    verdict, _reason, retry_after_ms = _is_retryable_error(_HttpxStatusError(429, {"Retry-After": "2"}))
    assert verdict is True
    assert retry_after_ms == 2000


def test_retry_delay_grows_and_is_capped():
    """指数退避：attempt 增大延迟增长，且有上限（不无限退避）。"""
    delays = [_retry_delay_ms(attempt, None) for attempt in range(1, 6)]
    assert delays[0] <= delays[-1]
    assert all(delay <= 30_000 for delay in delays)


def test_402_insufficient_balance_fails_fast():
    """余额不足（402）是配置性问题：分类为不可重试，一次失败即抛——
    v2.7 联调实测（小米 mimo 余额不足）曾按此路径快速失败。"""
    verdict, _reason, _after = _is_retryable_error(_HttpxStatusError(402))
    assert verdict is False


@pytest.mark.asyncio
async def test_retryable_error_recovers_on_next_attempt(monkeypatch):
    """行为级验收：首次 429、第二次成功——调用层退避重试后拿到结果（19/FR-3 ③）。

    打桩 `_do_request`（provider 内部 HTTP 通道），429 用真实 httpx 状态异常
    触发分类器；断言恰好两次请求、结果正确返回、不抛错。
    """
    import httpx

    from app.core.model.openai_provider import OpenAICompatibleProvider, _is_retryable_error

    provider = OpenAICompatibleProvider(
        base_url="https://models.example/v1", api_key="k", is_full_url=False
    )
    calls = {"n": 0}

    async def fake_create(**payload):
        calls["n"] += 1
        if calls["n"] == 1:
            # 真实形态的 429（走分类器路径）
            request = httpx.Request("POST", "https://models.example/v1/chat/completions")
            raise httpx.HTTPStatusError(
                "rate limited", request=request, response=httpx.Response(429, request=request)
            )
        return _FakeCompletion("recovered")

    monkeypatch.setattr(provider.client.chat.completions, "create", fake_create)
    # 压缩重试延迟（默认指数退避会拖慢测试）
    monkeypatch.setattr("app.core.model.openai_provider._retry_delay_ms", lambda attempt, retry_after: 1)

    result = await provider.chat_completion(model="m", messages=[{"role": "user", "content": "hi"}])
    assert calls["n"] == 2, f"首次 429 后必须恰好重试一次成功：{calls['n']}"
    assert result.text == "recovered"


@pytest.mark.asyncio
async def test_non_retryable_error_fails_fast_no_retry(monkeypatch):
    """行为级验收：401 快速失败——不重试，一次即抛（19/FR-3 ③）。"""
    import httpx

    from app.core.model.openai_provider import OpenAICompatibleProvider

    provider = OpenAICompatibleProvider(
        base_url="https://models.example/v1", api_key="bad", is_full_url=False
    )
    calls = {"n": 0}

    async def fake_create(**payload):
        calls["n"] += 1
        request = httpx.Request("POST", "https://models.example/v1/chat/completions")
        raise httpx.HTTPStatusError(
            "unauthorized", request=request, response=httpx.Response(401, request=request)
        )

    monkeypatch.setattr(provider.client.chat.completions, "create", fake_create)
    try:
        await provider.chat_completion(model="m", messages=[{"role": "user", "content": "hi"}])
    except RuntimeError:
        pass
    else:
        raise AssertionError("401 必须抛错")
    assert calls["n"] == 1, f"不可重试错误不得重试：{calls['n']}"


class _FakeCompletion:
    """OpenAI SDK 响应形态（属性访问）。"""

    def __init__(self, text: str):
        self.choices = [
            type("C", (), {"message": type("M", (), {"content": text, "tool_calls": None}), "finish_reason": "stop"})()
        ]
        self.usage = type("U", (), {"prompt_tokens": 5, "completion_tokens": 2})()

