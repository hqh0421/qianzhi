'use client'

import type { WorkflowRun } from '@/lib/workflows'
import { formatDuration, formatTime, statusClass } from './utils'

export const statusLabels = { idle: '等待', pending: '等待运行', queued: '排队中', running: '运行中', succeeded: '成功', failed: '失败', cancelled: '已停止', paused: '已暂停', skipped: '已跳过' } as const
const invocationLabels: Record<string, string> = { platform: '平台', external_api: '外部 API', workflow_tool: '智能体工具' }

function RunStatus({ status }: { status: WorkflowRun['status'] }) {
  const label = (statusLabels as Record<string, string>)[status] ?? (status === 'waiting_approval' ? '待审批' : status)
  const asset = status === 'succeeded'
    ? '/logs-ui/status-success.png'
    : status === 'failed'
      ? '/logs-ui/status-failed.png'
      : status === 'waiting_approval'
        ? '/logs-ui/status-pending.png'
        : ''
  return asset
    ? <img className="logsStatusAsset" src={asset} alt={label} />
    : <span className={`traceStatusBadge ${statusClass(status)}`}>{label}</span>
}

export function WorkflowRunList({
  runs,
  activeRunId,
  onSelect,
  loading = false,
  userLabel = '—',
}: {
  runs: WorkflowRun[]
  activeRunId: string | null
  onSelect: (run: WorkflowRun) => void
  loading?: boolean
  userLabel?: string
}) {
  return (
    <section className="logsRunList">
      <div className="logsTableHeader" role="row">
        <span>工作流</span>
        <span>用户</span>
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
            <img src="/logs-ui/workflow.png" alt="" />
            <span>
              <strong>{run.workflowName || run.id}</strong>
              <small>{invocationLabels[run.invocationSource || 'platform'] || run.invocationSource} · {run.id}</small>
            </span>
          </div>
          <span className="logsRunUser" title={userLabel}>{userLabel}</span>
          <span className="logsRunDate">{formatTime(run.createdAt)}</span>
          <span className="logsRunStatus"><RunStatus status={run.status} /></span>
          <span className="logsRunModel" title={run.model || '—'}>{run.model || '—'}</span>
          <span className="logsRunNumber">{run.tokens || 0}</span>
          <span className="logsRunNumber">{formatDuration(run.durationMs)}</span>
        </button>
      )) : <div className="logsRunEmpty">暂无工作流运行记录。</div>}
    </section>
  )
}
