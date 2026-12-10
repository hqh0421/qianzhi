'use client'

import { useEffect, useMemo, useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  X,
} from 'lucide-react'
import { fetchAllWorkflowRuns, fetchWorkflowRunDetail, pauseWorkflowRun, resumeWorkflowRun, retryWorkflowRun, type WorkflowRun } from '@/lib/workflows'
import { getCurrentUser } from '@/lib/auth-session'
import { WorkflowOverview } from '@/components/workspace/logs/overview-panels'
import { WorkflowRunList } from '@/components/workspace/logs/run-list'
import { WorkflowTraceView } from '@/components/workspace/logs/trace-view'
import { formatDuration } from '@/components/workspace/logs/utils'
import { logPath, pushWorkspaceRecordPath, routeRecordId } from '@/lib/workspace-route'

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
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [loading, setLoading] = useState(false)
  const [loadingDetailId, setLoadingDetailId] = useState<string | null>(null)
  const [retryingRunId, setRetryingRunId] = useState<string | null>(null)
  const [busyRunId, setBusyRunId] = useState<string | null>(null)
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
      const requestedRunId = routeRecordId(window.location.pathname, 'logs')
        || new URLSearchParams(window.location.search).get('runId')
      let resolvedRuns = nextRuns
      let nextSelectedId = requestedRunId || (
        selectedRunId && nextRuns.some((run) => run.id === selectedRunId) ? selectedRunId : null
      )
      if (requestedRunId && !nextRuns.some((run) => run.id === requestedRunId)) {
        try {
          const detail = await fetchWorkflowRunDetail(requestedRunId)
          resolvedRuns = [{ ...detail.run, steps: detail.steps } as WorkflowRun, ...nextRuns]
        } catch {
          nextSelectedId = null
        }
      }
      setRuns(resolvedRuns)
      setSelectedRunId(nextSelectedId)
      const selectedRun = resolvedRuns.find((run) => run.id === nextSelectedId)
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
      pushWorkspaceRecordPath('/logs')
      return
    }
    setSelectedRunId(run.id)
    pushWorkspaceRecordPath(logPath(run.id))
    setDetailTab('overview')
    await hydrateWorkflowRun(run)
  }

  const filteredRuns = useMemo(
    () => runs,
    [runs],
  )
  const totalPages = Math.max(1, Math.ceil(filteredRuns.length / pageSize))
  const visibleRuns = useMemo(
    () => filteredRuns.slice((page - 1) * pageSize, page * pageSize),
    [filteredRuns, page, pageSize],
  )

  useEffect(() => {
    setPage(1)
  }, [search, statusFilter, sort, order, pageSize])

  useEffect(() => {
    setPage((current) => Math.min(current, totalPages))
  }, [totalPages])
  const activeRun = selectedRunId ? filteredRuns.find((run) => run.id === selectedRunId) || null : null
  const traceSpans = activeRun?.traceSpans?.length ? activeRun.traceSpans : buildStepTraceSpans(activeRun)
  const selectedRunIndex = activeRun ? filteredRuns.findIndex(run => run.id === activeRun.id) : -1

  const dashboard = useMemo(() => {
    const succeeded = runs.filter(run => run.status === 'succeeded').length
    const failed = runs.filter(run => run.status === 'failed').length
    const running = runs.filter(run => run.status !== 'succeeded' && run.status !== 'failed').length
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

  const successPercent = dashboard.total ? dashboard.succeeded / dashboard.total * 100 : 0
  const failedPercent = dashboard.total ? dashboard.failed / dashboard.total * 100 : 0
  const runningPercent = dashboard.total ? dashboard.running / dashboard.total * 100 : 0

  function navigateWorkflowRun(delta: number) {
    const next = filteredRuns[selectedRunIndex + delta]
    if (next) void selectWorkflowRun(next)
  }

  async function pauseRun(run: WorkflowRun) {
    setError('')
    setBusyRunId(run.id)
    try {
      const nextRun = (await pauseWorkflowRun(run.id)).run
      setRuns((items) => [nextRun, ...items.filter((item) => item.id !== nextRun.id)])
      if (activeRun?.id === nextRun.id) setSelectedRunId(nextRun.id)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '暂停运行失败')
    } finally {
      setBusyRunId(null)
    }
  }

  async function resumeRun(run: WorkflowRun) {
    setError('')
    setBusyRunId(run.id)
    try {
      const nextRun = (await resumeWorkflowRun(run.id)).run
      setRuns((items) => [nextRun, ...items.filter((item) => item.id !== nextRun.id)])
      if (activeRun?.id === nextRun.id) setSelectedRunId(nextRun.id)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '恢复运行失败')
    } finally {
      setBusyRunId(null)
    }
  }

  async function retryRun(run: WorkflowRun) {
    setRetryingRunId(run.id)
    setError('')
    try {
      const result = await retryWorkflowRun(run.id)
      const nextRun = result.run
      setRuns((items) => [nextRun, ...items.filter((item) => item.id !== nextRun.id)])
      setSelectedRunId(nextRun.id)
      pushWorkspaceRecordPath(logPath(nextRun.id))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '重试工作流失败')
    } finally {
      setRetryingRunId(null)
    }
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
                <option value="queued">排队中</option>
                <option value="paused">已暂停</option>
                <option value="waiting_approval">待审批</option>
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
            <div className="logsMetricsGrid">
              <article className="logsMetricCard">
                <img src="/logs-ui/metric-total.png" alt="" /><span>运行总数</span><strong>{dashboard.total}</strong><small>当前筛选范围</small>
              </article>
              <article className="logsMetricCard">
                <img src="/logs-ui/overview-success.png" alt="" /><span>成功</span><strong>{dashboard.succeeded}</strong><small>成功率：<b>{successPercent.toFixed(1)}%</b></small>
              </article>
              <article className="logsMetricCard">
                <img src="/logs-ui/metric-failed.png" alt="" /><span>失败</span><strong>{dashboard.failed}</strong><small>正在执行：<b>{dashboard.running}</b></small>
              </article>
              <article className="logsMetricCard">
                <img src="/logs-ui/metric-duration.png" alt="" /><span>平均耗时</span><strong>{formatDuration(dashboard.averageDuration)}</strong><small>累计消耗：<b>{dashboard.totalTokens.toLocaleString()}</b> Tokens</small>
              </article>
            </div>
            <div className="logsStatusSummary">
              <div className="logsChartPanel">
                <h2>运行状态分布</h2>
                <div className="logsDonutWrap">
                  <svg className="logsDonutChart" viewBox="0 0 240 180" aria-label={`运行总数 ${dashboard.total}，成功 ${successPercent.toFixed(1)}%，失败 ${failedPercent.toFixed(1)}%，运行中 ${runningPercent.toFixed(1)}%`} role="img">
                    <g className="logsDonutDepthLayer" transform="translate(120 93) scale(1 .72) rotate(-90)">
                      <circle r="70" pathLength="100" />
                    </g>
                    <g className="logsDonutSegments" transform="translate(120 80) scale(1 .72) rotate(-90)">
                      <circle className="success" r="70" pathLength="100" strokeDasharray={`${successPercent} ${100 - successPercent}`} />
                      <circle className="failed" r="70" pathLength="100" strokeDasharray={`${failedPercent} ${100 - failedPercent}`} strokeDashoffset={-successPercent} />
                      <circle className="running" r="70" pathLength="100" strokeDasharray={`${runningPercent} ${100 - runningPercent}`} strokeDashoffset={-(successPercent + failedPercent)} />
                    </g>
                    <text className="logsDonutTotal" x="120" y="86" textAnchor="middle">{dashboard.total}</text>
                  </svg>
                  <div className="logsChartLabel success"><i />运行成功<br /><b>{successPercent.toFixed(1)}%</b></div>
                  <div className="logsChartLabel failed"><i />运行失败<br /><b>{failedPercent.toFixed(1)}%</b></div>
                  <div className="logsChartLabel running"><i />运行中<br /><b>{runningPercent.toFixed(1)}%</b></div>
                </div>
                <div className="logsChartLegend"><span><i className="success" />运行成功</span><span><i className="failed" />运行失败</span><span><i className="running" />运行中</span></div>
              </div>
              <div className="logsStatusTable">
                <div className="logsStatusTableHeader"><span>状态</span><span>数量</span><span>占比</span></div>
                {[
                  ['运行成功', dashboard.succeeded, successPercent, 'success', '/logs-ui/overview-success.png'],
                  ['运行失败', dashboard.failed, failedPercent, 'failed', '/logs-ui/metric-failed.png'],
                  ['运行中', dashboard.running, runningPercent, 'running', '/logs-ui/status-running.png'],
                ].map(([label, count, percent, tone, icon]) => (
                  <div className="logsStatusTableRow" key={String(label)}>
                    <span><img src={String(icon)} alt="" />{label}</span>
                    <strong>{count}</strong>
                    <b>{Number(percent).toFixed(1)}%</b>
                  </div>
                ))}
              </div>
            </div>
          </section>
        ) : (
          <div className={`logsListView${pageSize > 10 ? ' scrollPage' : ''}`}>
          <div className={`logsWorkbench ${activeRun ? 'detailOpen' : ''}`}>
            <WorkflowRunList runs={visibleRuns} activeRunId={activeRun?.id || null} onSelect={selectWorkflowRun} loading={loading} userLabel={userEmail} />

            {activeRun ? (
              <aside className="logsDetailPane">
                <div className="logsDrawerHeader">
                  <strong>运行详情</strong>
                  <div>
                    {activeRun.status === 'running' || activeRun.status === 'queued' ? (
                      <button disabled={busyRunId === activeRun.id} onClick={() => void pauseRun(activeRun)} title="暂停（安全点协作暂停，已完成步骤不重跑）" type="button">
                        <Pause size={16} />
                      </button>
                    ) : null}
                    {activeRun.status === 'paused' ? (
                      <button disabled={busyRunId === activeRun.id} onClick={() => void resumeRun(activeRun)} title="恢复（重新入队，从暂停点继续）" type="button">
                        {busyRunId === activeRun.id ? <Loader2 className="spin" size={16} /> : <Play size={16} />}
                      </button>
                    ) : null}
                    {activeRun.status === 'failed' || activeRun.status === 'cancelled' ? (
                      <button disabled={retryingRunId === activeRun.id} onClick={() => void retryRun(activeRun)} title="从头重试" type="button">
                        {retryingRunId === activeRun.id ? <Loader2 className="spin" size={16} /> : <RotateCcw size={16} />}
                      </button>
                    ) : null}
                    <button disabled={selectedRunIndex <= 0} onClick={() => navigateWorkflowRun(-1)} title="上一条" type="button"><ChevronUp size={16} /></button>
                    <button disabled={selectedRunIndex < 0 || selectedRunIndex >= filteredRuns.length - 1} onClick={() => navigateWorkflowRun(1)} title="下一条" type="button"><ChevronDown size={16} /></button>
                    <button onClick={() => { setSelectedRunId(null); pushWorkspaceRecordPath('/logs') }} title="关闭详情" type="button"><X size={16} /></button>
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
          <footer className="logsPagination" aria-label="运行日志分页">
            <span>共 {filteredRuns.length} 条</span>
            <div>
              <button disabled={page <= 1} onClick={() => setPage((current) => Math.max(1, current - 1))} type="button">上一页</button>
              {Array.from({ length: totalPages }, (_, index) => index + 1).map((pageNumber) => (
                <button className={pageNumber === page ? 'active' : ''} key={pageNumber} onClick={() => setPage(pageNumber)} type="button">{pageNumber}</button>
              ))}
              <button disabled={page >= totalPages} onClick={() => setPage((current) => Math.min(totalPages, current + 1))} type="button">下一页</button>
            </div>
            <label className="logsPageSize">每页<select aria-label="每页条数" value={pageSize} onChange={(event) => setPageSize(Number(event.target.value))}><option value={10}>10 条</option><option value={20}>20 条</option><option value={50}>50 条</option></select></label>
          </footer>
          </div>
        )}
      </div>
    </section>
  )
}
