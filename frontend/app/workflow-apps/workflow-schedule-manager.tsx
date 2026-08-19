'use client'

import { useEffect, useState } from 'react'
import { Clock3, LoaderCircle, Plus, Trash2 } from 'lucide-react'

import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api'
import { useToastStore } from '@/stores/toast'

type Schedule = {
  id: string; name: string; enabled: boolean; scheduleType: 'interval' | 'daily' | 'weekly'
  sourceNodeId: string | null
  intervalMinutes: number | null; timeOfDay: string | null; weekdays: number[]; timezone: string
  nextRunAt: string | null; lastRunAt: string | null; lastRunId: string | null; lastStatus: string | null; lastError: string
  recentRuns: Array<{ runId: string | null; status: string; triggeredAt: string; error: string }>
}

const weekLabels = ['一', '二', '三', '四', '五', '六', '日']
const formatDate = (value: string | null) => value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : '暂无'

export function WorkflowScheduleManager({ workflowId }: { workflowId: string }) {
  const [items, setItems] = useState<Schedule[]>([])
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('每日自动运行')
  const [type, setType] = useState<'interval' | 'daily' | 'weekly'>('daily')
  const [interval, setInterval] = useState(60)
  const [time, setTime] = useState('09:00')
  const [weekdays, setWeekdays] = useState([0])

  async function load() {
    setLoading(true)
    try {
      const result = await apiGet<{ schedules: Schedule[] }>(`/workflows/${workflowId}/schedules`)
      setItems(result.schedules || [])
    } catch (error) {
      useToastStore.getState().addToast('error', error instanceof Error ? error.message : '定时计划加载失败')
    } finally { setLoading(false) }
  }

  useEffect(() => { void load() }, [workflowId])

  async function create() {
    setCreating(true)
    try {
      const item = await apiPost<Schedule>(`/workflows/${workflowId}/schedules`, {
        name, enabled: true, scheduleType: type, intervalMinutes: type === 'interval' ? interval : null,
        timeOfDay: type === 'interval' ? null : time, weekdays: type === 'weekly' ? weekdays : [],
        timezone: 'Asia/Shanghai', inputs: {},
      })
      setItems((current) => [item, ...current])
      useToastStore.getState().addToast('success', '定时计划已创建')
    } catch (error) {
      useToastStore.getState().addToast('error', error instanceof Error ? error.message : '定时计划创建失败')
    } finally { setCreating(false) }
  }

  async function toggle(item: Schedule) {
    try {
      const updated = await apiPatch<Schedule>(`/workflows/${workflowId}/schedules/${item.id}`, { enabled: !item.enabled })
      setItems((current) => current.map((row) => row.id === item.id ? updated : row))
    } catch (error) { useToastStore.getState().addToast('error', error instanceof Error ? error.message : '状态更新失败') }
  }

  async function remove(item: Schedule) {
    if (!window.confirm(`确认删除定时计划“${item.name}”？`)) return
    try {
      await apiDelete(`/workflows/${workflowId}/schedules/${item.id}`)
      setItems((current) => current.filter((row) => row.id !== item.id))
    } catch (error) { useToastStore.getState().addToast('error', error instanceof Error ? error.message : '删除失败') }
  }

  return <section className="workflowScheduleManager">
    <div className="workflowAppSectionHeading"><Clock3 size={16} /><div><strong>定时触发</strong><p>V1 单实例调度，支持按分钟、每天或每周运行。</p></div></div>
    <div className="workflowScheduleCreator">
      <input aria-label="计划名称" onChange={(event) => setName(event.target.value)} value={name} />
      <select aria-label="调度类型" onChange={(event) => setType(event.target.value as typeof type)} value={type}>
        <option value="interval">按分钟</option><option value="daily">每天</option><option value="weekly">每周</option>
      </select>
      {type === 'interval' ? <input aria-label="间隔分钟" min={1} max={10080} onChange={(event) => setInterval(Number(event.target.value))} type="number" value={interval} /> : <input aria-label="执行时间" onChange={(event) => setTime(event.target.value)} type="time" value={time} />}
      {type === 'weekly' ? <div className="workflowScheduleWeekdays">{weekLabels.map((label, day) => <button className={weekdays.includes(day) ? 'active' : ''} key={label} onClick={() => setWeekdays((current) => current.includes(day) ? current.filter((value) => value !== day) : [...current, day])} type="button">{label}</button>)}</div> : null}
      <button disabled={creating || !name.trim() || (type === 'weekly' && !weekdays.length)} onClick={() => void create()} type="button">{creating ? <LoaderCircle className="spinning" size={14} /> : <Plus size={14} />}创建计划</button>
    </div>
    <div className="workflowScheduleList">
      {loading ? <p><LoaderCircle className="spinning" size={14} />加载定时计划</p> : null}
      {!loading && !items.length ? <p>暂无定时计划</p> : null}
      {items.map((item) => <div className="workflowScheduleRow" key={item.id}>
        <div><strong>{item.name}</strong><span>下次：{formatDate(item.nextRunAt)}</span><span>最近：{formatDate(item.lastRunAt)}{item.lastStatus ? ` · ${item.lastStatus}` : ''}</span>{item.lastError ? <em title={item.lastError}>执行失败</em> : null}{item.recentRuns?.length ? <details><summary>最近触发记录</summary>{item.recentRuns.slice(0, 5).map((run, index) => <small key={`${run.runId}-${index}`}>{formatDate(run.triggeredAt)} · {run.status}</small>)}</details> : null}</div>
        {item.sourceNodeId ? <span title="请在工作流画布中修改或删除该定时触发节点">画布托管</span> : <>
          <button aria-checked={item.enabled} className={`workflowAppSwitch ${item.enabled ? 'on' : ''}`} onClick={() => void toggle(item)} role="switch" type="button"><i /></button>
          <button aria-label={`删除 ${item.name}`} className="workflowScheduleDelete" onClick={() => void remove(item)} type="button"><Trash2 size={14} /></button>
        </>}
      </div>)}
    </div>
  </section>
}
