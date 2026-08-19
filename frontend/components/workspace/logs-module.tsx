'use client'

import { useEffect, useMemo, useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  Loader2,
  X,
} from 'lucide-react'
import { fetchAllWorkflowRuns, fetchWorkflowRunDetail, type WorkflowRun } from '@/lib/workflows'
import { getCurrentUser } from '@/lib/auth-session'
import { WorkflowOverview } from '@/components/workspace/logs/overview-panels'
import { WorkflowRunList } from '@/components/workspace/logs/run-list'
import { WorkflowTraceView } from '@/components/workspace/logs/trace-view'
import { formatDuration } from '@/components/workspace/logs/utils'

function buildStepTraceSpans(run: WorkflowRun | null) {
  if (!run?.steps?.length) return []
  return run.steps.map((step, index) => ({
    id: `${run.id}:${step.nodeId || index}`,
    name: step.title || step.nodeId || `步骤 ${index + 1}`,
    type: step.type || 'step',
    duration: step.durationMs || 0,
    startTime: step.startedAt || run.createdAt,
    endTime: step.startedAt || run.createdAt,
    status: step.status === 'failed' ? 'error' as const : 'success' as const,
    blockId: step.nodeId,
    executionOrder: index + 1,
    input: step.inputs || {},
    output: step.outputs || (step.output ? { output: step.output } : {}),
    tokens: step.tokens ? { total: step.tokens, input: step.inputTokens, output: step.outputTokens } : undefined,
    errorMessage: step.error || null,
  }))
}

function csvCell(value: unknown) {
  const text = String(value ?? '')
  return `"${text.replace(/"/g, '""')}"`
}

function downloadWorkflowRuns(runs: WorkflowRun[], userEmail: string) {
  const header = ['运行 ID', '工作流', '用户', '调用来源', '状态', '模型', 'Tokens', '耗时(ms)', '运行时间']
  const rows = runs.map(run => [
    run.id,
    run.workflowName,
    userEmail,
    run.invocationSource || 'platform',
    run.status,
    run.model,
    run.tokens,
    run.durationMs,
    run.createdAt,
  ])
  const csv = [header, ...rows].map(row => row.map(csvCell).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `运行日志-${new Date().toISOString().slice(0, 10)}.csv`
  anchor.click()
  URL.revokeObjectURL(url)
}

export function LogsModule({ workflowRun, workflowRuns }: { workflowRun: WorkflowRun | null; workflowRuns: WorkflowRun[] }) {
  const fallbackRuns = workflowRuns.length ? workflowRuns : workflowRun ? [workflowRun] : []
  const [viewMode, setViewMode] = useState<'logs' | 'dashboard'>('logs')
  const [runs, setRuns] = useState<WorkflowRun[]>(fallbackRuns)
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null)
  const [detailTab, setDetailTab] = useState<'overview' | 'trace'>('overview')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [sort, setSort] = useState('created_at')
  const [order, setOrder] = useState<'asc' | 'desc'>('desc')
  const [loading, setLoading] = useState(false)
  const [loadingDetailId, setLoadingDetailId] = useState<string | null>(null)
  const [error, setError] = useState('')
  const [userEmail, setUserEmail] = useState('—')

  useEffect(() => {
    let active = true
    getCurrentUser()
      .then((user) => { if (active) setUserEmail(user.email || '—') })
      .catch(() => { if (active) setUserEmail('—') })
    return () => { active = false }
  }, [])

  async function hydrateWorkflowRun(run: WorkflowRun) {
    if (run.steps?.length && run.traceSpans?.length) return
    setLoadingDetailId(run.id)
    try {
      const detail = await fetchWorkflowRunDetail(run.id)
      const detailedRun = { ...detail.run, steps: detail.steps } as WorkflowRun
      setRuns((items) => items.map((item) => (item.id === run.id ? detailedRun : item)))
    } catch {
      // 列表态仍然可用，详情失败不打断选择。
    } finally {
      setLoadingDetailId((current) => (current === run.id ? null : current))
    }
  }

  async function loadRuns() {
    setLoading(true)
    setError('')
    try {
      const nextRuns = await fetchAllWorkflowRuns({
        limit: 80,
        status: statusFilter,
        search,
        sort,
        order,
      })
      const nextSelectedId = (
        selectedRunId && nextRuns.some((run) => run.id === selectedRunId)
          ? selectedRunId
          : null
      )
      setRuns(nextRuns)
      setSelectedRunId(nextSelectedId)
      const selectedRun = nextRuns.find((run) => run.id === nextSelectedId)
      if (selectedRun) void hydrateWorkflowRun(selectedRun)
    } catch (err) {
      setError(err instanceof Error ? err.message : '运行记录加载失败')
      setRuns(fallbackRuns)
      setSelectedRunId((current) => current && fallbackRuns.some(run => run.id === current) ? current : null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    const timer = window.setTimeout(() => { void loadRuns() }, 250)
    return () => window.clearTimeout(timer)
  }, [search, statusFilter, sort, order])

  async function selectWorkflowRun(run: WorkflowRun) {
    if (selectedRunId === run.id) {
      setSelectedRunId(null)
      return
    }
    setSelectedRunId(run.id)
    setDetailTab('overview')
    await hydrateWorkflowRun(run)
  }

  const filteredRuns = useMemo(
    () => runs,
    [runs],
  )
  const activeRun = selectedRunId ? filteredRuns.find((run) => run.id === selectedRunId) || null : null
  const traceSpans = activeRun?.traceSpans?.length ? activeRun.traceSpans : buildStepTraceSpans(activeRun)
  const selectedRunIndex = activeRun ? filteredRuns.findIndex(run => run.id === activeRun.id) : -1

  const dashboard = useMemo(() => {
    const succeeded = runs.filter(run => run.status === 'succeeded').length
    const failed = runs.filter(run => run.status === 'failed').length
    const running = runs.filter(run => run.status === 'running' || run.status === 'pending').length
    const totalDuration = runs.reduce((sum, run) => sum + (run.durationMs || 0), 0)
    const totalTokens = runs.reduce((sum, run) => sum + (run.tokens || 0), 0)
    return {
      succeeded,
      failed,
      running,
      total: runs.length,
      totalTokens,
      averageDuration: runs.length ? totalDuration / runs.length : 0,
    }
  }, [runs])

  function navigateWorkflowRun(delta: number) {
    const next = filteredRuns[selectedRunIndex + delta]
    if (next) void selectWorkflowRun(next)
  }

  return (
    <section className="modulePage logsModulePage">
      <header className="logsPageHeader">
        <div className="logsPageTitle">
          <h1>运行日志</h1>
          <span>审计与日志</span>
        </div>
        <div className="logsPageActions">
          <button
            disabled={!filteredRuns.length}
            onClick={() => downloadWorkflowRuns(filteredRuns, userEmail)}
            type="button"
          >
            <img src="/logs-ui/export.png" alt="" />导出
          </button>
          <button onClick={() => void loadRuns()} type="button">
            {loading ? <Loader2 size={14} className="spin" /> : <img src="/logs-ui/refresh.png" alt="" />}刷新
          </button>

        </div>
      </header>
      <div className="logsShell">
        <div className="logsToolbar">
          <div className="logsToolbarStart">
            <div className="logsViewTabs">
              <button className={viewMode === 'logs' ? 'active' : ''} onClick={() => setViewMode('logs')} type="button">日志</button>
              <button className={viewMode === 'dashboard' ? 'active' : ''} onClick={() => setViewMode('dashboard')} type="button">概览</button>
            </div>
            <label className="logsSearch">
              <img src="/logs-ui/search.png" alt="" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="搜索日志、状态、模型" />
            </label>
          </div>
          <div className="logsToolbarEnd">

            <div className="logsFilters">
              <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} aria-label="运行状态筛选">
                <option value="all">全部状态</option>
                <option value="succeeded">成功</option>
                <option value="failed">失败</option>
                <option value="running">运行中</option>
                <option value="pending">等待中</option>
              </select>
              <select value={sort} onChange={(event) => setSort(event.target.value)} aria-label="排序字段">
                <option value="created_at">按时间</option>
                <option value="duration_ms">按耗时</option>
                <option value="tokens">按 Tokens</option>
                <option value="workflow_name">按名称</option>
                <option value="status">按状态</option>
              </select>
              <button type="button" className="logsIconButton" onClick={() => setOrder((value) => value === 'desc' ? 'asc' : 'desc')} title={order === 'desc' ? '切换为升序' : '切换为降序'}>
                {order === 'desc' ? '降序' : '升序'}<img src="/logs-ui/sort.png" alt="" />
              </button>
            </div>
          </div>
        </div>
        {error ? <div className="logsError">{error}</div> : null}

        {viewMode === 'dashboard' ? (
          <section className="logsDashboard">
            <div className="logsMetricCard"><span>运行总数</span><strong>{dashboard.total}</strong><small>当前筛选范围</small></div>
            <div className="logsMetricCard success"><span>成功</span><strong>{dashboard.succeeded}</strong><small>{dashboard.total ? Math.round(dashboard.succeeded / dashboard.total * 100) : 0}% 成功率</small></div>
            <div className="logsMetricCard danger"><span>失败</span><strong>{dashboard.failed}</strong><small>{dashboard.running} 条正在执行</small></div>
            <div className="logsMetricCard"><span>平均耗时</span><strong>{formatDuration(dashboard.averageDuration)}</strong><small>{dashboard.totalTokens.toLocaleString()} Tokens</small></div>
            <div className="logsStatusSummary">
              <h2>运行状态分布</h2>
              {[
                ['成功', dashboard.succeeded, 'success'],
                ['失败', dashboard.failed, 'error'],
                ['进行中', dashboard.running, 'running'],
              ].map(([label, count, tone]) => (
                <div className="logsStatusSummaryRow" key={String(label)}>
                  <span>{label}</span>
                  <div><i className={String(tone)} style={{ width: `${dashboard.total ? Number(count) / dashboard.total * 100 : 0}%` }} /></div>
                  <strong>{count}</strong>
                </div>
              ))}
            </div>
          </section>
        ) : (
          <div className={`logsWorkbench ${activeRun ? 'detailOpen' : ''}`}>
            <WorkflowRunList runs={filteredRuns} activeRunId={activeRun?.id || null} onSelect={selectWorkflowRun} loading={loading} userLabel={userEmail} />

            {activeRun ? (
              <aside className="logsDetailPane">
                <div className="logsDrawerHeader">
                  <strong>运行详情</strong>
                  <div>
                    <button disabled={selectedRunIndex <= 0} onClick={() => navigateWorkflowRun(-1)} title="上一条" type="button"><ChevronUp size={16} /></button>
                    <button disabled={selectedRunIndex < 0 || selectedRunIndex >= filteredRuns.length - 1} onClick={() => navigateWorkflowRun(1)} title="下一条" type="button"><ChevronDown size={16} /></button>
                    <button onClick={() => setSelectedRunId(null)} title="关闭详情" type="button"><X size={16} /></button>
                  </div>
                </div>
                <div className="logsDetailTabs">
                  <button type="button" className={detailTab === 'overview' ? 'active' : ''} onClick={() => setDetailTab('overview')}>概览</button>
                  <button type="button" className={detailTab === 'trace' ? 'active' : ''} onClick={() => setDetailTab('trace')}>调用链</button>
                </div>
                <div className="logsDetailBody">
                  {loadingDetailId === activeRun.id ? (
                    <div className="traceEmptyState"><Loader2 size={18} className="spin" /> 正在加载运行详情...</div>
                  ) : detailTab === 'overview' ? (
                    <WorkflowOverview run={activeRun} />
                  ) : (
                    <WorkflowTraceView traceSpans={traceSpans} runStatus={activeRun.status} runDurationMs={activeRun.durationMs} />
                  )}
                </div>
              </aside>
            ) : null}
          </div>
        )}
      </div>
    </section>
  )
}
