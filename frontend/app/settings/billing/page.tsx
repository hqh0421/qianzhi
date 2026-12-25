'use client'

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, RefreshCw } from 'lucide-react'
import {
  closeBillingOrder,
  createWebPayOrder,
  fetchBillingOrders,
  fetchBillingOverview,
  queryBillingOrder,
  queryBillingRefund,
  refundBillingOrder,
  submitAlipayPaymentForm,
  type BillingOrder,
  type BillingOverview,
} from '@/lib/billing'
import './page.css'

const STATUS_LABELS: Record<string, string> = {
  PENDING_PAYMENT: '待支付',
  PAID: '已支付',
  CLOSED: '已关闭',
  PARTIALLY_REFUNDED: '部分退款',
  REFUNDED: '已全额退款',
  UNKNOWN: '状态未知',
}

export default function BillingSettingsPage() {
  const [overview, setOverview] = useState<BillingOverview | null>(null)
  const [orders, setOrders] = useState<BillingOrder[]>([])
  const [loading, setLoading] = useState(true)
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [refundTarget, setRefundTarget] = useState<string | null>(null)
  const [refundAmount, setRefundAmount] = useState('')
  const [refundReason, setRefundReason] = useState('用户申请退款')

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [ov, ord] = await Promise.all([fetchBillingOverview(), fetchBillingOrders()])
      setOverview(ov)
      setOrders(ord.items)
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载套餐与订单信息失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadData()
  }, [loadData])

  const handlePay = async (planCode: string) => {
    setBusyKey(`pay:${planCode}`)
    setError(null)
    setNotice(null)
    try {
      const res = await createWebPayOrder(planCode)
      submitAlipayPaymentForm(res.payment_html)
    } catch (err) {
      setError(err instanceof Error ? err.message : '创建支付宝网页订单失败')
      setBusyKey(null)
    }
  }

  const handleQueryOrder = async (outTradeNo: string) => {
    setBusyKey(`query:${outTradeNo}`)
    setError(null)
    setNotice(null)
    try {
      const res = await queryBillingOrder(outTradeNo)
      setNotice(`订单 ${res.order.out_trade_no} 最新状态：${STATUS_LABELS[res.order.status] ?? res.order.status}`)
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : '查询订单失败')
    } finally {
      setBusyKey(null)
    }
  }

  const handleCloseOrder = async (outTradeNo: string) => {
    setBusyKey(`close:${outTradeNo}`)
    setError(null)
    setNotice(null)
    try {
      await closeBillingOrder(outTradeNo)
      setNotice(`订单 ${outTradeNo} 已关闭`)
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : '关闭订单失败')
    } finally {
      setBusyKey(null)
    }
  }

  const openRefundBox = (order: BillingOrder) => {
    const remaining = Math.max(0, Number(order.total_amount) - Number(order.refunded_amount))
    setRefundTarget(order.out_trade_no)
    setRefundAmount(remaining.toFixed(2))
    setRefundReason('工作区套餐退款')
  }

  const handleRefundSubmit = async (outTradeNo: string) => {
    setBusyKey(`refund:${outTradeNo}`)
    setError(null)
    setNotice(null)
    try {
      const res = await refundBillingOrder(outTradeNo, {
        refund_amount: refundAmount,
        refund_reason: refundReason,
      })
      setNotice(`退款请求 ${String(res.refund.out_request_no ?? '')} 已处理，当前状态：${String(res.refund.status ?? '')}`)
      setRefundTarget(null)
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : '退款请求失败')
    } finally {
      setBusyKey(null)
    }
  }

  const handleQueryRefund = async (outTradeNo: string, outRequestNo: string) => {
    setBusyKey(`rquery:${outRequestNo}`)
    setError(null)
    setNotice(null)
    try {
      const res = await queryBillingRefund(outTradeNo, outRequestNo)
      setNotice(`退款单 ${outRequestNo} 状态：${String(res.refund.alipay_refund_status ?? res.refund.status ?? '')}`)
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : '退款查询失败')
    } finally {
      setBusyKey(null)
    }
  }

  return (
    <main className="billingPage">
      <div className="billingContainer">
        <div className="billingTopBar">
          <Link className="billingBackLink" href="/">
            <ArrowLeft size={16} />
            返回工作台
          </Link>
          <button className="billingBtn" type="button" onClick={() => void loadData()} disabled={loading}>
            <RefreshCw size={14} />
            刷新状态
          </button>
        </div>

        <header className="billingHeader">
          <h1>工作区套餐与支付宝 AI 付</h1>
          <p>通过支付宝网页收款（Vibe Pay）购买套餐或算力包；支付结果以服务端验签通知或主动查单为准。</p>
        </header>

        {error && <div className="billingBanner billingBannerError">{error}</div>}
        {notice && <div className="billingBanner billingBannerInfo">{notice}</div>}

        {overview && (
          <section className="billingCard">
            <div className="billingSummaryGrid">
              <div>
                <div className="billingMetricLabel">当前套餐</div>
                <div className="billingMetricValue">{overview.entitlement.plan_code}</div>
              </div>
              <div>
                <div className="billingMetricLabel">算力余额</div>
                <div className="billingMetricValue">{overview.entitlement.credits_balance.toLocaleString()}</div>
              </div>
              <div>
                <div className="billingMetricLabel">支付宝环境</div>
                <div className="billingMetricValue">
                  {overview.alipay.env === 'sandbox' ? '沙箱模式' : '生产模式'}
                  {overview.alipay.configured ? '（已就绪）' : '（待配置）'}
                </div>
              </div>
              <div>
                <div className="billingMetricLabel">公网异步通知</div>
                <div className="billingMetricValue">
                  {overview.alipay.notify_configured ? '已配置' : '未配置（主动查单兜底）'}
                </div>
              </div>
            </div>
            {overview.alipay.config_error && (
              <p style={{ marginTop: 12, marginBottom: 0, color: '#b45309', fontSize: 13 }}>
                配置提示：{overview.alipay.config_error}
              </p>
            )}
          </section>
        )}

        <section className="billingPlansGrid">
          {(overview?.plans ?? []).map((plan) => (
            <article key={plan.code} className="billingPlanCard">
              <div>
                <h2 className="billingPlanName">{plan.name}</h2>
                <p className="billingPlanDesc">{plan.description}</p>
                <div className="billingPlanPrice">¥{plan.amount}</div>
                <ul className="billingPlanFeatures">
                  {plan.features.map((feat) => (
                    <li key={feat}>{feat}</li>
                  ))}
                </ul>
              </div>
              <button
                type="button"
                className="billingBtn billingBtnPrimary"
                disabled={busyKey !== null || !overview?.alipay.configured}
                onClick={() => void handlePay(plan.code)}
              >
                {busyKey === `pay:${plan.code}` ? '正在跳转支付宝…' : '支付宝网页支付'}
              </button>
            </article>
          ))}
        </section>

        <section className="billingCard">
          <h2 style={{ marginTop: 0, fontSize: 18 }}>工作区订单记录</h2>
          {orders.length === 0 ? (
            <p style={{ color: '#64748b', fontSize: 14, marginBottom: 0 }}>暂无支付订单。</p>
          ) : (
            <div className="billingTableWrap">
              <table className="billingTable">
                <thead>
                  <tr>
                    <th>商户订单号</th>
                    <th>商品名称</th>
                    <th>金额（元）</th>
                    <th>状态</th>
                    <th>支付宝交易号</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map((order) => (
                    <tr key={order.id}>
                      <td><code>{order.out_trade_no}</code></td>
                      <td>{order.subject}</td>
                      <td>
                        ¥{order.total_amount}
                        {Number(order.refunded_amount) > 0 && (
                          <div style={{ fontSize: 12, color: '#64748b' }}>已退 ¥{order.refunded_amount}</div>
                        )}
                      </td>
                      <td>
                        <span
                          className={`billingBadge ${
                            order.status === 'PAID'
                              ? 'billingBadgePaid'
                              : order.status === 'PENDING_PAYMENT'
                                ? 'billingBadgePending'
                                : ''
                          }`}
                        >
                          {STATUS_LABELS[order.status] ?? order.status}
                        </span>
                      </td>
                      <td>{order.trade_no ? <code>{order.trade_no}</code> : '-'}</td>
                      <td>
                        <div className="billingActions">
                          <button
                            type="button"
                            className="billingBtn"
                            disabled={busyKey !== null}
                            onClick={() => void handleQueryOrder(order.out_trade_no)}
                          >
                            主动查单
                          </button>
                          {order.status === 'PENDING_PAYMENT' && (
                            <button
                              type="button"
                              className="billingBtn billingBtnDanger"
                              disabled={busyKey !== null}
                              onClick={() => void handleCloseOrder(order.out_trade_no)}
                            >
                              关闭交易
                            </button>
                          )}
                          {(order.status === 'PAID' || order.status === 'PARTIALLY_REFUNDED') && (
                            <button
                              type="button"
                              className="billingBtn"
                              disabled={busyKey !== null}
                              onClick={() => openRefundBox(order)}
                            >
                              申请退款
                            </button>
                          )}
                        </div>

                        {refundTarget === order.out_trade_no && (
                          <div className="billingRefundPanel">
                            <div className="billingRefundInputs">
                              <input
                                className="billingInput"
                                type="text"
                                value={refundAmount}
                                onChange={(e) => setRefundAmount(e.target.value)}
                                placeholder="退款金额"
                              />
                              <input
                                className="billingInput"
                                type="text"
                                value={refundReason}
                                onChange={(e) => setRefundReason(e.target.value)}
                                placeholder="退款原因"
                              />
                            </div>
                            <div className="billingActions">
                              <button
                                type="button"
                                className="billingBtn billingBtnPrimary"
                                disabled={busyKey !== null}
                                onClick={() => void handleRefundSubmit(order.out_trade_no)}
                              >
                                确认退款
                              </button>
                              <button
                                type="button"
                                className="billingBtn"
                                onClick={() => setRefundTarget(null)}
                              >
                                取消
                              </button>
                            </div>
                          </div>
                        )}

                        {order.refunds.length > 0 && (
                          <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 4 }}>
                            {order.refunds.map((rf) => (
                              <div key={rf.id} style={{ fontSize: 12, color: '#475569', display: 'flex', gap: 8, alignItems: 'center' }}>
                                <span>退 ¥{rf.refund_amount}（{rf.status}）</span>
                                <button
                                  type="button"
                                  className="billingBtn"
                                  style={{ padding: '2px 8px', fontSize: 12 }}
                                  disabled={busyKey !== null}
                                  onClick={() => void handleQueryRefund(order.out_trade_no, rf.out_request_no)}
                                >
                                  查退款
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </main>
  )
}
