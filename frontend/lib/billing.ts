import { apiGet, apiPost } from '@/lib/api'

export interface SaasPlan {
  code: string
  name: string
  description: string
  amount: string
  duration_days: number
  credits: number
  features: string[]
}

export interface WorkspaceEntitlement {
  workspace_id: string
  plan_code: string
  status: string
  credits_balance: number
  expires_at: string | null
  last_order_no: string | null
}

export interface AlipayRuntimeStatus {
  env: string
  configured: boolean
  config_error: string | null
  app_id_masked: string | null
  gateway_url: string
  return_url: string
  notify_configured: boolean
}

export interface BillingOverview {
  plans: SaasPlan[]
  entitlement: WorkspaceEntitlement
  alipay: AlipayRuntimeStatus
}

export interface BillingRefundRecord {
  id: string
  out_request_no: string
  refund_amount: string
  refund_reason: string | null
  status: string
  fund_change: string | null
  refunded_at: string | null
  created_at: string | null
}

export interface BillingOrder {
  id: string
  workspace_id: string
  out_trade_no: string
  trade_no: string | null
  plan_code: string
  subject: string
  total_amount: string
  refunded_amount: string
  currency: string
  status: string
  alipay_trade_status: string | null
  entitlement_granted: boolean
  paid_at: string | null
  closed_at: string | null
  created_at: string | null
  refunds: BillingRefundRecord[]
}

export interface CreateWebPayResult {
  order: BillingOrder
  payment_html: string
  return_url: string
}

export interface ReturnVerifyResult {
  verified: boolean
  has_params: boolean
  status: string
  message: string
  order: BillingOrder | null
}

export function fetchBillingOverview(): Promise<BillingOverview> {
  return apiGet<BillingOverview>('/billing/plans')
}

export function fetchBillingOrders(): Promise<{ items: BillingOrder[] }> {
  return apiGet<{ items: BillingOrder[] }>('/billing/orders')
}

export function createWebPayOrder(planCode: string): Promise<CreateWebPayResult> {
  return apiPost<CreateWebPayResult>('/billing/orders/web-pay', { plan_code: planCode })
}

export function queryBillingOrder(outTradeNo: string): Promise<{ order: BillingOrder }> {
  return apiPost<{ order: BillingOrder }>(`/billing/orders/${encodeURIComponent(outTradeNo)}/query`, {})
}

export function closeBillingOrder(outTradeNo: string): Promise<{ order: BillingOrder; closed: boolean }> {
  return apiPost<{ order: BillingOrder; closed: boolean }>(`/billing/orders/${encodeURIComponent(outTradeNo)}/close`, {})
}

export function refundBillingOrder(
  outTradeNo: string,
  payload: { refund_amount: string; refund_reason?: string; out_request_no?: string },
): Promise<{ order: BillingOrder; refund: Record<string, unknown> }> {
  return apiPost<{ order: BillingOrder; refund: Record<string, unknown> }>(
    `/billing/orders/${encodeURIComponent(outTradeNo)}/refund`,
    payload,
  )
}

export function queryBillingRefund(
  outTradeNo: string,
  outRequestNo: string,
): Promise<{ order: BillingOrder; refund: Record<string, unknown> }> {
  return apiPost<{ order: BillingOrder; refund: Record<string, unknown> }>(
    `/billing/orders/${encodeURIComponent(outTradeNo)}/refunds/${encodeURIComponent(outRequestNo)}/query`,
    {},
  )
}

export function verifyAlipayReturn(params: Record<string, string>): Promise<ReturnVerifyResult> {
  return apiPost<ReturnVerifyResult>('/billing/alipay/return-verify', { params }, { auth: 'optional' })
}

/**
 * 渲染并自动提交支付宝返回的 HTML <form> 表单。
 * 严禁将 paymentHtml 直接赋值给 window.location.href。
 */
export function submitAlipayPaymentForm(paymentHtml: string): void {
  const container = document.createElement('div')
  container.style.position = 'fixed'
  container.style.inset = '0'
  container.style.zIndex = '9999'
  container.style.background = '#ffffff'
  container.style.display = 'flex'
  container.style.alignItems = 'center'
  container.style.justifyContent = 'center'
  container.style.fontFamily = 'system-ui, -apple-system, sans-serif'
  container.style.color = '#0f172a'

  const hint = document.createElement('p')
  hint.textContent = '正在跳转至支付宝收银台，请稍候…'
  container.appendChild(hint)

  const formHost = document.createElement('div')
  formHost.innerHTML = paymentHtml
  container.appendChild(formHost)
  document.body.appendChild(container)

  const form = formHost.querySelector('form')
  if (!form) {
    container.remove()
    throw new Error('支付表单解析失败，未找到可提交的 form 元素')
  }
  form.submit()
}
