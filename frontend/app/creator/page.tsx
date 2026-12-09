'use client'

/**
 * 组合创作入口（AgentOS 阶段一 v3.0，组合 Creator 薄面）：
 * ①已接入外部 MCP server（接入动作复用集成插件页与权限）②我的计划（钉住在计划页）。
 * 不做策略 Creator、不做能力编辑器（拆解 §2.8 边界）。
 */

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { useAuth } from '@/components/auth/auth-boundary'
import { ArrowLeft, Blocks, ListChecks, Plus, RefreshCcw } from 'lucide-react'
import { PLAN_STATUS_LABELS } from '@/components/plans/plan-card'
import type { PlanStatus } from '@/lib/plans'
import './creator.css'

interface CreatorEntry {
  canManage: boolean
  servers: Array<{ id: string; name: string; description: string; endpoint: string; enabled: boolean }>
  plans: Array<{ id: string; title: string; status: PlanStatus; planRevision: number; updatedAt?: string }>
}

export default function CreatorPage() {
  const { user } = useAuth()
  const [entry, setEntry] = useState<CreatorEntry | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const reload = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const { apiGet } = await import('@/lib/api')
      setEntry(await apiGet<CreatorEntry>('/creator/entry'))
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (user) void reload()
  }, [user, reload])

  return (
    <main className="creatorResourcePage">
      <div className="creatorTopBreadcrumb">
        <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
        <span>/</span>
        <span className="current">组合创作</span>
      </div>

      <section className="creatorResourceHeader">
        <div className="creatorResourceTitle">
          <span className="creatorResourceIcon"><Blocks size={20} /></span>
          <div className="creatorResourceTitleText">
            <h1>组合创作</h1>
            <p>接外部能力（MCP server）→ 让 Agent 生成计划 → 批准并钉住定时复跑</p>
          </div>
        </div>
        <div className="creatorHeaderActions">
          <button className="creatorButton" disabled={loading} onClick={() => void reload()} type="button">
            <RefreshCcw size={14} /> 刷新
          </button>
        </div>
      </section>

      {error ? <div className="creatorBanner creatorBannerError">{error}</div> : null}

      <section className="creatorCard">
        <div className="creatorCardHead">
          <h2>外部能力（MCP server）</h2>
          {entry?.canManage ? (
            <Link className="creatorButton" href="/integrations"><Plus size={14} /> 接入新能力</Link>
          ) : (
            <span className="creatorHint" title="需要 integration.manage 权限">接入需要管理员权限</span>
          )}
        </div>
        {loading ? <p className="creatorEmpty">正在加载...</p> : null}
        {!loading && (entry?.servers.length ?? 0) === 0 ? (
          <p className="creatorEmpty">还没有接入外部能力——{entry?.canManage ? '点击右上角「接入新能力」添加 MCP server。' : '请联系管理员在集成插件页接入。'}</p>
        ) : null}
        {(entry?.servers ?? []).map((server) => (
          <div key={server.id} className="creatorRow">
            <strong>{server.name}</strong>
            <span className={`creatorChip ${server.enabled ? 'on' : 'off'}`}>{server.enabled ? '已启用' : '已停用'}</span>
            <span className="creatorMeta">{server.description || server.endpoint}</span>
          </div>
        ))}
      </section>

      <section className="creatorCard">
        <div className="creatorCardHead">
          <h2>我的计划</h2>
          <Link className="creatorButton" href="/plans"><ListChecks size={14} /> 计划页（批准 / 钉住）</Link>
        </div>
        {loading ? <p className="creatorEmpty">正在加载...</p> : null}
        {!loading && (entry?.plans.length ?? 0) === 0 ? (
          <p className="creatorEmpty">还没有计划——在会话中让 Agent 生成计划（write_todos），生成后在计划页批准并钉住。</p>
        ) : null}
        {(entry?.plans ?? []).map((plan) => (
          <div key={plan.id} className="creatorRow">
            <strong>{plan.title || '（未命名计划）'}</strong>
            <span className={`creatorChip ${plan.status}`}>{PLAN_STATUS_LABELS[plan.status]}</span>
            <span className="creatorMeta">v{plan.planRevision}</span>
            <span className="creatorMeta">{(plan.updatedAt ?? '').slice(0, 16).replace('T', ' ')}</span>
          </div>
        ))}
      </section>
    </main>
  )
}
