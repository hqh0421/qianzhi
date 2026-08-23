'use client'

import { useEffect, useState } from 'react'
import { RefreshCw, Search } from 'lucide-react'
import { listIntegrationActionTraces, type IntegrationActionTraceResponse } from '@/features/integrations/api/integrations'

export function PluginActionTraces() {
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [data, setData] = useState<IntegrationActionTraceResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true)
    setError('')
    try {
      const response = await listIntegrationActionTraces({ search: query.trim(), status })
      setData({
        items: Array.isArray(response?.items) ? response.items : [],
        summary: response?.summary || { total: 0, succeeded: 0, failed: 0, successRate: 0, averageDurationMs: 0 },
      })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : '读取插件调用记录失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  return <section aria-label="插件调用记录" className="marketplaceReleaseOperations">
    <div className="marketplaceReleaseOperationsHeader">
      <div><strong>插件调用 Trace</strong><small>不保存请求参数、正文或凭据，仅记录结果与运行指标。</small></div>
      <button className="ghostButton" disabled={loading} onClick={() => void load()} type="button"><RefreshCw size={14} />刷新</button>
    </div>
    <div className="marketplaceMineSearch">
      <Search size={15} />
      <input onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void load() }} placeholder="搜索动作、错误或摘要" value={query} />
      <select onChange={(event) => setStatus(event.target.value)} value={status}>
        <option value="">全部状态</option><option value="succeeded">成功</option><option value="failed">失败</option>
      </select>
    </div>
    {data ? <div className="marketplaceUpgradeImpact">
      <span><b>{data.summary.total}</b>调用</span><span><b>{(data.summary.successRate * 100).toFixed(1)}%</b>成功率</span><span><b>{data.summary.averageDurationMs.toFixed(0)} ms</b>平均延迟</span>
    </div> : null}
    {error ? <p className="marketplaceReleaseOperationsEmpty">{error}</p> : data?.items.length ? <ul className="marketplaceReleaseOperationsList">
      {data.items.map(item => <li key={item.id}>
        <div><strong>{item.actionId}</strong><span>{item.provider} · v{item.version || '未知'} · {item.source}</span></div>
        <div><span>{item.status === 'succeeded' ? '成功' : `失败 · ${item.errorCode || 'unknown'}`}</span><span>{item.durationMs} ms · {new Date(item.createdAt).toLocaleString()}</span></div>
      </li>)}
    </ul> : <p className="marketplaceReleaseOperationsEmpty">{loading ? '正在读取调用记录…' : '暂无插件调用记录。'}</p>}
  </section>
}
