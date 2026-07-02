'use client'

import { Bot, ListChecks } from 'lucide-react'
import type { AgentRun } from '@/lib/agents'
import type { WorkflowRun } from '@/lib/workflows'
import { formatTime, statusClass } from './utils'

export const statusLabels = { idle: '等待', pending: '等待', running: '运行中', succeeded: '成功', failed: '失败', skipped: '已跳过' } as const

export function WorkflowRunList({
  runs,
  activeRunId,
  onSelect,
}: {
  runs: WorkflowRun[]
  activeRunId: string | null
  onSelect: (run: WorkflowRun) => void
}) {
  return (
    <section className="logsRunList">
      <h2>Workflow Runs</h2>
      {runs.length ? runs.map((run) => (
        <button
          type="button"
          key={run.id}
          className={`logsRunRow ${activeRunId === run.id ? 'active' : ''}`}
          onClick={() => onSelect(run)}
        >
          <div className="logsRunPrimary">
            <ListChecks size={16} />
            <strong>{run.workflowName}</strong>
          </div>
          <div className="logsRunMeta">
            <span>{formatTime(run.createdAt)}</span>
            <span className={`traceStatusBadge ${statusClass(run.status)}`}>{statusLabels[run.status] ?? run.status}</span>
          </div>
        </button>
      )) : <p>暂无工作流运行记录。</p>}
    </section>
  )
}

export function AgentRunList({
  runs,
  activeRunId,
  onSelect,
}: {
  runs: AgentRun[]
  activeRunId: string | null
  onSelect: (run: AgentRun) => void
}) {
  return (
    <section className="logsRunList">
      <h2>Agent Runs</h2>
      {runs.length ? runs.map((run) => (
        <button
          type="button"
          key={run.id}
          className={`logsRunRow ${activeRunId === run.id ? 'active' : ''}`}
          onClick={() => onSelect(run)}
        >
          <div className="logsRunPrimary">
            <Bot size={16} />
            <strong>{run.agentName}</strong>
          </div>
          <div className="logsRunMeta">
            <span>{formatTime(run.createdAt)}</span>
            <span>{run.model}</span>
          </div>
        </button>
      )) : <p>暂无智能体运行记录。</p>}
    </section>
  )
}
