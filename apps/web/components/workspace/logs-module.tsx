'use client'

import { useEffect, useMemo, useState } from 'react'
import { Loader2, RefreshCw, Search } from 'lucide-react'
import type { AgentRun } from '@/lib/agents'
import { fetchAllWorkflowRuns, fetchWorkflowRunDetail, type WorkflowRun } from '@/lib/workflows'
import { AgentOverview, WorkflowOverview } from '@/components/workspace/logs/overview-panels'
import { AgentRunList, WorkflowRunList, statusLabels } from '@/components/workspace/logs/run-list'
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

export function LogsModule({ workflowRun, workflowRuns, agentRuns }: { workflowRun: WorkflowRun | null; workflowRuns: WorkflowRun[]; agentRuns: AgentRun[] }) {
  const fallbackRuns = workflowRuns.length ? workflowRuns : workflowRun ? [workflowRun] : []
  const [activeTab, setActiveTab] = useState<'workflow' | 'agent'>('workflow')
  const [runs, setRuns] = useState<WorkflowRun[]>(fallbackRuns)
  const [selectedRunId, setSelectedRunId] = useState<string | null>(fallbackRuns[0]?.id || null)
  const [selectedAgentRunId, setSelectedAgentRunId] = useState<string | null>(agentRuns[0]?.id || null)
  const [detailTab, setDetailTab] = useState<'overview' | 'trace'>('trace')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [sort, setSort] = useState('created_at')
  const [order, setOrder] = useState<'asc' | 'desc'>('desc')
  const [loading, setLoading] = useState(false)
  const [loadingDetailId, setLoadingDetailId] = useState<string | null>(null)
  const [error, setError] = useState('')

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
          : nextRuns[0]?.id || null
      )
      setRuns(nextRuns)
      setSelectedRunId(nextSelectedId)
      const selectedRun = nextRuns.find((run) => run.id === nextSelectedId)
      if (selectedRun) void hydrateWorkflowRun(selectedRun)
    } catch (err) {
      setError(err instanceof Error ? err.message : '运行记录加载失败')
      setRuns(fallbackRuns)
      setSelectedRunId((current) => current || fallbackRuns[0]?.id || null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    const timer = window.setTimeout(() => { void loadRuns() }, 250)
    return () => window.clearTimeout(timer)
  }, [search, statusFilter, sort, order])

  async function selectWorkflowRun(run: WorkflowRun) {
    setSelectedRunId(run.id)
    await hydrateWorkflowRun(run)
  }

  const filteredRuns = useMemo(
    () => runs,
    [runs],
  )
  const activeRun = filteredRuns.find((run) => run.id === selectedRunId) || filteredRuns[0] || null
  const traceSpans = activeRun?.traceSpans?.length ? activeRun.traceSpans : buildStepTraceSpans(activeRun)
  const activeAgentRun = agentRuns.find((run) => run.id === selectedAgentRunId) || agentRuns[0] || null

  return (
    <section className="modulePage">
      <header><span>审计与日志</span><h1>运行记录</h1></header>
      <div className="logsShell">
        <div className="logsToolbar">
          <div className="logsTabs">
            <button type="button" className={activeTab === 'workflow' ? 'active' : ''} onClick={() => setActiveTab('workflow')}>工作流</button>
            <button type="button" className={activeTab === 'agent' ? 'active' : ''} onClick={() => setActiveTab('agent')}>智能体</button>
          </div>
          {activeTab === 'workflow' ? (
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
                {order === 'desc' ? '降序' : '升序'}
              </button>
              <button type="button" className="logsIconButton" onClick={() => void loadRuns()} title="刷新运行记录">
                {loading ? <Loader2 size={14} className="spin" /> : <RefreshCw size={14} />}
              </button>
            </div>
          ) : null}
          <label className="logsSearch">
            <Search size={15} />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="搜索日志、状态、模型..." />
          </label>
        </div>
        {error ? <div className="logsError">{error}</div> : null}

        {activeTab === 'workflow' ? (
          <div className="logsWorkbench">
            <WorkflowRunList runs={filteredRuns} activeRunId={activeRun?.id || null} onSelect={selectWorkflowRun} loading={loading} />

            <section className="logsDetailPane">
              <div className="logsDetailHeader">
                <div>
                  <h2>{activeRun?.workflowName || 'Log Details'}</h2>
                  <p>{activeRun ? `${statusLabels[activeRun.status] ?? activeRun.status} · ${formatDuration(activeRun.durationMs)} · ${activeRun.tokens || 0} tokens` : '选择一条运行记录查看详情'}</p>
                </div>
                <div className="logsDetailTabs">
                  <button type="button" className={detailTab === 'overview' ? 'active' : ''} onClick={() => setDetailTab('overview')}>Overview</button>
                  <button type="button" className={detailTab === 'trace' ? 'active' : ''} onClick={() => setDetailTab('trace')}>Trace</button>
                </div>
              </div>

              {activeRun ? (
                loadingDetailId === activeRun.id ? (
                  <div className="traceEmptyState"><Loader2 size={18} className="spin" /> 正在加载运行详情...</div>
                ) : detailTab === 'overview' ? (
                  <WorkflowOverview run={activeRun} />
                ) : (
                  <WorkflowTraceView traceSpans={traceSpans} runStatus={activeRun.status} runDurationMs={activeRun.durationMs} />
                )
              ) : <div className="traceEmptyState">暂无运行记录。</div>}
            </section>
          </div>
        ) : (
          <div className="logsAgentGrid">
            <AgentRunList runs={agentRuns} activeRunId={activeAgentRun?.id || null} onSelect={(run) => setSelectedAgentRunId(run.id)} />
            <section className="logsDetailPane">
              {activeAgentRun ? (
                <>
                  <div className="logsDetailHeader">
                    <div>
                      <h2>{activeAgentRun.agentName}</h2>
                      <p>{activeAgentRun.model} · {formatDuration(activeAgentRun.durationMs)} · {activeAgentRun.tokens} tokens</p>
                    </div>
                  </div>
                  <AgentOverview run={activeAgentRun} />
                </>
              ) : <div className="traceEmptyState">暂无智能体运行记录。</div>}
            </section>
          </div>
        )}
      </div>
    </section>
  )
}
