'use client'

/**
 * 计划卡片（AgentOS 阶段一 v3.0，计划最小面）。
 * 只读展示 + 批准/钉住/退役动作（automation.write + CSRF 由 api 层携带）。
 * 语义：工作流新语义 = 被钉住的计划（fixed plan）；钉住不构成免审批（risk_only）。
 */

import { CheckCircle2, Clock, Pin, ShieldCheck } from 'lucide-react'
import type { AgentPlan, PlanStatus, PlanVersion } from '@/lib/plans'

export const PLAN_STATUS_LABELS: Record<PlanStatus, string> = {
  draft: '草稿',
  approved: '已批准',
  pinned: '已钉住',
  retired: '已退役',
}

export function planStepText(step: AgentPlan['steps'][number]): string {
  return String(step.step ?? step.content ?? '')
}

interface PlanCardProps {
  plan: AgentPlan
  /** 展开态（版本线/运行区由详情页承载时隐藏动作） */
  compact?: boolean
  busy?: boolean
  onApprove?: (plan: AgentPlan) => void
  onPin?: (plan: AgentPlan) => void
  onRetire?: (plan: AgentPlan) => void
}

export function PlanCard({ plan, compact, busy, onApprove, onPin, onRetire }: PlanCardProps) {
  const schedule = plan.pinnedSchedule
  const scheduleText = schedule
    ? schedule.scheduleType === 'interval'
      ? `每 ${schedule.intervalMinutes ?? '?'} 分钟`
      : schedule.scheduleType === 'weekly'
        ? `每周 ${(schedule.weekdays ?? []).join('/')} ${schedule.timeOfDay ?? ''}`
        : `每日 ${schedule.timeOfDay ?? ''}`
    : null

  return (
    <div className="planCard">
      <div className="planCardMain">
        <strong className="planCardTitle">{plan.title || '（未命名计划）'}</strong>
        <span className={`planState planState_${plan.status}`}>{PLAN_STATUS_LABELS[plan.status]}</span>
        <span className="planMeta">v{plan.planRevision}</span>
        {plan.conversationId ? <span className="planMeta">会话 {plan.conversationId.slice(0, 12)}…</span> : null}
        {scheduleText ? (
          <span className="planMeta planSchedule">
            <Clock size={12} /> {scheduleText}
          </span>
        ) : null}
        {'contentHash' in plan ? (
          <span className="planMeta planHash">{(plan as PlanVersion).contentHash.slice(0, 18)}…</span>
        ) : null}
      </div>

      {plan.steps.length > 0 ? (
        <ol className="planSteps">
          {plan.steps.slice(0, compact ? 4 : 8).map((step, index) => (
            <li key={index}>
              <span className="planStepIndex">{index + 1}</span>
              <span className="planStepText">{planStepText(step) || `步骤 ${index + 1}`}</span>
            </li>
          ))}
          {plan.steps.length > (compact ? 4 : 8) ? (
            <li className="planStepMore">…共 {plan.steps.length} 步</li>
          ) : null}
        </ol>
      ) : (
        <p className="planEmpty">计划暂无步骤。</p>
      )}

      <p className="planRiskHint">
        <ShieldCheck size={12} /> 钉住运行按 risk_only 执行——钉住不构成免审批，命中敏感动作仍会挂起等待批准。
      </p>

      {!compact ? (
        <div className="planCardActions">
          {plan.status === 'draft' && onApprove ? (
            <button type="button" disabled={busy} onClick={() => onApprove(plan)}>
              <CheckCircle2 size={13} /> 批准
            </button>
          ) : null}
          {plan.status === 'approved' && onPin ? (
            <button type="button" className="planActionPrimary" disabled={busy} onClick={() => onPin(plan)}>
              <Pin size={13} /> 钉住并绑定调度
            </button>
          ) : null}
          {plan.status !== 'retired' && onRetire ? (
            <button type="button" className="planActionDanger" disabled={busy} onClick={() => onRetire(plan)}>
              退役
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
