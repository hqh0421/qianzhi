'use client'

import { Bot, ListChecks } from 'lucide-react'
import type { WorkflowRun } from '@/lib/workflows'
import type { AgentRun } from '@/lib/agents'

const statusLabels = { idle: '等待', running: '运行中', succeeded: '已完成', failed: '失败' } as const

export function LogsModule({ workflowRun, agentRuns }: { workflowRun: WorkflowRun | null; agentRuns: AgentRun[] }) {
  return (
    <section className="modulePage">
      <header><span>审计与日志</span><h1>运行记录</h1></header>
      <div className="logsPage">
        <section>
          <h2>工作流</h2>
          {(workflowRun?.steps || []).length ? (
            workflowRun?.steps.map((step) => (
              <div key={step.nodeId}><ListChecks size={16} /><strong>{step.title}</strong><span>{statusLabels[step.status]}</span></div>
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
