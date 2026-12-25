'use client'

import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { Suspense, useCallback, useEffect, useMemo, useState } from 'react'
import { verifyAlipayReturn, type ReturnVerifyResult } from '@/lib/billing'
import './page.css'

function AlipayReturnContent() {
  const searchParams = useSearchParams()
  const paramsObject = useMemo(() => {
    const record: Record<string, string> = {}
    searchParams.forEach((value, key) => {
      record[key] = value
    })
    return record
  }, [searchParams])

  const hasOrderContext = Boolean(paramsObject.out_trade_no || paramsObject.sign)
  const [loading, setLoading] = useState(hasOrderContext)
  const [result, setResult] = useState<ReturnVerifyResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  const runVerify = useCallback(async () => {
    if (!hasOrderContext) {
      setLoading(false)
      setResult({
        verified: false,
        has_params: false,
        status: 'NO_CONTEXT',
        message: '当前页面为支付宝网页支付同步回跳结果页，未检测到支付回跳参数。订单状态以工作区账单与服务端查询为准。',
        order: null,
      })
      return
    }
    setLoading(true)
    setError(null)
    try {
      const res = await verifyAlipayReturn(paramsObject)
      setResult(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : '服务端确认支付结果失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }, [hasOrderContext, paramsObject])

  useEffect(() => {
    void runVerify()
  }, [runVerify])

  return (
    <main className="returnPage">
      <section className="returnCard">
        <h1 className="returnTitle">支付宝支付结果确认</h1>

        {loading && (
          <p className="returnMessage">正在通过服务端校验回跳签名并向支付宝主动查单，请稍候…</p>
        )}

        {!loading && error && (
          <p className="returnMessage" style={{ color: '#b91c1c' }}>{error}</p>
        )}

        {!loading && result && (
          <>
            <p className="returnMessage">{result.message}</p>
            {result.order && (
              <div className="returnMeta">
                <div>商户订单号：<code>{result.order.out_trade_no}</code></div>
                <div>商品名称：{result.order.subject}</div>
                <div>订单金额：¥{result.order.total_amount}</div>
                <div>权威订单状态：<strong>{result.order.status}</strong></div>
                {result.order.trade_no && <div>支付宝交易号：<code>{result.order.trade_no}</code></div>}
              </div>
            )}
          </>
        )}

        <p className="returnNotice">
          安全说明：浏览器同步回跳参数仅用于页面导航通知，不作为支付成功依据；最终以服务端验签后的异步通知或主动查单结果为准。
        </p>

        <div className="returnActions">
          {hasOrderContext && (
            <button type="button" className="returnBtn" onClick={() => void runVerify()} disabled={loading}>
              重新查单确认
            </button>
          )}
          <Link className="returnBtn returnBtnPrimary" href="/settings/billing">
            返回套餐与支付
          </Link>
          <Link className="returnBtn" href="/">
            返回工作台
          </Link>
        </div>
      </section>
    </main>
  )
}

export default function AlipayReturnPage() {
  return (
    <Suspense
      fallback={
        <main className="returnPage">
          <section className="returnCard">
            <h1 className="returnTitle">支付宝支付结果确认</h1>
            <p className="returnMessage">正在加载支付结果页…</p>
          </section>
        </main>
      }
    >
      <AlipayReturnContent />
    </Suspense>
  )
}
