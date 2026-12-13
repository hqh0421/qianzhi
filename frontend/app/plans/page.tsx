'use client'

/**
 * 计划页（AgentOS 阶段一 v3.0，计划最小面）：
 * 列表 + 详情（版本线 / 运行区两区，PLAN-5）。只读 + 批准 + 钉住 + 退役。
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useAuth } from '@/components/auth/auth-boundary'
import { ArrowLeft, ListChecks, RefreshCcw, X } from 'lucide-react'
import { PLAN_STATUS_LABELS, planStepText } from '@/components/plans/plan-card'
import { PlanRunResults } from '@/components/plans/plan-run-results'
import {
  approvePlan,
  getPlanAudit,
  listPlanVersions,
  listPlans,
  pinPlan,
  retirePlan,
  type AgentPlan,
  type PlanVersion,
} from '@/lib/plans'
import './plans.css'

export default function PlansPage() {
  const { user } = useAuth()
  const [plans, setPlans] = useState<AgentPlan[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [versions, setVersions] = useState<PlanVersion[] | null>(null)
  const [versionsError, setVersionsError] = useState('')
  const [detailTab, setDetailTab] = useState<'versions' | 'runs'>('versions')
  const [selectedRevision, setSelectedRevision] = useState<number | null>(null)
  const selectedVersionRef = useRef<HTMLDivElement>(null)
  const detailRequest = useRef(0)
  const [pinning, setPinning] = useState<AgentPlan | null>(null)
  const [pinForm, setPinForm] = useState<{ scheduleType: 'daily' | 'interval'; timeOfDay: string; intervalMinutes: number }>({
    scheduleType: 'daily',
    timeOfDay: '09:00',
    intervalMinutes: 60,
  })
  const [audit, setAudit] = useState<Record<string, unknown>[] | null>(null)

  const reload = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await listPlans({ limit: 100 })
      setPlans(data.plans ?? [])
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (user) void reload()
  }, [user, reload])

  useEffect(() => {
    if (detailTab === 'versions' && selectedRevision !== null) {
      selectedVersionRef.current?.focus()
    }
  }, [detailTab, selectedRevision, versions])

  const loadVersions = useCallback(async (planId: string) => {
    const request = ++detailRequest.current
    setVersions(null)
    setVersionsError('')
    try {
      const data = await listPlanVersions(planId)
      if (request === detailRequest.current) setVersions(data.versions)
    } catch (err) {
      if (request === detailRequest.current) setVersionsError(err instanceof Error ? err.message : '请稍后再试。')
    }
  }, [])

  function toggleDetail(plan: AgentPlan) {
    if (expandedId === plan.id) {
      detailRequest.current += 1
      setExpandedId(null)
      return
    }
    setExpandedId(plan.id)
    setAudit(null)
    setSelectedRevision(null)
    setDetailTab('versions')
    void loadVersions(plan.id)
  }

  async function runAction(action: () => Promise<unknown>, okMessage: string) {
    setBusy(true)
    setError('')
    try {
      await action()
      setNotice(okMessage)
      await reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : '操作失败')
    } finally {
      setBusy(false)
    }
  }

  async function loadAudit(plan: AgentPlan) {
    const request = detailRequest.current
    setError('')
    try {
      const view = await getPlanAudit(plan.id)
      if (request !== detailRequest.current) return
      setAudit((view.events as Record<string, unknown>[]) ?? [])
      setDetailTab('versions')
    } catch (err) {
      if (request === detailRequest.current) setError(err instanceof Error ? err.message : '加载审计失败')
    }
  }

  const visiblePlans = [...plans].sort(
    (a, b) => (b.updatedAt ?? '').localeCompare(a.updatedAt ?? ''),
  )

  return (
    <main className="plansResourcePage">
      <div className="plansTopBreadcrumb">
        <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
        <span>/</span>
        <span className="current">计划</span>
      </div>

      <section className="plansResourceHeader">
        <div className="plansResourceTitle">
          <span className="plansResourceIcon"><ListChecks size={20} /></span>
          <div className="plansResourceTitleText">
            <h1>计划</h1>
            <p>管理计划版本与定时运行，核对并验收每次交付。</p>
          </div>
        </div>
        <div className="plansHeaderActions">
          <button className="plansButton" disabled={loading} onClick={() => void reload()} type="button">
            <RefreshCcw size={14} /> 刷新
          </button>
        </div>
      </section>

      {error ? <div className="plansBanner plansBannerError">{error}</div> : null}
      {notice ? <div className="plansBanner">{notice}</div> : null}

      <section className="plansListCard">
        <h2>计划列表</h2>
        {loading ? <p className="plansEmpty">正在加载计划...</p> : null}
        {!loading && !error && visiblePlans.length === 0 ? (
          <div className="plansEmpty plansEmptyBlock">
            <ListChecks size={30} />
            <strong>还没有计划</strong>
            <span>在会话中让 Agent 生成计划（write_todos），生成后在这里批准并钉住。</span>
          </div>
        ) : null}
        {visiblePlans.map((plan) => (
          <div key={plan.id} className="plansItem">
            <button
              type="button"
              aria-expanded={expandedId === plan.id}
              aria-controls={expandedId === plan.id ? `plansDetail-${plan.id}` : undefined}
              className="plansItemHeader"
              onClick={() => toggleDetail(plan)}
            >
              <strong>{plan.title || '（未命名计划）'}</strong>
              <span className={`planState planState_${plan.status}`}>{PLAN_STATUS_LABELS[plan.status]}</span>
              <span className="planMeta">v{plan.planRevision}</span>
              <span className="planMeta">{(plan.updatedAt ?? '').slice(0, 16).replace('T', ' ')}</span>
            </button>
            {expandedId === plan.id ? (
              <div className="plansDetail" id={`plansDetail-${plan.id}`}>
                <div className="plansDetailActions">
                  <button
                    type="button"
                    disabled={busy || plan.status === 'retired'}
                    className={plan.status === 'approved' ? 'plansButton plansButtonPrimary' : 'plansButton'}
                    onClick={() => {
                      if (plan.status === 'draft') void runAction(() => approvePlan(plan.id), '已批准')
                      else if (plan.status === 'approved') setPinning(plan)
                      else void runAction(() => retirePlan(plan.id), '已退役')
                    }}
                  >
                    {plan.status === 'draft'
                      ? '批准'
                      : plan.status === 'approved'
                        ? '钉住并绑定调度'
                        : plan.status === 'pinned'
                          ? '退役'
                          : '已退役'}
                  </button>
                  <button type="button" className="plansButton" onClick={() => void loadAudit(plan)}>审计视图</button>
                </div>

                <div className="plansDetailTabs">
                  <button
                    type="button"
                    aria-pressed={detailTab === 'versions'}
                    className={detailTab === 'versions' ? 'active' : ''}
                    onClick={() => {
                      setSelectedRevision(null)
                      setDetailTab('versions')
                    }}
                  >
                    版本线
                  </button>
                  <button
                    type="button"
                    aria-pressed={detailTab === 'runs'}
                    className={detailTab === 'runs' ? 'active' : ''}
                    onClick={() => setDetailTab('runs')}
                  >
                    运行与成果
                  </button>
                </div>

                {detailTab === 'versions' ? (
                  <div className="plansVersions">
                    {audit ? (
                      <div className="plansAuditBox">
                        <strong>审计视图（事件流投影，最近 {audit.length} 条）</strong>
                        <pre>{JSON.stringify(audit, null, 2).slice(0, 2000)}</pre>
                      </div>
                    ) : null}
                    {versionsError ? (
                      <div className="plansRunFeedback">
                        <p role="alert">版本加载失败 · {versionsError}</p>
                        <button className="plansButton" type="button" onClick={() => void loadVersions(plan.id)}>重试</button>
                      </div>
                    ) : versions === null ? <p className="plansEmpty" role="status">正在加载版本…</p> : null}
                    {versions !== null && (selectedRevision === null ? versions.length === 0 : !versions.some((version) => version.planRevision === selectedRevision)) ? (
                      <p className="plansEmpty">{selectedRevision === null ? '暂无版本记录。' : `当前版本线未显示 v${selectedRevision}。`}</p>
                    ) : null}
                    {(versions ?? []).map((version) => (
                      <div
                        key={version.id}
                        className="plansVersionRow"
                        ref={version.planRevision === selectedRevision ? selectedVersionRef : undefined}
                        tabIndex={version.planRevision === selectedRevision ? -1 : undefined}
                      >
                        <span className={`planState planState_${version.status}`}>{PLAN_STATUS_LABELS[version.status]}</span>
                        <span className="planMeta">v{version.planRevision}</span>
                        <span className="planMeta planHash">{version.contentHash.slice(0, 22)}…</span>
                        <span className="planMeta">{(version.createdAt ?? '').slice(0, 16).replace('T', ' ')}</span>
                        <span className="planVersionSteps">
                          {version.steps.map((step, index) => planStepText(step) || `步骤${index + 1}`).join(' → ') || '（无步骤）'}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <PlanRunResults
                    key={plan.id}
                    planId={plan.id}
                    onShowVersions={(revision) => {
                      setSelectedRevision(revision)
                      setDetailTab('versions')
                    }}
                  />
                )}
              </div>
            ) : null}
          </div>
        ))}
      </section>

      {pinning ? (
        <div className="plansMask" role="presentation" onClick={() => setPinning(null)}>
          <section className="plansForm" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="plansDialogHeader">
              <div>
                <h3>钉住计划「{pinning.title}」</h3>
                <p>钉住后按调度到点自动复跑（确定性执行）；钉住不构成免审批。</p>
              </div>
              <button className="plansIconButton" aria-label="关闭" onClick={() => setPinning(null)} type="button"><X size={16} /></button>
            </div>
            <label>
              调度类型
              <select
                value={pinForm.scheduleType}
                onChange={(e) => setPinForm({ ...pinForm, scheduleType: e.target.value as 'daily' | 'interval' })}
              >
                <option value="daily">每日</option>
                <option value="interval">固定间隔（分钟）</option>
              </select>
            </label>
            {pinForm.scheduleType === 'daily' ? (
              <label>
                执行时间
                <input
                  value={pinForm.timeOfDay}
                  onChange={(e) => setPinForm({ ...pinForm, timeOfDay: e.target.value })}
                  placeholder="09:00"
                />
              </label>
            ) : (
              <label>
                间隔（分钟）
                <input
                  type="number"
                  value={pinForm.intervalMinutes}
                  onChange={(e) => setPinForm({ ...pinForm, intervalMinutes: Number(e.target.value) })}
                />
              </label>
            )}
            <label>
              最大步数（预算）
              <input
                type="number"
                value={pinForm.scheduleType === 'daily' ? 10 : 10}
                readOnly
                title="执行预算由调度规格携带，当前缺省 10 步"
              />
            </label>
            <div className="plansFormActions">
              <button className="plansButton" onClick={() => setPinning(null)} type="button">取消</button>
              <button
                className="plansButton plansButtonPrimary"
                disabled={busy}
                type="button"
                onClick={() => {
                  const plan = pinning
                  const schedule: import('@/lib/plans').PinnedSchedule =
                    pinForm.scheduleType === 'daily'
                      ? { scheduleType: 'daily', timeOfDay: pinForm.timeOfDay, timezone: 'Asia/Shanghai', maxSteps: 10 }
                      : { scheduleType: 'interval', intervalMinutes: pinForm.intervalMinutes, timezone: 'Asia/Shanghai', maxSteps: 10 }
                  setPinning(null)
                  void runAction(() => pinPlan(plan.id, schedule), '已钉住并绑定调度')
                }}
              >
                钉住
              </button>
            </div>
          </section>
        </div>
      ) : null}
    </main>
  )
}
