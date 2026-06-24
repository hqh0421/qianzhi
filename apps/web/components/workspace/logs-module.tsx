'use client'

import { Bot, ListChecks } from 'lucide-react'
import type { WorkflowRun } from '@/lib/workflows'
import type { AgentRun } from '@/lib/agents'

const statusLabels = { idle: '等待', pending: '等待', running: '运行中', succeeded: '已完成', failed: '失败', skipped: '已跳过' } as const

export function LogsModule({ workflowRun, workflowRuns, agentRuns }: { workflowRun: WorkflowRun | null; workflowRuns: WorkflowRun[]; agentRuns: AgentRun[] }) {
  const runs = workflowRuns.length ? workflowRuns : workflowRun ? [workflowRun] : []
  return (
    <section className="modulePage">
      <header><span>审计与日志</span><h1>运行记录</h1></header>
      <div className="logsPage">
        <section>
          <h2>工作流</h2>
          {runs.length ? (
            runs.map((run) => (
              <div key={run.id}><ListChecks size={16} /><strong>{run.workflowName}</strong><span>{statusLabels[run.status] ?? run.status}</span></div>
            ))
          ) : <p>暂无工作流运行记录。</p>}
        </section>
        <section>
          <h2>智能体</h2>
          {agentRuns.length ? (
            agentRuns.map((run) => (
              <div key={run.id}><Bot size={16} /><strong>{run.agentName}</strong><span>{run.model}</span></div>
            ))
          ) : <p>暂无智能体运行记录。</p>}
        </section>
      </div>
    </section>
  )
}
