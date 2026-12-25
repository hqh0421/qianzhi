"""千智 SaaS 套餐与支付宝网页收款业务服务。"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.libs.logging import get_logger
from app.models.billing import (
    BillingNotifyEvent,
    BillingOrder,
    BillingRefund,
    WorkspacePlanEntitlement,
)
from app.services.alipay_client import (
    AlipayConfigError,
    AlipayRuntimeConfig,
    AlipayWebPayClient,
    describe_alipay_runtime_status,
    load_alipay_runtime_config,
    map_alipay_trade_status,
    verify_params_signature,
)

logger = get_logger("billing.service")

_AMOUNT_PATTERN = re.compile(r"^\d+(?:\.\d{1,2})?$")


@dataclass(frozen=True)
class SaasPlanSpec:
    code: str
    name: str
    description: str
    amount: Decimal
    duration_days: int
    credits: int
    features: tuple[str, ...]


SAAS_PLANS: dict[str, SaasPlanSpec] = {
    "credits_starter": SaasPlanSpec(
        code="credits_starter",
        name="轻量体验包（3,000 积分）",
        description="适合个人轻量验证与短期任务，一份积分打通千智全系 SaaS 产品",
        amount=Decimal("29.00"),
        duration_days=30,
        credits=3000,
        features=("含 3,000 通用算力积分", "全系 SaaS 产品通用", "30 天内有效，支持支付宝网页/扫码付款"),
    ),
    "credits_pro": SaasPlanSpec(
        code="credits_pro",
        name="标准算力包（12,000 积分）",
        description="适合高频业务使用与核心团队，含 20% 阶梯加赠，覆盖多工作流与文档解析",
        amount=Decimal("99.00"),
        duration_days=90,
        credits=12000,
        features=(
            "含 12,000 通用算力积分（加赠 20%）",
            "全系产品通用，支持多工作流与定时触发",
            "90 天内有效，到期后数据只读可导出",
        ),
    ),
    "credits_team": SaasPlanSpec(
        code="credits_team",
        name="团队算力包（40,000 积分）",
        description="面向企业协作的多成员工作区，含 33% 阶梯加赠，提供组织目录与操作审计",
        amount=Decimal("299.00"),
        duration_days=180,
        credits=40000,
        features=(
            "含 40,000 通用算力积分（加赠 33%）",
            "不限协作席位与完整审计日志",
            "180 天内有效，复购自动叠加余额与有效期",
        ),
    ),
}


def format_amount(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


def parse_positive_amount(raw: str | Decimal | float | int) -> Decimal:
    text = str(raw).strip()
    if not _AMOUNT_PATTERN.fullmatch(text):
        raise HTTPException(status_code=400, detail="金额格式不合法，需为最多两位小数的正数")
    try:
        amount = Decimal(text).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise HTTPException(status_code=400, detail="金额格式不合法") from exc
    if amount <= Decimal("0.00"):
        raise HTTPException(status_code=400, detail="金额必须大于 0")
    return amount


def _amount_equals(expected: Decimal, actual: str | None) -> bool:
    if actual is None:
        return False
    cleaned = str(actual).strip()
    if not _AMOUNT_PATTERN.fullmatch(cleaned):
        return False
    return expected.quantize(Decimal("0.01")) == Decimal(cleaned).quantize(Decimal("0.01"))


def _generate_out_trade_no() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return f"QZ{stamp}{uuid.uuid4().hex[:10].upper()}"


def _generate_out_request_no() -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return f"QZR{stamp}{uuid.uuid4().hex[:10].upper()}"


def _is_paid_trade_notification(params: dict[str, str]) -> bool:
    paid_status = params.get("trade_status") in {"TRADE_SUCCESS", "TRADE_FINISHED"}
    return (
        paid_status
        and not params.get("out_biz_no")
        and not params.get("gmt_refund")
        and not params.get("refund_fee")
    )


def _classify_notify_event(params: dict[str, str]) -> str:
    if _is_paid_trade_notification(params):
        return "PAYMENT"
    if params.get("out_biz_no") or params.get("gmt_refund") or params.get("refund_fee"):
        return "REFUND"
    if params.get("trade_status") == "TRADE_CLOSED":
        return "CLOSE"
    return "OTHER"


def _sanitize_notify_params(params: dict[str, str]) -> dict[str, str]:
    sanitized = dict(params)
    sanitized.pop("sign", None)
    return sanitized


def _serialize_order(order: BillingOrder, refunds: list[BillingRefund] | None = None) -> dict[str, Any]:
    return {
        "id": order.id,
        "workspace_id": order.workspace_id,
        "out_trade_no": order.out_trade_no,
        "trade_no": order.trade_no,
        "plan_code": order.plan_code,
        "subject": order.subject,
        "total_amount": format_amount(order.total_amount),
        "refunded_amount": format_amount(order.refunded_amount),
        "currency": order.currency,
        "status": order.status,
        "alipay_trade_status": order.alipay_trade_status,
        "entitlement_granted": order.entitlement_granted,
        "paid_at": order.paid_at.isoformat() if order.paid_at else None,
        "closed_at": order.closed_at.isoformat() if order.closed_at else None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "refunds": [
            {
                "id": r.id,
                "out_request_no": r.out_request_no,
                "refund_amount": format_amount(r.refund_amount),
                "refund_reason": r.refund_reason,
                "status": r.status,
                "fund_change": r.fund_change,
                "refunded_at": r.refunded_at.isoformat() if r.refunded_at else None,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in (refunds or [])
        ],
    }


class BillingService:
    """工作区订阅/套餐订单、查单、异步通知、退款与关单服务。"""

    def __init__(self, session: AsyncSession, client_factory=None):
        self.session = session
        self._client_factory = client_factory or (lambda cfg: AlipayWebPayClient(cfg))

    def _load_config_or_503(self) -> AlipayRuntimeConfig:
        try:
            return load_alipay_runtime_config()
        except AlipayConfigError as exc:
            raise HTTPException(status_code=503, detail=f"支付宝配置未就绪：{exc}") from exc

    async def get_overview(self, workspace_id: str) -> dict[str, Any]:
        entitlement = (
            await self.session.execute(
                select(WorkspacePlanEntitlement).where(WorkspacePlanEntitlement.workspace_id == workspace_id)
            )
        ).scalar_one_or_none()
        return {
            "plans": [
                {
                    "code": spec.code,
                    "name": spec.name,
                    "description": spec.description,
                    "amount": format_amount(spec.amount),
                    "duration_days": spec.duration_days,
                    "credits": spec.credits,
                    "features": list(spec.features),
                }
                for spec in SAAS_PLANS.values()
            ],
            "entitlement": {
                "workspace_id": workspace_id,
                "plan_code": entitlement.plan_code if entitlement else "free",
                "status": entitlement.status if entitlement else "ACTIVE",
                "credits_balance": entitlement.credits_balance if entitlement else 0,
                "expires_at": entitlement.expires_at.isoformat() if entitlement and entitlement.expires_at else None,
                "last_order_no": entitlement.last_order_no if entitlement else None,
            },
            "alipay": describe_alipay_runtime_status(),
        }

    async def list_orders(self, workspace_id: str) -> list[dict[str, Any]]:
        orders = (
            await self.session.execute(
                select(BillingOrder)
                .where(BillingOrder.workspace_id == workspace_id)
                .order_by(BillingOrder.created_at.desc())
                .limit(50)
            )
        ).scalars().all()
        if not orders:
            return []
        order_ids = [o.id for o in orders]
        refunds = (
            await self.session.execute(
                select(BillingRefund)
                .where(BillingRefund.order_id.in_(order_ids))
                .order_by(BillingRefund.created_at.desc())
            )
        ).scalars().all()
        refunds_by_order: dict[str, list[BillingRefund]] = {}
        for refund in refunds:
            refunds_by_order.setdefault(refund.order_id, []).append(refund)
        return [_serialize_order(order, refunds_by_order.get(order.id, [])) for order in orders]

    async def get_order(self, workspace_id: str, out_trade_no: str) -> dict[str, Any]:
        order = await self._require_workspace_order(workspace_id, out_trade_no)
        refunds = (
            await self.session.execute(
                select(BillingRefund)
                .where(BillingRefund.order_id == order.id)
                .order_by(BillingRefund.created_at.desc())
            )
        ).scalars().all()
        return _serialize_order(order, list(refunds))

    async def create_web_pay_order(self, *, workspace_id: str, user_id: str | None, plan_code: str) -> dict[str, Any]:
        spec = SAAS_PLANS.get(plan_code)
        if spec is None:
            raise HTTPException(status_code=400, detail=f"未知套餐：{plan_code}")

        config = self._load_config_or_503()
        out_trade_no = _generate_out_trade_no()
        order = BillingOrder(
            workspace_id=workspace_id,
            user_id=user_id,
            out_trade_no=out_trade_no,
            plan_code=spec.code,
            subject=spec.name,
            total_amount=spec.amount,
            refunded_amount=Decimal("0.00"),
            currency="CNY",
            status="PENDING_PAYMENT",
            app_id=config.app_id,
        )
        self.session.add(order)
        await self.session.commit()
        await self.session.refresh(order)

        client = self._client_factory(config)
        payment_html = await client.create_page_pay_form(
            out_trade_no=order.out_trade_no,
            total_amount=format_amount(order.total_amount),
            subject=order.subject,
        )
        return {
            "order": _serialize_order(order),
            "payment_html": payment_html,
            "return_url": config.return_url,
        }

    async def query_and_reconcile_order(self, workspace_id: str, out_trade_no: str) -> dict[str, Any]:
        order = await self._require_workspace_order(workspace_id, out_trade_no)
        config = self._load_config_or_503()
        return await self._reconcile_order_with_gateway(order, config)

    async def verify_sync_return(self, params: dict[str, str], workspace_id: str | None) -> dict[str, Any]:
        out_trade_no = (params.get("out_trade_no") or "").strip()
        if not out_trade_no:
            return {
                "verified": False,
                "has_params": False,
                "status": "NO_CONTEXT",
                "message": "未检测到支付回跳参数，订单状态以工作区账单与服务端查询为准。",
                "order": None,
            }

        config = self._load_config_or_503()
        sig_valid = bool(params.get("sign")) and verify_params_signature(params, config)
        app_id_matches = not params.get("app_id") or params.get("app_id") == config.app_id

        order = (
            await self.session.execute(select(BillingOrder).where(BillingOrder.out_trade_no == out_trade_no))
        ).scalar_one_or_none()
        if order is None:
            return {
                "verified": False,
                "has_params": True,
                "status": "NOT_FOUND",
                "message": "未找到对应商户订单。",
                "order": None,
            }

        # 未验签通过且无当前工作区归属时，禁止泄露或查询他人订单
        belongs_to_workspace = workspace_id is not None and order.workspace_id == workspace_id
        if not ((sig_valid and app_id_matches) or belongs_to_workspace):
            return {
                "verified": False,
                "has_params": True,
                "status": "UNVERIFIED",
                "message": "同步回跳签名校验未通过或无权查看该订单，请登录后在账单页查单。",
                "order": None,
            }

        # 前台回跳参数只作通知：以服务端向支付宝主动查单或已落库终态为准
        reconciled = await self._reconcile_order_with_gateway(order, config)
        order_data = reconciled["order"]
        if order_data["status"] == "PAID":
            msg = "支付结果已由服务端向支付宝查单确认成功，工作区权益已同步生效。"
        elif order_data["status"] == "PENDING_PAYMENT":
            msg = "支付结果正在确认中（尚未收到成功终态），请稍后点击重新查单。"
        elif order_data["status"] == "CLOSED":
            msg = "该交易已关闭。"
        else:
            msg = "暂未确认最终支付状态，请通过工作区账单主动查单确认。"

        return {
            "verified": True,
            "has_params": True,
            "status": order_data["status"],
            "message": msg,
            "order": order_data,
        }

    async def handle_async_notify(self, params: dict[str, str]) -> str:
        """处理支付宝异步 POST 表单通知，返回纯文本 'success' 或 'fail'。"""
        try:
            config = load_alipay_runtime_config()
        except AlipayConfigError:
            logger.warning("Alipay notify received before configuration is ready")
            return "fail"

        if params.get("app_id") != config.app_id:
            logger.warning("Alipay notify app_id mismatch", extra={"alipay_notify": _sanitize_notify_params(params)})
            return "fail"

        if not verify_params_signature(params, config):
            logger.warning(
                "Alipay notify signature check failed",
                extra={"alipay_notify": _sanitize_notify_params(params)},
            )
            return "fail"

        out_trade_no = (params.get("out_trade_no") or "").strip()
        notify_id = (params.get("notify_id") or "").strip()
        if not out_trade_no or not notify_id:
            logger.warning("Alipay notify missing out_trade_no or notify_id")
            return "fail"

        order = (
            await self.session.execute(select(BillingOrder).where(BillingOrder.out_trade_no == out_trade_no))
        ).scalar_one_or_none()
        if order is None:
            logger.warning("Alipay notify order not found: %s", out_trade_no)
            return "fail"

        if not self._notify_business_fields_match(order, params, config):
            logger.warning(
                "Alipay notify business check failed",
                extra={"alipay_notify": _sanitize_notify_params(params)},
            )
            return "fail"

        event = BillingNotifyEvent(
            notify_id=notify_id,
            out_trade_no=out_trade_no,
            trade_no=params.get("trade_no"),
            notify_type=params.get("notify_type"),
            trade_status=params.get("trade_status"),
            event_kind=_classify_notify_event(params),
            payload=_sanitize_notify_params(params),
        )
        self.session.add(event)
        try:
            await self.session.flush()
        except IntegrityError:
            await self.session.rollback()
            return "success"

        if _is_paid_trade_notification(params):
            await self._mark_order_paid_idempotently(
                order,
                trade_no=params.get("trade_no"),
                alipay_trade_status=params.get("trade_status") or "TRADE_SUCCESS",
                buyer_logon_id=params.get("buyer_logon_id"),
            )
        elif params.get("trade_status") == "TRADE_CLOSED" and order.status == "PENDING_PAYMENT":
            order.status = "CLOSED"
            order.alipay_trade_status = "TRADE_CLOSED"
            order.closed_at = datetime.now(UTC)

        await self.session.commit()
        return "success"

    async def close_order(self, workspace_id: str, out_trade_no: str) -> dict[str, Any]:
        order = await self._require_workspace_order(workspace_id, out_trade_no)
        if order.status in {"PAID", "PARTIALLY_REFUNDED", "REFUNDED"}:
            raise HTTPException(status_code=400, detail="已支付订单不能关单，请走退款流程")
        if order.status == "CLOSED":
            return {"order": await self.get_order(workspace_id, out_trade_no), "closed": True}

        config = self._load_config_or_503()
        client = self._client_factory(config)
        resp = await client.close_trade(out_trade_no=order.out_trade_no, trade_no=order.trade_no)
        if resp.get("code") != "10000":
            sub_code = resp.get("sub_code")
            if sub_code != "ACQ.TRADE_NOT_EXIST":
                raise HTTPException(
                    status_code=502,
                    detail=f"支付宝关单失败：{resp.get('sub_msg') or resp.get('msg') or sub_code}",
                )

        order.status = "CLOSED"
        order.alipay_trade_status = "TRADE_CLOSED"
        order.closed_at = datetime.now(UTC)
        await self.session.commit()
        return {"order": await self.get_order(workspace_id, out_trade_no), "closed": True}

    async def refund_order(
        self,
        *,
        workspace_id: str,
        out_trade_no: str,
        refund_amount: Decimal,
        refund_reason: str | None = None,
        out_request_no: str | None = None,
    ) -> dict[str, Any]:
        order = await self._require_workspace_order(workspace_id, out_trade_no)
        if order.status not in {"PAID", "PARTIALLY_REFUNDED"}:
            raise HTTPException(status_code=400, detail="当前订单状态不允许退款")

        existing_refund: BillingRefund | None = None
        if out_request_no:
            existing_refund = (
                await self.session.execute(
                    select(BillingRefund).where(BillingRefund.out_request_no == out_request_no)
                )
            ).scalar_one_or_none()
            if existing_refund is not None:
                if existing_refund.order_id != order.id or existing_refund.refund_amount != refund_amount:
                    raise HTTPException(status_code=400, detail="退款请求号与原退款单金额或订单不一致")
                if existing_refund.status == "REFUND_SUCCESS":
                    return {
                        "order": await self.get_order(workspace_id, out_trade_no),
                        "refund": {
                            "out_request_no": existing_refund.out_request_no,
                            "status": existing_refund.status,
                            "fund_change": existing_refund.fund_change,
                            "refund_amount": format_amount(existing_refund.refund_amount),
                        },
                    }

        if existing_refund is None:
            if order.refunded_amount + refund_amount > order.total_amount:
                raise HTTPException(status_code=400, detail="累计退款金额不能超过原订单实付金额")
            req_no = out_request_no or _generate_out_request_no()
            existing_refund = BillingRefund(
                order_id=order.id,
                workspace_id=workspace_id,
                out_trade_no=order.out_trade_no,
                out_request_no=req_no,
                refund_amount=refund_amount,
                refund_reason=refund_reason,
                status="PENDING",
            )
            self.session.add(existing_refund)
            await self.session.commit()
            await self.session.refresh(existing_refund)

        config = self._load_config_or_503()
        client = self._client_factory(config)
        resp = await client.refund_trade(
            out_trade_no=order.out_trade_no,
            trade_no=order.trade_no,
            refund_amount=format_amount(existing_refund.refund_amount),
            out_request_no=existing_refund.out_request_no,
            refund_reason=existing_refund.refund_reason,
        )
        if resp.get("code") != "10000":
            raise HTTPException(
                status_code=502,
                detail=f"支付宝退款受理失败：{resp.get('sub_msg') or resp.get('msg') or resp.get('sub_code')}",
            )

        fund_change = resp.get("fund_change")
        existing_refund.fund_change = fund_change
        if fund_change == "Y":
            await self._apply_refund_success_idempotently(order, existing_refund)
        await self.session.commit()

        return {
            "order": await self.get_order(workspace_id, out_trade_no),
            "refund": {
                "out_request_no": existing_refund.out_request_no,
                "status": existing_refund.status,
                "fund_change": existing_refund.fund_change,
                "refund_amount": format_amount(existing_refund.refund_amount),
            },
        }

    async def query_refund_status(self, workspace_id: str, out_trade_no: str, out_request_no: str) -> dict[str, Any]:
        order = await self._require_workspace_order(workspace_id, out_trade_no)
        refund = (
            await self.session.execute(
                select(BillingRefund).where(
                    BillingRefund.order_id == order.id,
                    BillingRefund.out_request_no == out_request_no,
                )
            )
        ).scalar_one_or_none()
        if refund is None:
            raise HTTPException(status_code=404, detail="退款记录不存在")

        config = self._load_config_or_503()
        client = self._client_factory(config)
        resp = await client.query_refund(
            out_trade_no=order.out_trade_no,
            trade_no=order.trade_no,
            out_request_no=refund.out_request_no,
        )
        if resp.get("code") != "10000":
            raise HTTPException(
                status_code=502,
                detail=f"退款查询失败：{resp.get('sub_msg') or resp.get('msg') or resp.get('sub_code')}",
            )

        refund_status = resp.get("refund_status")
        if refund_status == "REFUND_SUCCESS":
            await self._apply_refund_success_idempotently(order, refund)
            await self.session.commit()

        return {
            "order": await self.get_order(workspace_id, out_trade_no),
            "refund": {
                "out_request_no": refund.out_request_no,
                "status": refund.status,
                "alipay_refund_status": refund_status,
                "refund_amount": format_amount(refund.refund_amount),
            },
        }

    async def _require_workspace_order(self, workspace_id: str, out_trade_no: str) -> BillingOrder:
        order = (
            await self.session.execute(
                select(BillingOrder).where(
                    BillingOrder.workspace_id == workspace_id,
                    BillingOrder.out_trade_no == out_trade_no,
                )
            )
        ).scalar_one_or_none()
        if order is None:
            raise HTTPException(status_code=404, detail="订单不存在")
        return order

    async def _reconcile_order_with_gateway(
        self, order: BillingOrder, config: AlipayRuntimeConfig
    ) -> dict[str, Any]:
        client = self._client_factory(config)
        resp = await client.query_trade(out_trade_no=order.out_trade_no, trade_no=order.trade_no)
        code = resp.get("code")
        sub_code = resp.get("sub_code")

        if code == "10000":
            resp_out_trade_no = resp.get("out_trade_no")
            resp_total_amount = resp.get("total_amount")
            if resp_out_trade_no and resp_out_trade_no != order.out_trade_no:
                raise HTTPException(status_code=502, detail="支付宝查单返回订单号不一致")
            if resp_total_amount is not None and not _amount_equals(order.total_amount, str(resp_total_amount)):
                raise HTTPException(status_code=502, detail="支付宝查单返回金额与商户订单不一致")

            trade_status = resp.get("trade_status")
            mapped = map_alipay_trade_status(trade_status)
            order.alipay_trade_status = trade_status
            if resp.get("trade_no"):
                order.trade_no = resp.get("trade_no")
            if resp.get("buyer_logon_id"):
                order.buyer_logon_id = resp.get("buyer_logon_id")

            if mapped == "PAID":
                await self._mark_order_paid_idempotently(
                    order,
                    trade_no=resp.get("trade_no"),
                    alipay_trade_status=trade_status or "TRADE_SUCCESS",
                    buyer_logon_id=resp.get("buyer_logon_id"),
                )
            elif mapped == "CLOSED" and order.status == "PENDING_PAYMENT":
                order.status = "CLOSED"
                order.closed_at = datetime.now(UTC)
            elif mapped == "PENDING_PAYMENT" and order.status not in {
                "PAID",
                "PARTIALLY_REFUNDED",
                "REFUNDED",
                "CLOSED",
            }:
                order.status = "PENDING_PAYMENT"
            await self.session.commit()
        elif sub_code == "ACQ.TRADE_NOT_EXIST":
            # 用户尚未在收银台提交付款时支付宝可能返回交易不存在，保持 PENDING_PAYMENT，不报 500
            pass
        else:
            logger.warning("Alipay query_trade returned non-10000: code=%s sub_code=%s", code, sub_code)

        refunds = (
            await self.session.execute(
                select(BillingRefund)
                .where(BillingRefund.order_id == order.id)
                .order_by(BillingRefund.created_at.desc())
            )
        ).scalars().all()
        return {"order": _serialize_order(order, list(refunds)), "gateway_code": code, "gateway_sub_code": sub_code}

    def _notify_business_fields_match(
        self, order: BillingOrder, params: dict[str, str], config: AlipayRuntimeConfig
    ) -> bool:
        if params.get("app_id") != config.app_id:
            return False
        if params.get("out_trade_no") != order.out_trade_no:
            return False
        if not _amount_equals(order.total_amount, params.get("total_amount")):
            return False
        seller_id = params.get("seller_id")
        seller_email = params.get("seller_email")
        return bool(
            (config.seller_id and seller_id == config.seller_id)
            or (config.seller_email and seller_email == config.seller_email)
        )

    async def _mark_order_paid_idempotently(
        self,
        order: BillingOrder,
        *,
        trade_no: str | None,
        alipay_trade_status: str,
        buyer_logon_id: str | None,
    ) -> None:
        if order.status not in {"PARTIALLY_REFUNDED", "REFUNDED"}:
            order.status = "PAID"
        order.alipay_trade_status = alipay_trade_status
        if trade_no:
            order.trade_no = trade_no
        if buyer_logon_id:
            order.buyer_logon_id = buyer_logon_id
        if order.paid_at is None:
            order.paid_at = datetime.now(UTC)

        if order.entitlement_granted:
            return

        spec = SAAS_PLANS.get(order.plan_code)
        entitlement = (
            await self.session.execute(
                select(WorkspacePlanEntitlement).where(WorkspacePlanEntitlement.workspace_id == order.workspace_id)
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if entitlement is None:
            entitlement = WorkspacePlanEntitlement(
                workspace_id=order.workspace_id,
                plan_code="free",
                status="ACTIVE",
                credits_balance=0,
            )
            self.session.add(entitlement)

        if spec is not None:
            if spec.duration_days > 0:
                base_time = entitlement.expires_at if entitlement.expires_at and entitlement.expires_at > now else now
                entitlement.plan_code = spec.code
                entitlement.expires_at = base_time + timedelta(days=spec.duration_days)
            entitlement.credits_balance += spec.credits
            entitlement.last_order_no = order.out_trade_no

        order.entitlement_granted = True

    async def _apply_refund_success_idempotently(self, order: BillingOrder, refund: BillingRefund) -> None:
        if refund.status == "REFUND_SUCCESS":
            return
        refund.status = "REFUND_SUCCESS"
        refund.fund_change = "Y"
        refund.refunded_at = datetime.now(UTC)
        order.refunded_amount = (order.refunded_amount + refund.refund_amount).quantize(Decimal("0.01"))
        if order.refunded_amount >= order.total_amount:
            order.status = "REFUNDED"
        else:
            order.status = "PARTIALLY_REFUNDED"
