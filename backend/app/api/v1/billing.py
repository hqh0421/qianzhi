"""千智 SaaS 套餐与支付宝 AI 付（Vibe Pay · 网页收款）API 路由。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Cookie, Depends, Header, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.identity import (
    ACCESS_COOKIE,
    WORKSPACE_COOKIE,
    WorkspaceContext,
    current_workspace_context,
    get_session,
    require_csrf_token,
)
from app.config import settings
from app.services import identity_service
from app.services.billing_service import BillingService, parse_positive_amount

router = APIRouter(dependencies=[Depends(current_workspace_context)])
public_router = APIRouter()


class WebPayOrderCreateBody(BaseModel):
    plan_code: str = Field(..., min_length=1, max_length=64)


class RefundOrderBody(BaseModel):
    refund_amount: str | float | int
    refund_reason: str | None = Field(default=None, max_length=256)
    out_request_no: str | None = Field(default=None, max_length=64)


class ReturnVerifyBody(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)


@router.get("/plans")
async def get_billing_overview(
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    return await BillingService(session).get_overview(context.workspace_id)


@router.get("/orders")
async def list_billing_orders(
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    items = await BillingService(session).list_orders(context.workspace_id)
    return {"items": items}


@router.post("/orders/web-pay", dependencies=[Depends(require_csrf_token)])
async def create_web_pay_order(
    body: WebPayOrderCreateBody,
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    return await BillingService(session).create_web_pay_order(
        workspace_id=context.workspace_id,
        user_id=context.user.id if context.user else None,
        plan_code=body.plan_code,
    )


@router.get("/orders/{out_trade_no}")
async def get_billing_order(
    out_trade_no: str,
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    return await BillingService(session).get_order(context.workspace_id, out_trade_no)


@router.post("/orders/{out_trade_no}/query", dependencies=[Depends(require_csrf_token)])
async def query_billing_order(
    out_trade_no: str,
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    return await BillingService(session).query_and_reconcile_order(context.workspace_id, out_trade_no)


@router.post("/orders/{out_trade_no}/close", dependencies=[Depends(require_csrf_token)])
async def close_billing_order(
    out_trade_no: str,
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    return await BillingService(session).close_order(context.workspace_id, out_trade_no)


@router.post("/orders/{out_trade_no}/refund", dependencies=[Depends(require_csrf_token)])
async def refund_billing_order(
    out_trade_no: str,
    body: RefundOrderBody,
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    amount = parse_positive_amount(body.refund_amount)
    return await BillingService(session).refund_order(
        workspace_id=context.workspace_id,
        out_trade_no=out_trade_no,
        refund_amount=amount,
        refund_reason=body.refund_reason,
        out_request_no=body.out_request_no,
    )


@router.post("/orders/{out_trade_no}/refunds/{out_request_no}/query", dependencies=[Depends(require_csrf_token)])
async def query_billing_refund(
    out_trade_no: str,
    out_request_no: str,
    context: WorkspaceContext = Depends(current_workspace_context),
    session: AsyncSession = Depends(get_session),
):
    return await BillingService(session).query_refund_status(context.workspace_id, out_trade_no, out_request_no)


@public_router.post("/alipay/notify")
async def alipay_async_notify(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """支付宝服务器异步通知入口（POST application/x-www-form-urlencoded）。"""
    form = await request.form()
    params = {str(k): str(v) for k, v in form.items()}
    result_text = await BillingService(session).handle_async_notify(params)
    return PlainTextResponse(content=result_text)


@public_router.post("/alipay/return-verify")
async def alipay_return_verify(
    body: ReturnVerifyBody,
    x_workspace_id: str | None = Header(None, alias="X-Workspace-ID"),
    workspace_cookie: str | None = Cookie(None, alias=WORKSPACE_COOKIE),
    authorization: str | None = Header(None),
    access_cookie: str | None = Cookie(None, alias=ACCESS_COOKIE),
    session: AsyncSession = Depends(get_session),
):
    """校验前端同步回跳参数并通过服务端向支付宝主动查单确认结果。"""
    workspace_id: str | None = None
    if not settings.auth_enabled:
        workspace_id = "default"
    else:
        token = None
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
        elif access_cookie:
            token = access_cookie
        candidate_ws = (x_workspace_id or workspace_cookie or "").strip()
        if token and candidate_ws:
            try:
                user = await identity_service.current_user_from_token(session, token)
                await identity_service.require_member(session, user.id, candidate_ws)
                workspace_id = candidate_ws
            except Exception:
                workspace_id = None

    str_params = {str(k): str(v) for k, v in body.params.items() if v is not None}
    return await BillingService(session).verify_sync_return(str_params, workspace_id)
