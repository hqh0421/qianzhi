'use client'

import { ListChecks } from 'lucide-react'
import type { WorkflowRun } from '@/lib/workflows'
import { formatDuration, formatTime, statusClass } from './utils'

export const statusLabels = { idle: '等待', pending: '等待', running: '运行中', succeeded: '成功', failed: '失败', cancelled: '已停止', skipped: '已跳过' } as const
const invocationLabels: Record<string, string> = { platform: '平台', external_api: '外部 API', workflow_tool: '智能体工具' }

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
              <small>{invocationLabels[run.invocationSource || 'platform'] || run.invocationSource} · {run.id}</small>
            </span>
          </div>
          <span className="logsRunDate">{formatTime(run.createdAt)}</span>
          <span><span className={`traceStatusBadge ${statusClass(run.status)}`}>{(statusLabels as Record<string, string>)[run.status] ?? (run.status === 'waiting_approval' ? '待审批' : run.status)}</span></span>
          <span className="logsRunModel" title={run.model || '—'}>{run.model || '—'}</span>
          <span className="logsRunNumber">{run.tokens || 0}</span>
          <span className="logsRunNumber">{formatDuration(run.durationMs)}</span>
        </button>
      )) : <div className="logsRunEmpty">暂无工作流运行记录。</div>}
    </section>
  )
}
