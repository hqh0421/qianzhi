"""千智 SaaS 支付宝 AI 付（Vibe Pay · 网页收款）定向单测。"""

from __future__ import annotations

import base64
import json
from decimal import Decimal
from pathlib import Path

import pytest
from alipay.aop.api.util import SignatureUtils
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa as crypto_rsa
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.models.base import Base
from app.models.billing import (
    BillingNotifyEvent,
    BillingOrder,
    BillingRefund,
    WorkspacePlanEntitlement,
)
from app.services.alipay_client import (
    AlipayConfigError,
    AlipayWebPayClient,
    load_alipay_runtime_config,
)
from app.services.billing_service import BillingService


def _generate_rsa_pair() -> tuple[str, str]:
    key = crypto_rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    ).decode()
    priv_raw = "".join(line for line in priv_pem.splitlines() if not line.startswith("-----"))

    pub_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    pub_raw = "".join(line for line in pub_pem.splitlines() if not line.startswith("-----"))
    return priv_raw, pub_raw


def _write_sandbox_json(path: Path, *, app_id: str, priv_pkcs1: str, alipay_pub: str, seller_id: str) -> None:
    payload = {
        "appIds": [
            {
                "appId": app_id,
                "appPrivateKey": "UNUSED_PKCS8_IN_PYTHON",
                "appPrivatePkcsKey": priv_pkcs1,
                "appPublicKey": alipay_pub,
                "alipayPublicKey": alipay_pub,
            }
        ],
        "sandboxAccounts": {
            "partner": {"userId": seller_id, "email": "partner@sandbox.alipay.com"},
            "user": {"userId": "20881021", "email": "buyer@sandbox.alipay.com"},
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


class _FakeGatewayClient:
    def __init__(self, config):
        self.config = config
        self.real_client = AlipayWebPayClient(config)
        self.query_response: dict = {
            "code": "10000",
            "msg": "Success",
            "out_trade_no": "",
            "trade_no": "202612182200140001",
            "trade_status": "TRADE_SUCCESS",
            "total_amount": "99.00",
            "buyer_logon_id": "138****0000",
        }
        self.refund_response: dict = {
            "code": "10000",
            "msg": "Success",
            "fund_change": "Y",
            "refund_fee": "50.00",
        }
        self.refund_query_response: dict = {
            "code": "10000",
            "msg": "Success",
            "refund_status": "REFUND_SUCCESS",
            "refund_amount": "50.00",
        }
        self.close_response: dict = {"code": "10000", "msg": "Success"}

    async def create_page_pay_form(self, *, out_trade_no: str, total_amount: str, subject: str) -> str:
        return await self.real_client.create_page_pay_form(
            out_trade_no=out_trade_no,
            total_amount=total_amount,
            subject=subject,
        )

    async def query_trade(self, *, out_trade_no: str | None = None, trade_no: str | None = None) -> dict:
        resp = dict(self.query_response)
        if resp.get("code") == "10000" and not resp.get("out_trade_no"):
            resp["out_trade_no"] = out_trade_no
        return resp

    async def refund_trade(self, **kwargs) -> dict:
        return dict(self.refund_response)

    async def query_refund(self, **kwargs) -> dict:
        return dict(self.refund_query_response)

    async def close_trade(self, **kwargs) -> dict:
        return dict(self.close_response)


@pytest.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    billing_tables = [
        BillingOrder.__table__,
        BillingNotifyEvent.__table__,
        BillingRefund.__table__,
        WorkspacePlanEntitlement.__table__,
    ]
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=billing_tables))
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def sandbox_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    app_priv, app_pub = _generate_rsa_pair()
    alipay_priv, alipay_pub = _generate_rsa_pair()
    sandbox_file = tmp_path / ".alipay-sandbox.json"
    _write_sandbox_json(
        sandbox_file,
        app_id="2021000123456789",
        priv_pkcs1=app_priv,
        alipay_pub=alipay_pub,
        seller_id="2088102199999999",
    )
    monkeypatch.setattr(settings, "alipay_env", "sandbox")
    monkeypatch.setattr(settings, "alipay_sandbox_config_path", str(sandbox_file))
    monkeypatch.setattr(settings, "alipay_notify_url", "")
    monkeypatch.setattr(settings, "alipay_return_url", "")
    monkeypatch.setattr(settings, "app_public_url", "http://localhost:3000")
    return {
        "sandbox_file": sandbox_file,
        "alipay_priv": alipay_priv,
        "app_pub": app_pub,
        "app_id": "2021000123456789",
        "seller_id": "2088102199999999",
    }


def _sign_params(params: dict[str, str], priv_pkcs1: str) -> dict[str, str]:
    unsigned = {k: v for k, v in params.items() if k not in {"sign", "sign_type"} and v != ""}
    content = SignatureUtils.get_sign_content(unsigned)
    sig = SignatureUtils.sign_with_rsa2(priv_pkcs1, content, "utf-8")
    if isinstance(sig, bytes):
        sig = base64.b64encode(sig).decode()
    return {**params, "sign_type": "RSA2", "sign": sig}


def test_sandbox_config_loader_fails_when_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "alipay_env", "sandbox")
    monkeypatch.setattr(settings, "alipay_sandbox_config_path", str(tmp_path / "missing.json"))
    with pytest.raises(AlipayConfigError):
        load_alipay_runtime_config()


def test_real_project_sandbox_json_mapping(monkeypatch: pytest.MonkeyPatch):
    repo_sandbox = Path(__file__).resolve().parents[2] / ".alipay-sandbox.json"
    if not repo_sandbox.exists():
        pytest.skip("仓库根 .alipay-sandbox.json 不存在")
    monkeypatch.setattr(settings, "alipay_env", "sandbox")
    monkeypatch.setattr(settings, "alipay_sandbox_config_path", "")
    cfg = load_alipay_runtime_config()
    raw = json.loads(repo_sandbox.read_text(encoding="utf-8"))
    assert cfg.app_id == raw["appIds"][0]["appId"]
    assert cfg.app_private_key == raw["appIds"][0]["appPrivatePkcsKey"]
    assert cfg.alipay_public_key == raw["appIds"][0]["alipayPublicKey"]


@pytest.mark.asyncio
async def test_create_web_pay_order_generates_page_execute_form(db_session, sandbox_env):
    svc = BillingService(db_session)
    res = await svc.create_web_pay_order(workspace_id="ws-1", user_id="u-1", plan_code="credits_pro")
    assert res["order"]["status"] == "PENDING_PAYMENT"
    assert res["order"]["total_amount"] == "99.00"
    assert res["return_url"] == "http://localhost:3000/billing/alipay/return"
    assert "<form" in res["payment_html"]
    assert "alipay.trade.page.pay" in res["payment_html"]
    assert "notify_url" not in res["payment_html"]


@pytest.mark.asyncio
async def test_async_notify_verify_idempotency_and_refund_guard(db_session, sandbox_env):
    svc = BillingService(db_session)
    created = await svc.create_web_pay_order(workspace_id="ws-1", user_id="u-1", plan_code="credits_pro")
    out_trade_no = created["order"]["out_trade_no"]

    # 1. 验签失败 -> fail
    bad_params = {
        "notify_id": "n-bad",
        "app_id": sandbox_env["app_id"],
        "out_trade_no": out_trade_no,
        "trade_no": "202612180001",
        "trade_status": "TRADE_SUCCESS",
        "total_amount": "99.00",
        "seller_id": sandbox_env["seller_id"],
        "sign_type": "RSA2",
        "sign": "invalid-signature",
    }
    assert await svc.handle_async_notify(bad_params) == "fail"

    # 2. 金额不匹配 -> fail
    tampered = _sign_params(
        {
            "notify_id": "n-tampered",
            "app_id": sandbox_env["app_id"],
            "out_trade_no": out_trade_no,
            "trade_no": "202612180001",
            "trade_status": "TRADE_SUCCESS",
            "total_amount": "0.01",
            "seller_id": sandbox_env["seller_id"],
        },
        sandbox_env["alipay_priv"],
    )
    assert await svc.handle_async_notify(tampered) == "fail"

    # 3. 退款通知带有 out_biz_no -> 不得标记为 PAID
    refund_notify = _sign_params(
        {
            "notify_id": "n-refund-1",
            "app_id": sandbox_env["app_id"],
            "out_trade_no": out_trade_no,
            "trade_no": "202612180001",
            "trade_status": "TRADE_SUCCESS",
            "total_amount": "99.00",
            "refund_fee": "10.00",
            "out_biz_no": "R001",
            "seller_id": sandbox_env["seller_id"],
        },
        sandbox_env["alipay_priv"],
    )
    assert await svc.handle_async_notify(refund_notify) == "success"
    order_mid = await svc.get_order("ws-1", out_trade_no)
    assert order_mid["status"] == "PENDING_PAYMENT"

    # 4. 合法付款成功通知 + 重复投递幂等
    good_notify = _sign_params(
        {
            "notify_id": "n-pay-1",
            "app_id": sandbox_env["app_id"],
            "out_trade_no": out_trade_no,
            "trade_no": "202612180001",
            "trade_status": "TRADE_SUCCESS",
            "total_amount": "99.00",
            "seller_id": sandbox_env["seller_id"],
        },
        sandbox_env["alipay_priv"],
    )
    assert await svc.handle_async_notify(good_notify) == "success"
    assert await svc.handle_async_notify(good_notify) == "success"

    order_paid = await svc.get_order("ws-1", out_trade_no)
    assert order_paid["status"] == "PAID"
    assert order_paid["entitlement_granted"] is True

    entitlement = (
        await db_session.execute(
            select(WorkspacePlanEntitlement).where(WorkspacePlanEntitlement.workspace_id == "ws-1")
        )
    ).scalar_one()
    assert entitlement.plan_code == "credits_pro"
    assert entitlement.credits_balance == 12000

    events = (
        await db_session.execute(select(BillingNotifyEvent).where(BillingNotifyEvent.notify_id == "n-pay-1"))
    ).scalars().all()
    assert len(events) == 1


@pytest.mark.asyncio
async def test_query_reconcile_refund_and_close(db_session, sandbox_env):
    fake_holder: dict[str, _FakeGatewayClient] = {}

    def _factory(cfg):
        if "client" not in fake_holder:
            fake_holder["client"] = _FakeGatewayClient(cfg)
        return fake_holder["client"]

    svc = BillingService(db_session, client_factory=_factory)
    created = await svc.create_web_pay_order(workspace_id="ws-2", user_id="u-2", plan_code="credits_pro")
    out_trade_no = created["order"]["out_trade_no"]

    # 交易不存在时保持 PENDING_PAYMENT，不抛 500
    fake_holder["client"].query_response = {"code": "40004", "sub_code": "ACQ.TRADE_NOT_EXIST"}
    res_pending = await svc.query_and_reconcile_order("ws-2", out_trade_no)
    assert res_pending["order"]["status"] == "PENDING_PAYMENT"

    # 主动查单返回 TRADE_SUCCESS -> 标记 PAID 并幂等授予权益
    fake_holder["client"].query_response = {
        "code": "10000",
        "out_trade_no": out_trade_no,
        "trade_no": "202612189999",
        "trade_status": "TRADE_SUCCESS",
        "total_amount": "99.00",
    }
    res_paid = await svc.query_and_reconcile_order("ws-2", out_trade_no)
    assert res_paid["order"]["status"] == "PAID"
    assert res_paid["order"]["entitlement_granted"] is True

    # 超额退款被拦截
    with pytest.raises(HTTPException) as exc_info:
        await svc.refund_order(workspace_id="ws-2", out_trade_no=out_trade_no, refund_amount=Decimal("100.00"))
    assert exc_info.value.status_code == 400

    # fund_change=N 时保持 PENDING，再用相同 out_request_no 查询退款推进为 PARTIALLY_REFUNDED
    fake_holder["client"].refund_response = {"code": "10000", "fund_change": "N"}
    rf_pending = await svc.refund_order(
        workspace_id="ws-2",
        out_trade_no=out_trade_no,
        refund_amount=Decimal("50.00"),
        out_request_no="REQ-1",
    )
    assert rf_pending["refund"]["status"] == "PENDING"
    assert rf_pending["order"]["status"] == "PAID"

    rf_query = await svc.query_refund_status("ws-2", out_trade_no, "REQ-1")
    assert rf_query["refund"]["status"] == "REFUND_SUCCESS"
    assert rf_query["order"]["status"] == "PARTIALLY_REFUNDED"
    assert rf_query["order"]["refunded_amount"] == "50.00"

    # 新建未支付订单可正常关单
    order2 = await svc.create_web_pay_order(workspace_id="ws-2", user_id="u-2", plan_code="credits_starter")
    closed = await svc.close_order("ws-2", order2["order"]["out_trade_no"])
    assert order2["order"]["total_amount"] == "29.00"
    assert closed["order"]["status"] == "CLOSED"


@pytest.mark.asyncio
async def test_sync_return_prevents_forged_access(db_session, sandbox_env):
    def _factory(cfg):
        return _FakeGatewayClient(cfg)

    svc = BillingService(db_session, client_factory=_factory)
    created = await svc.create_web_pay_order(workspace_id="ws-owner", user_id="u-1", plan_code="credits_pro")
    out_trade_no = created["order"]["out_trade_no"]

    # 无参数 -> 安全中性态
    no_ctx = await svc.verify_sync_return({}, None)
    assert no_ctx["status"] == "NO_CONTEXT"

    # 未登录且签名伪造 -> 禁止查询他人订单
    forged = await svc.verify_sync_return({"out_trade_no": out_trade_no, "sign": "bad", "sign_type": "RSA2"}, None)
    assert forged["verified"] is False
    assert forged["status"] == "UNVERIFIED"
    assert forged["order"] is None

    # 合法回跳签名 -> 触发服务端查单并返回权威状态
    valid_return = _sign_params(
        {
            "app_id": sandbox_env["app_id"],
            "out_trade_no": out_trade_no,
            "trade_no": "202612188888",
            "total_amount": "99.00",
        },
        sandbox_env["alipay_priv"],
    )
    verified = await svc.verify_sync_return(valid_return, None)
    assert verified["verified"] is True
    assert verified["order"]["status"] == "PAID"
    db_order = (
        await db_session.execute(select(BillingOrder).where(BillingOrder.out_trade_no == out_trade_no))
    ).scalar_one()
    assert db_order.status == "PAID"
