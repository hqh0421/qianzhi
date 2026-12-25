"""支付宝 AI 付（Vibe Pay · AI 网页应用收款）SDK 适配器与配置加载器。"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.domain.AlipayTradeCloseModel import AlipayTradeCloseModel
from alipay.aop.api.domain.AlipayTradeFastpayRefundQueryModel import AlipayTradeFastpayRefundQueryModel
from alipay.aop.api.domain.AlipayTradePagePayModel import AlipayTradePagePayModel
from alipay.aop.api.domain.AlipayTradeQueryModel import AlipayTradeQueryModel
from alipay.aop.api.domain.AlipayTradeRefundModel import AlipayTradeRefundModel
from alipay.aop.api.request.AlipayTradeCloseRequest import AlipayTradeCloseRequest
from alipay.aop.api.request.AlipayTradeFastpayRefundQueryRequest import AlipayTradeFastpayRefundQueryRequest
from alipay.aop.api.request.AlipayTradePagePayRequest import AlipayTradePagePayRequest
from alipay.aop.api.request.AlipayTradeQueryRequest import AlipayTradeQueryRequest
from alipay.aop.api.request.AlipayTradeRefundRequest import AlipayTradeRefundRequest
from alipay.aop.api.util import SignatureUtils

from app.config import settings
from app.libs.logging import get_logger

logger = get_logger("billing.alipay")

SANDBOX_GATEWAY_URL = "https://openapi-sandbox.dl.alipaydev.com/gateway.do"
PRODUCTION_GATEWAY_URL = "https://openapi.alipay.com/gateway.do"
DEFAULT_RETURN_PATH = "/billing/alipay/return"
_PLACEHOLDER_HOSTS = {"your-domain.com", "example.com", "example.org", "example.net"}


class AlipayConfigError(RuntimeError):
    """支付宝支付配置缺失或不合法。"""


class AlipayGatewayError(RuntimeError):
    """支付宝网关调用或响应解析失败。"""

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        sub_code: str | None = None,
        sub_msg: str | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.sub_code = sub_code
        self.sub_msg = sub_msg


@dataclass(frozen=True)
class AlipayRuntimeConfig:
    """脱敏边界内的支付宝运行时配置（严禁打印密钥字段）。"""

    env: str
    app_id: str
    app_private_key: str
    alipay_public_key: str
    gateway_url: str
    seller_id: str
    seller_email: str
    return_url: str
    notify_url: str | None
    config_source: str


def _project_root() -> Path:
    # backend/app/services/alipay_client.py -> parents[3] == 仓库根目录 d:\AI\Qianzhi
    return Path(__file__).resolve().parents[3]


def _validate_http_url(url: str, field_name: str) -> str:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise AlipayConfigError(f"{field_name} 必须是合法的 HTTP(S) 地址")
    host = (parsed.hostname or "").lower()
    if host in _PLACEHOLDER_HOSTS:
        raise AlipayConfigError(f"{field_name} 不能使用占位域名: {host}")
    return cleaned


def _resolve_return_url() -> str:
    raw = settings.alipay_return_url.strip()
    if not raw:
        raw = f"{settings.app_public_url.rstrip('/')}{DEFAULT_RETURN_PATH}"
    return _validate_http_url(raw, "ALIPAY_RETURN_URL")


def _resolve_notify_url() -> str | None:
    raw = settings.alipay_notify_url.strip()
    if not raw:
        return None
    return _validate_http_url(raw, "ALIPAY_NOTIFY_URL")


def load_alipay_runtime_config() -> AlipayRuntimeConfig:
    """按当前环境确定性加载支付宝配置；缺失或格式非法时立即失败，不回退示例值。"""
    env = settings.alipay_env.strip().lower()
    return_url = _resolve_return_url()
    notify_url = _resolve_notify_url()

    if env == "sandbox":
        configured_path = settings.alipay_sandbox_config_path.strip()
        sandbox_path = (
            Path(configured_path).resolve()
            if configured_path
            else (_project_root() / ".alipay-sandbox.json")
        )
        if not sandbox_path.exists() or not sandbox_path.is_file() or sandbox_path.is_symlink():
            raise AlipayConfigError(f"沙箱配置文件不存在或不可用: {sandbox_path.name}")
        try:
            data = json.loads(sandbox_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise AlipayConfigError("沙箱配置文件 JSON 解析失败") from exc

        app_ids = data.get("appIds") or []
        if not isinstance(app_ids, list) or not app_ids:
            raise AlipayConfigError("沙箱配置文件缺少 appIds[0]")
        app_entry = app_ids[0]
        app_id = str(app_entry.get("appId") or "").strip()
        # Python SDK 固定使用 PKCS#1 原文 appPrivatePkcsKey，不做格式转换或 PEM 包装
        app_private_key = str(app_entry.get("appPrivatePkcsKey") or "").strip()
        alipay_public_key = str(app_entry.get("alipayPublicKey") or "").strip()

        partner = (data.get("sandboxAccounts") or {}).get("partner") or {}
        seller_id = str(partner.get("userId") or "").strip()
        seller_email = str(partner.get("email") or "").strip()

        if not app_id or not app_private_key or not alipay_public_key or not seller_id:
            raise AlipayConfigError("沙箱配置文件缺少 appId / appPrivatePkcsKey / alipayPublicKey / seller_id")

        gateway_url = settings.alipay_gateway_url.strip() or SANDBOX_GATEWAY_URL
        return AlipayRuntimeConfig(
            env="sandbox",
            app_id=app_id,
            app_private_key=app_private_key,
            alipay_public_key=alipay_public_key,
            gateway_url=gateway_url,
            seller_id=seller_id,
            seller_email=seller_email,
            return_url=return_url,
            notify_url=notify_url,
            config_source=sandbox_path.name,
        )

    if env == "production":
        app_id = settings.alipay_app_id.strip()
        app_private_key = settings.alipay_app_private_key.strip()
        alipay_public_key = settings.alipay_public_key.strip()
        seller_id = settings.alipay_seller_id.strip()
        seller_email = settings.alipay_seller_email.strip()
        if not app_id or not app_private_key or not alipay_public_key or not (seller_id or seller_email):
            raise AlipayConfigError("生产环境缺少 ALIPAY_APP_ID / 私钥 / 支付宝公钥 / 商户 seller_id")
        gateway_url = settings.alipay_gateway_url.strip() or PRODUCTION_GATEWAY_URL
        return AlipayRuntimeConfig(
            env="production",
            app_id=app_id,
            app_private_key=app_private_key,
            alipay_public_key=alipay_public_key,
            gateway_url=gateway_url,
            seller_id=seller_id,
            seller_email=seller_email,
            return_url=return_url,
            notify_url=notify_url,
            config_source="env",
        )

    raise AlipayConfigError(f"不支持的 ALIPAY_ENV: {env}")


def describe_alipay_runtime_status() -> dict[str, Any]:
    """返回脱敏后的支付环境状态，供前端设置页展示（绝不包含密钥或密码）。"""
    env = settings.alipay_env.strip().lower()
    try:
        cfg = load_alipay_runtime_config()
        return {
            "env": cfg.env,
            "configured": True,
            "config_error": None,
            "app_id_masked": f"{cfg.app_id[:4]}****{cfg.app_id[-4:]}" if len(cfg.app_id) > 8 else cfg.app_id,
            "gateway_url": cfg.gateway_url,
            "return_url": cfg.return_url,
            "notify_configured": cfg.notify_url is not None,
        }
    except AlipayConfigError as exc:
        return {
            "env": env,
            "configured": False,
            "config_error": str(exc),
            "app_id_masked": None,
            "gateway_url": SANDBOX_GATEWAY_URL if env == "sandbox" else PRODUCTION_GATEWAY_URL,
            "return_url": f"{settings.app_public_url.rstrip('/')}{DEFAULT_RETURN_PATH}",
            "notify_configured": bool(settings.alipay_notify_url.strip()),
        }


def map_alipay_trade_status(trade_status: str | None) -> str:
    """将支付宝交易状态显式映射为本地订单业务状态。"""
    return {
        "TRADE_SUCCESS": "PAID",
        "TRADE_FINISHED": "PAID",
        "WAIT_BUYER_PAY": "PENDING_PAYMENT",
        "TRADE_CLOSED": "CLOSED",
    }.get((trade_status or "").strip(), "UNKNOWN")


def verify_params_signature(params: dict[str, str], config: AlipayRuntimeConfig) -> bool:
    """使用 alipay-sdk-python 官方 SignatureUtils 执行 RSA2 验签，绝无跳过旁路。"""
    sign = (params.get("sign") or "").strip()
    sign_type = (params.get("sign_type") or "RSA2").strip()
    if not sign or sign_type != "RSA2":
        return False

    unsigned = {k: v for k, v in params.items() if k not in {"sign", "sign_type"} and v is not None and v != ""}
    if not unsigned:
        return False
    try:
        sign_content = SignatureUtils.get_sign_content(unsigned)
        return bool(SignatureUtils.verify_with_rsa(config.alipay_public_key, sign_content.encode("utf-8"), sign))
    except Exception:
        logger.warning("Alipay RSA2 signature verification raised exception")
        return False


class AlipayWebPayClient:
    """封装 alipay.trade.page.pay 与统一收单通用接口。"""

    def __init__(self, config: AlipayRuntimeConfig):
        self.config = config
        sdk_config = AlipayClientConfig(sandbox_debug=False)
        sdk_config.server_url = config.gateway_url
        sdk_config.app_id = config.app_id
        sdk_config.app_private_key = config.app_private_key
        sdk_config.alipay_public_key = config.alipay_public_key
        sdk_config.charset = "utf-8"
        sdk_config.sign_type = "RSA2"
        self._client = DefaultAlipayClient(alipay_client_config=sdk_config)

    async def create_page_pay_form(self, *, out_trade_no: str, total_amount: str, subject: str) -> str:
        """生成电脑/H5网页支付自动提交 HTML 表单（必须使用 page_execute）。"""

        def _invoke() -> str:
            request = AlipayTradePagePayRequest()
            request.return_url = self.config.return_url
            if self.config.notify_url:
                request.notify_url = self.config.notify_url

            model = AlipayTradePagePayModel()
            model.out_trade_no = out_trade_no
            model.total_amount = total_amount
            model.subject = subject
            model.product_code = "FAST_INSTANT_TRADE_PAY"
            request.biz_model = model
            return self._client.page_execute(request, http_method="POST")

        return await asyncio.to_thread(_invoke)

    async def query_trade(
        self,
        *,
        out_trade_no: str | None = None,
        trade_no: str | None = None,
    ) -> dict[str, Any]:
        """主动查询交易状态（alipay.trade.query）。"""

        def _invoke() -> dict[str, Any]:
            request = AlipayTradeQueryRequest()
            model = AlipayTradeQueryModel()
            if trade_no:
                model.trade_no = trade_no
            if out_trade_no:
                model.out_trade_no = out_trade_no
            request.biz_model = model
            raw = self._client.execute(request)
            data = json.loads(raw) if isinstance(raw, str) else raw
            return data.get("alipay_trade_query_response", data)

        return await asyncio.to_thread(_invoke)

    async def refund_trade(
        self,
        *,
        out_trade_no: str | None = None,
        trade_no: str | None = None,
        refund_amount: str,
        out_request_no: str,
        refund_reason: str | None = None,
    ) -> dict[str, Any]:
        """发起交易退款（alipay.trade.refund）。"""

        def _invoke() -> dict[str, Any]:
            request = AlipayTradeRefundRequest()
            model = AlipayTradeRefundModel()
            if trade_no:
                model.trade_no = trade_no
            if out_trade_no:
                model.out_trade_no = out_trade_no
            model.refund_amount = refund_amount
            model.out_request_no = out_request_no
            if refund_reason:
                model.refund_reason = refund_reason
            request.biz_model = model
            raw = self._client.execute(request)
            data = json.loads(raw) if isinstance(raw, str) else raw
            return data.get("alipay_trade_refund_response", data)

        return await asyncio.to_thread(_invoke)

    async def query_refund(
        self,
        *,
        out_trade_no: str | None = None,
        trade_no: str | None = None,
        out_request_no: str,
    ) -> dict[str, Any]:
        """查询退款结果（alipay.trade.fastpay.refund.query）。"""

        def _invoke() -> dict[str, Any]:
            request = AlipayTradeFastpayRefundQueryRequest()
            model = AlipayTradeFastpayRefundQueryModel()
            if trade_no:
                model.trade_no = trade_no
            if out_trade_no:
                model.out_trade_no = out_trade_no
            model.out_request_no = out_request_no
            request.biz_model = model
            raw = self._client.execute(request)
            data = json.loads(raw) if isinstance(raw, str) else raw
            return data.get("alipay_trade_fastpay_refund_query_response", data)

        return await asyncio.to_thread(_invoke)

    async def close_trade(
        self,
        *,
        out_trade_no: str | None = None,
        trade_no: str | None = None,
    ) -> dict[str, Any]:
        """关闭未付款交易（alipay.trade.close）。"""

        def _invoke() -> dict[str, Any]:
            request = AlipayTradeCloseRequest()
            model = AlipayTradeCloseModel()
            if trade_no:
                model.trade_no = trade_no
            if out_trade_no:
                model.out_trade_no = out_trade_no
            request.biz_model = model
            raw = self._client.execute(request)
            data = json.loads(raw) if isinstance(raw, str) else raw
            return data.get("alipay_trade_close_response", data)

        return await asyncio.to_thread(_invoke)
