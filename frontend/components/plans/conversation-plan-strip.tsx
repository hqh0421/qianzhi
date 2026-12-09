'use client'

/**
 * 会话内计划条（PLAN-2 会话内计划卡片）：
 * 当前会话存在 draft/approved 计划时，在消息流下方展示计划卡片（只读 + 批准）。
 * 钉住/调度在计划页完成（/plans）；钉住不构成免审批（risk_only）。
 */

import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { ListChecks } from 'lucide-react'
import { PlanCard } from '@/components/plans/plan-card'
import { approvePlan, listPlans, type AgentPlan } from '@/lib/plans'

export function ConversationPlanStrip({ conversationId, messagesLength }: { conversationId?: string; messagesLength: number }) {
  const [plans, setPlans] = useState<AgentPlan[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const reload = useCallback(async () => {
    if (!conversationId) {
      setPlans([])
      return
    }
    try {
      const data = await listPlans({ conversationId, limit: 20 })
      setPlans(data.plans ?? [])
    } catch {
      setPlans([])
    }
  }, [conversationId])

  // 会话切换与消息数变化（run 收尾落草稿的时点）时拉取
  useEffect(() => {
    void reload()
  }, [reload, messagesLength])

  const pending = useMemo(() => {
    const byRevision = new Map<string, AgentPlan>()
    for (const plan of plans) {
      if (plan.status !== 'draft' && plan.status !== 'approved') continue
      const key = `${plan.conversationId ?? plan.id}:${plan.id.split('-').slice(0, -1).join('-') || plan.id}`
      const current = byRevision.get(key)
      if (!current || plan.planRevision > current.planRevision) byRevision.set(key, plan)
    }
    return [...byRevision.values()].slice(0, 2)
  }, [plans])

  if (!conversationId || pending.length === 0) return null

  async function handleApprove(plan: AgentPlan) {
    setBusy(true)
    setError('')
    try {
      await approvePlan(plan.id)
      await reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : '批准失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="conversationPlanStrip">
      <div className="conversationPlanStripHeader">
        <ListChecks size={13} />
        <span>本会话生成的计划（待处理）</span>
        <Link className="conversationPlanStripLink" href="/plans">计划页 →</Link>
      </div>
      {error ? <p className="conversationPlanStripError">{error}</p> : null}
      {pending.map((plan) => (
        <PlanCard
          key={plan.id}
          plan={plan}
          busy={busy}
          onApprove={(target) => void handleApprove(target)}
          onPin={() => {
            window.location.href = '/plans'
          }}
        />
      ))}
    </div>
  )
}
