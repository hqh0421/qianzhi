'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { useAuth } from '@/components/auth/auth-boundary'
import { ArrowLeft, Plus, RefreshCcw, Timer, X } from 'lucide-react'
import {
  cancelTriggerRun,
  createTrigger,
  disableTrigger,
  enableTrigger,
  fireTriggerNow,
  getTriggerStats,
  listTriggerRuns,
  listTriggers,
  replayTriggerRun,
  type AgentTrigger,
  type TriggerRun,
  type TriggerStats,
  type TriggerType,
} from '@/lib/triggers'
import './triggers.css'

// 17/FR-15 常驻任务面板（期一：基础列表与启停 + 表单化配置 + 运行历史 + 一键运行/回放）。
// FR-16：触发条件全部表单化（scheduleType/interval/timeOfDay/weekdays 或事件类型下拉），不写表达式。

const EVENT_TYPES = [
  { value: 'knowledge_base.created', label: '知识库新建' },
  { value: 'knowledge_base.updated', label: '知识库更新' },
  { value: 'knowledge_document.created', label: '知识文档新增' },
  { value: 'workflow_run.completed', label: '工作流运行完成' },
]

const SCHEDULE_LABELS: Record<string, string> = {
  daily: '每日',
  weekly: '每周',
  interval: '固定间隔',
}

const STATUS_LABELS: Record<string, string> = {
  active: '运行中',
  paused: '已暂停',
  circuit_open: '熔断暂停',
  running: '执行中',
  succeeded: '成功',
  failed: '失败',
  cancelled: '已取消',
  filtered: '已过滤',
  budget_exhausted: '预算耗尽',
  waiting_approval: '等待审批',
}

type HistoryTarget = { trigger: AgentTrigger; runs: TriggerRun[]; stats?: TriggerStats }

export default function TriggersPage() {
  const { user } = useAuth()
  const [items, setItems] = useState<AgentTrigger[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [creating, setCreating] = useState(false)
  const [history, setHistory] = useState<HistoryTarget | null>(null)
  const [form, setForm] = useState<Record<string, string | number | number[]>>({
    name: '',
    triggerType: 'cron',
    scheduleType: 'daily',
    timeOfDay: '09:00',
    intervalMinutes: 60,
    weekdays: [0, 1, 2, 3, 4],
    timezone: 'Asia/Shanghai',
    eventType: EVENT_TYPES[0]?.value ?? '',
    target_type: 'workflow',
    target_id: '',
    prompt: '',
    maxSteps: 10,
    maxTokens: 50000,
    maxDurationSeconds: 300,
    maxToolCalls: 10,
    monthlyBudgetRuns: 50,
  })

  const reload = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await listTriggers()
      setItems(data.items ?? [])
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (user) void reload()
  }, [user, reload])

  async function handleCreate() {
    setCreating(true)
    setError('')
    try {
      const body: Record<string, unknown> = {
        name: String(form.name ?? '').trim(),
        triggerType: form.triggerType,
        targetType: form.target_type,
        targetId: String(form.target_id ?? '').trim(),
        budget: {
          maxSteps: Number(form.maxSteps) || 10,
          maxTokens: Number(form.maxTokens) || 50000,
          maxDurationSeconds: Number(form.maxDurationSeconds) || 300,
          maxToolCalls: Number(form.maxToolCalls) || 10,
          monthlyBudgetRuns: Number(form.monthlyBudgetRuns) || undefined,
        },
        inputMapping: { prompt: String(form.prompt ?? '') },
      }
      const type = form.triggerType as TriggerType
      if (type === 'cron') {
        body.scheduleType = form.scheduleType
        body.timeOfDay = form.scheduleType === 'daily' || form.scheduleType === 'weekly' ? form.timeOfDay : undefined
        body.intervalMinutes = form.scheduleType === 'interval' ? Number(form.intervalMinutes) : undefined
        body.weekdays = form.scheduleType === 'weekly' ? form.weekdays : undefined
        body.timezone = form.timezone
      } else if (type === 'event') {
        body.eventType = form.eventType
      }
      const created = await createTrigger(body)
      setNotice(created.webhookSecret ? `创建成功。Webhook 密钥（仅显示一次）：${created.webhookSecret}` : '创建成功。')
      setCreating(false)
      await reload()
    } catch (err) {
      setCreating(false)
      setError(err instanceof Error ? err.message : '创建失败')
    }
  }

  async function handleToggle(item: AgentTrigger) {
    setError('')
    try {
      if (item.enabled) await disableTrigger(item.id)
      else await enableTrigger(item.id)
      await reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : '操作失败')
    }
  }

  async function handleFire(item: AgentTrigger) {
    setError('')
    try {
      const result = await fireTriggerNow(item.id)
      setNotice(`立即运行：${result.status}${result.runId ? `（${result.runId}）` : ''}`)
      await reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : '运行失败')
    }
  }

  async function openHistory(item: AgentTrigger) {
    setError('')
    try {
      const [runs, stats] = await Promise.all([listTriggerRuns(item.id), getTriggerStats(item.id).catch(() => undefined)])
      setHistory({ trigger: item, runs: runs.items ?? [], stats })
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载历史失败')
    }
  }

  async function handleReplay(item: AgentTrigger, run: TriggerRun) {
    setError('')
    try {
      const result = await replayTriggerRun(item.id, run.id)
      setNotice(`回放：${result.status}${result.runId ? `（${result.runId}）` : ''}`)
      const runs = await listTriggerRuns(item.id)
      setHistory((current) => (current ? { ...current, runs: runs.items ?? [] } : current))
    } catch (err) {
      setError(err instanceof Error ? err.message : '回放失败')
    }
  }

  async function handleCancelRun(item: AgentTrigger, run: TriggerRun) {
    setError('')
    try {
      await cancelTriggerRun(item.id, run.id)
      const runs = await listTriggerRuns(item.id)
      setHistory((current) => (current ? { ...current, runs: runs.items ?? [] } : current))
    } catch (err) {
      setError(err instanceof Error ? err.message : '取消失败')
    }
  }

  const typeLabel: Record<TriggerType, string> = { cron: '定时', webhook: 'Webhook', event: '站内事件' }

  return (
    <main className="triggersResourcePage">
      <div className="triggersTopBreadcrumb">
        <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
        <span>/</span>
        <span className="current">常驻任务</span>
      </div>

      <section className="triggersResourceHeader">
        <div className="triggersResourceTitle">
          <span className="triggersResourceIcon">
            <Timer size={20} />
          </span>
          <div className="triggersResourceTitleText">
            <h1>常驻任务</h1>
            <p>到点/有事件自动执行——预算内运行、全程审计、可暂停接管</p>
          </div>
        </div>
        <div className="triggersHeaderActions">
          <button className="triggersButton" disabled={loading} onClick={() => void reload()} type="button">
            <RefreshCcw size={14} /> 刷新
          </button>
        </div>
      </section>

      {error ? <div className="triggersBanner triggersBannerError">{error}</div> : null}
      {notice ? <div className="triggersBanner">{notice}</div> : null}

      <section className="triggersCreateCard">
        <h2>新建常驻任务</h2>
        <div className="triggersFormRow">
          <label>
            名称
            <input value={String(form.name ?? '')} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="例如：每日经营日报" />
          </label>
          <label>
            触发类型
            <select value={String(form.triggerType)} onChange={(e) => setForm({ ...form, triggerType: e.target.value })}>
              <option value="cron">定时</option>
              <option value="webhook">Webhook</option>
              <option value="event">站内事件</option>
            </select>
          </label>
          <label>
            执行目标
            <select value={String(form.target_type)} onChange={(e) => setForm({ ...form, target_type: e.target.value })}>
              <option value="workflow">工作流</option>
              <option value="agent">智能体</option>
            </select>
          </label>
          <label>
            目标 ID
            <input value={String(form.target_id ?? '')} onChange={(e) => setForm({ ...form, target_id: e.target.value })} placeholder="工作流 / 智能体 ID" />
          </label>
        </div>
        {form.triggerType === 'cron' ? (
          <div className="triggersFormRow">
            <label>
              调度
              <select value={String(form.scheduleType)} onChange={(e) => setForm({ ...form, scheduleType: e.target.value })}>
                <option value="daily">每日</option>
                <option value="weekly">每周</option>
                <option value="interval">固定间隔（分钟）</option>
              </select>
            </label>
            {form.scheduleType === 'daily' || form.scheduleType === 'weekly' ? (
              <label>
                执行时间
                <input value={String(form.timeOfDay ?? '')} onChange={(e) => setForm({ ...form, timeOfDay: e.target.value })} placeholder="09:00" />
              </label>
            ) : (
              <label>
                间隔（分钟）
                <input type="number" value={Number(form.intervalMinutes ?? 60)} onChange={(e) => setForm({ ...form, intervalMinutes: Number(e.target.value) })} />
              </label>
            )}
            {form.scheduleType === 'weekly' ? (
              <fieldset className="triggersWeekdays">
                <legend>星期</legend>
                <div className="triggersWeekdayChips">
                  {[0, 1, 2, 3, 4, 5, 6].map((d) => {
                    const checked = (form.weekdays as number[]).includes(d)
                    return (
                      <label key={d} className={checked ? 'checked' : ''}>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            setForm((current) => {
                              const next = (current.weekdays as number[]).includes(d)
                                ? (current.weekdays as number[]).filter((x) => x !== d)
                                : [...(current.weekdays as number[]), d].sort((a, b) => a - b)
                              return { ...current, weekdays: next }
                            })
                          }
                        />
                        {['日', '一', '二', '三', '四', '五', '六'][d]}
                      </label>
                    )
                  })}
                </div>
              </fieldset>
            ) : null}
            <label>
              时区
              <input value={String(form.timezone ?? 'Asia/Shanghai')} onChange={(e) => setForm({ ...form, timezone: e.target.value })} />
            </label>
          </div>
        ) : null}
        {form.triggerType === 'event' ? (
          <div className="triggersFormRow">
            <label>
              站内事件
              <select value={String(form.eventType)} onChange={(e) => setForm({ ...form, eventType: e.target.value })}>
                {EVENT_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
            </label>
          </div>
        ) : null}
        <div className="triggersFormRow">
          <label className="triggersWide">
            任务指令（智能体目标生效）
            <textarea value={String(form.prompt ?? '')} onChange={(e) => setForm({ ...form, prompt: e.target.value })} placeholder="例如：汇总昨日工单并生成日报" />
          </label>
        </div>
        <fieldset className="triggersBudget">
          <legend>预算（必填：任一触顶确定性终止）</legend>
          <label>最大步数<input type="number" value={Number(form.maxSteps ?? 10)} onChange={(e) => setForm({ ...form, maxSteps: Number(e.target.value) })} /></label>
          <label>最大 Token<input type="number" value={Number(form.maxTokens ?? 50000)} onChange={(e) => setForm({ ...form, maxTokens: Number(e.target.value) })} /></label>
          <label>最长时长（秒）<input type="number" value={Number(form.maxDurationSeconds ?? 300)} onChange={(e) => setForm({ ...form, maxDurationSeconds: Number(e.target.value) })} /></label>
          <label>最大工具调用<input type="number" value={Number(form.maxToolCalls ?? 10)} onChange={(e) => setForm({ ...form, maxToolCalls: Number(e.target.value) })} /></label>
          <label>月度运行预算<input type="number" value={Number(form.monthlyBudgetRuns ?? 50)} onChange={(e) => setForm({ ...form, monthlyBudgetRuns: Number(e.target.value) })} /></label>
        </fieldset>
        <div className="triggersFormActions">
          <button
            className="triggersButton triggersButtonPrimary"
            disabled={creating || !String(form.name ?? '').trim() || !String(form.target_id ?? '').trim()}
            onClick={handleCreate}
            type="button"
          >
            <Plus size={15} /> {creating ? '创建中...' : '创建常驻任务'}
          </button>
        </div>
      </section>

      <section className="triggersListCard">
        <h2>任务列表</h2>
        {loading ? <p className="triggersEmpty">正在加载常驻任务...</p> : null}
        {!loading && items.length === 0 ? (
          <div className="triggersEmpty">
            <Timer size={30} />
            <strong>还没有常驻任务</strong>
            <span>在上方填写名称与目标 ID，创建第一条到点自动执行的任务。</span>
          </div>
        ) : null}
        {items.map((item) => (
          <div className="triggersCard" key={item.id}>
            <div className="triggersCardMain">
              <strong>{item.name}</strong>
              <span className={`triggersState triggersState_${item.status}`}>{STATUS_LABELS[item.status] ?? item.status}</span>
              <span>{typeLabel[item.triggerType]}</span>
              <span>目标：{item.targetType === 'workflow' ? '工作流' : '智能体'}</span>
              {item.triggerType === 'cron' && item.nextRunAt ? <span>下次触发：{new Date(item.nextRunAt).toLocaleString()}</span> : null}
              {item.lastRunAt ? <span>最近结果：{STATUS_LABELS[item.lastStatus ?? ''] ?? item.lastStatus}</span> : null}
              {item.filteredCount ? <span>已过滤 {item.filteredCount} 条事件</span> : null}
            </div>
            {item.lastError ? <div className="triggersCardError">{item.lastError}</div> : null}
            <div className="triggersCardActions">
              <button type="button" onClick={() => handleToggle(item)}>{item.enabled ? '暂停' : '启用'}</button>
              <button type="button" onClick={() => handleFire(item)}>立即运行</button>
              <button type="button" onClick={() => void openHistory(item)}>运行历史</button>
            </div>
          </div>
        ))}
      </section>

      {history ? (
        <div className="triggersHistoryMask" role="presentation" onClick={() => setHistory(null)}>
          <section className="triggersHistory" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
            <div className="triggersDialogHeader">
              <div>
                <h2>运行历史 — {history.trigger.name}</h2>
                <p>每次运行均受预算约束并留审计；失败或已取消的运行可回放重试。</p>
              </div>
              <button className="triggersIconButton" aria-label="关闭" onClick={() => setHistory(null)} type="button"><X size={16} /></button>
            </div>
            {history.stats ? (
              <p className="triggersStatsLine">
                本月运行 {history.stats.runs} 次
                {history.stats.budget.monthlyBudgetRuns
                  ? `（预算已用 ${history.stats.budget.used}/${history.stats.budget.monthlyBudgetRuns}${
                      history.stats.budget.alerts.at100 ? '，已超限' : history.stats.budget.alerts.at80 ? '，已达 80% 预警' : ''
                    }）`
                  : ''}
              </p>
            ) : null}
            {history.runs.length === 0 ? <p>暂无运行记录。</p> : null}
            {history.runs.map((run) => (
              <div className="triggersRunRow" key={run.id}>
                <span className={`triggersState triggersState_${run.status}`}>{STATUS_LABELS[run.status] ?? run.status}</span>
                <span>{run.eventSummary || run.eventType || run.triggerType}</span>
                {run.cost?.duration_ms ? <span>{Math.round(Number(run.cost.duration_ms) / 100) / 10}s</span> : null}
                <span>{run.startedAt ? new Date(run.startedAt).toLocaleString() : ''}</span>
                {run.terminalReason ? <em>{run.terminalReason}</em> : null}
                {run.status === 'running' ? (
                  <button type="button" onClick={() => void handleCancelRun(history.trigger, run)}>取消</button>
                ) : (
                  <button type="button" onClick={() => void handleReplay(history.trigger, run)}>回放</button>
                )}
                {run.conversationId ? (
                  <Link href={`/chat?conversationId=${encodeURIComponent(run.conversationId)}`}>接管会话</Link>
                ) : null}
              </div>
            ))}
          </section>
        </div>
      ) : null}
    </main>
  )
}
