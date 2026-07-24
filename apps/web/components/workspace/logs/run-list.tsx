'use client'

import { Bot, ListChecks } from 'lucide-react'
import type { AgentRun } from '@/lib/agents'
import type { WorkflowRun } from '@/lib/workflows'
import { formatDuration, formatTime, statusClass } from './utils'

export const statusLabels = { idle: '等待', pending: '等待', running: '运行中', succeeded: '成功', failed: '失败', skipped: '已跳过' } as const

export function WorkflowRunList({
  runs,
  activeRunId,
  onSelect,
  loading = false,
}: {
  runs: WorkflowRun[]
  activeRunId: string | null
  onSelect: (run: WorkflowRun) => void
  loading?: boolean
}) {
  return (
    <section className="logsRunList">
      <div className="logsTableHeader" role="row">
        <span>工作流</span>
        <span>日期</span>
        <span>状态</span>
        <span>模型</span>
        <span>Tokens</span>
        <span>耗时</span>
      </div>
      {loading ? (
        <div className="logsRunEmpty">正在加载工作流运行记录...</div>
      ) : runs.length ? runs.map((run) => (
        <button
          aria-pressed={activeRunId === run.id}
          type="button"
          key={run.id}
          className={`logsRunRow ${activeRunId === run.id ? 'active' : ''}`}
          onClick={() => onSelect(run)}
          role="row"
        >
          <div className="logsRunPrimary">
            <ListChecks size={16} />
            <span>
              <strong>{run.workflowName || run.id}</strong>
              <small>{run.id}</small>
            </span>
          </div>
          <span className="logsRunDate">{formatTime(run.createdAt)}</span>
          <span><span className={`traceStatusBadge ${statusClass(run.status)}`}>{statusLabels[run.status] ?? run.status}</span></span>
          <span className="logsRunModel" title={run.model || '—'}>{run.model || '—'}</span>
          <span className="logsRunNumber">{run.tokens || 0}</span>
          <span className="logsRunNumber">{formatDuration(run.durationMs)}</span>
        </button>
      )) : <div className="logsRunEmpty">暂无工作流运行记录。</div>}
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
      <div className="logsTableHeader logsAgentTableHeader" role="row">
        <span>智能体</span>
        <span>日期</span>
        <span>状态</span>
        <span>模型</span>
        <span>Tokens</span>
        <span>耗时</span>
      </div>
      {runs.length ? runs.map((run) => (
        <button
          aria-pressed={activeRunId === run.id}
          type="button"
          key={run.id}
          className={`logsRunRow ${activeRunId === run.id ? 'active' : ''}`}
          onClick={() => onSelect(run)}
          role="row"
        >
          <div className="logsRunPrimary">
            <Bot size={16} />
            <span>
              <strong>{run.agentName}</strong>
              <small>{run.id}</small>
            </span>
          </div>
          <span className="logsRunDate">{formatTime(run.createdAt)}</span>
          <span><span className={`traceStatusBadge ${statusClass(run.status)}`}>{statusLabels[run.status] ?? run.status}</span></span>
          <span className="logsRunModel" title={run.model}>{run.model}</span>
          <span className="logsRunNumber">{run.tokens || 0}</span>
          <span className="logsRunNumber">{formatDuration(run.durationMs)}</span>
        </button>
      )) : <div className="logsRunEmpty">暂无智能体运行记录。</div>}
    </section>
  )
}
