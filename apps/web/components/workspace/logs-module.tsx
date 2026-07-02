'use client'

import { useMemo, useState } from 'react'
import { Search } from 'lucide-react'
import type { AgentRun } from '@/lib/agents'
import type { WorkflowRun } from '@/lib/workflows'
import { AgentOverview, WorkflowOverview } from '@/components/workspace/logs/overview-panels'
import { AgentRunList, WorkflowRunList, statusLabels } from '@/components/workspace/logs/run-list'
import { WorkflowTraceView } from '@/components/workspace/logs/trace-view'
import { formatDuration } from '@/components/workspace/logs/utils'

export function LogsModule({ workflowRun, workflowRuns, agentRuns }: { workflowRun: WorkflowRun | null; workflowRuns: WorkflowRun[]; agentRuns: AgentRun[] }) {
  const runs = workflowRuns.length ? workflowRuns : workflowRun ? [workflowRun] : []
  const [activeTab, setActiveTab] = useState<'workflow' | 'agent'>('workflow')
  const [selectedRunId, setSelectedRunId] = useState<string | null>(runs[0]?.id || null)
  const [selectedAgentRunId, setSelectedAgentRunId] = useState<string | null>(agentRuns[0]?.id || null)
  const [detailTab, setDetailTab] = useState<'overview' | 'trace'>('trace')
  const [search, setSearch] = useState('')

  const filteredRuns = useMemo(
    () => runs.filter((run) => `${run.workflowName} ${run.status} ${run.model}`.toLowerCase().includes(search.toLowerCase())),
    [runs, search],
  )
  const activeRun = filteredRuns.find((run) => run.id === selectedRunId) || filteredRuns[0] || null
  const traceSpans = activeRun?.traceSpans || []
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
          <label className="logsSearch">
            <Search size={15} />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="搜索日志、状态、模型..." />
          </label>
        </div>

        {activeTab === 'workflow' ? (
          <div className="logsWorkbench">
            <WorkflowRunList runs={filteredRuns} activeRunId={activeRun?.id || null} onSelect={(run) => setSelectedRunId(run.id)} />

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
                detailTab === 'overview' ? (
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
