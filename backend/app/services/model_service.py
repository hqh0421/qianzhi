"""模型配置服务（对标 Dify Service 层：接收 session，不含 session 管理）。"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.repositories.model_repository import ModelConfigRepository
from app.core.model.provider import ModelResponse
from app.core.model.openai_provider import create_provider

logger = get_logger("service.model")


class ModelConfigService:
    """模型配置业务逻辑（session 由调用方注入）。"""

    def __init__(self, session: AsyncSession):
        self._repo = ModelConfigRepository(session)

    async def get_config(self, tenant_id: str | None = None):
        return await self._repo.get_latest(tenant_id)

    async def save_config(
        self,
        provider_id: str,
        base_url: str,
        model: str,
        api_key: str,
        temperature: float,
        max_tokens: int,
        tenant_id: str | None = None,
    ):
        existing = await self._repo.get_latest(tenant_id)
        if existing:
            logger.info("Updating existing config id=%s", existing.id)
            return await self._repo.update(
                existing, provider_id, base_url, model, api_key, temperature, max_tokens
            )
        logger.info("Creating new config provider=%s model=%s", provider_id, model)
        return await self._repo.create(
            provider_id, base_url, model, api_key, temperature, max_tokens, tenant_id
        )


async def test_model_connection(
    provider_id: str,
    base_url: str,
    model: str,
    api_key: str,
    temperature: float,
    max_tokens: int,
) -> tuple[bool, str]:
    """测试模型连接。返回 (是否成功, 消息)。不依赖 DB session。"""
    if provider_id == "mock":
        logger.info("Mock test: returning success")
        return True, "Mock 模式连接测试通过，不消耗真实额度。"

    if not api_key.strip():
        logger.warning("Test failed: missing API key for provider=%s", provider_id)
        return False, "缺少访问密钥。"

    provider = create_provider(provider_id, base_url, api_key)
    try:
        logger.info("Testing connection: provider=%s model=%s base_url=%s", provider_id, model, base_url)
        response: ModelResponse = await provider.chat_completion(
            model=model,
            messages=[{"role": "user", "content": "Hello, reply with one word."}],
            temperature=temperature,
            max_tokens=50,
        )
        logger.info("Test passed: model=%s", model)
        return True, f"连接测试通过。模型返回：{response.text[:100]}"
    except Exception as e:
        logger.error("Test failed: provider=%s error=%s", provider_id, str(e)[:200])
        return False, f"连接测试失败：{str(e)[:200]}"
