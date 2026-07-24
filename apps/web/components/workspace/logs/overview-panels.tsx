'use client'

import { useState } from 'react'
import { Check, Copy } from 'lucide-react'
import type { AgentRun } from '@/lib/agents'
import type { WorkflowRun } from '@/lib/workflows'
import { formatDuration, formatTime, statusClass } from './utils'

export function WorkflowOverview({ run }: { run: WorkflowRun }) {
  const [copied, setCopied] = useState(false)

  async function copyRunId() {
    try {
      await navigator.clipboard.writeText(run.id)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1400)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="logsOverview">
      <div className="logsOverviewIntro">
        <div><span>运行时间</span><strong>{formatTime(run.createdAt)}</strong></div>
        <div><span>工作流</span><strong>{run.workflowName || '—'}</strong></div>
      </div>
      <div className="logsOverviewFacts">
        <button onClick={() => void copyRunId()} type="button">
          <span>运行 ID</span>
          <strong>{copied ? '已复制' : run.id}</strong>
          {copied ? <Check size={14} /> : <Copy size={14} />}
        </button>
        <div><span>状态</span><strong><i className={`logsStatusDot ${statusClass(run.status)}`} />{run.status === 'failed' ? '失败' : run.status === 'running' ? '运行中' : '成功'}</strong></div>
        <div><span>调用类型</span><strong>工作流调用</strong></div>
        <div><span>耗时</span><strong>{formatDuration(run.durationMs)}</strong></div>
        <div><span>模型</span><strong title={run.model}>{run.model || '—'}</strong></div>
        <div><span>Tokens</span><strong>{run.tokens || 0}</strong></div>
        <div><span>步骤数</span><strong>{run.steps.length}</strong></div>
        <div><span>调用跨度</span><strong>{run.traceSummary?.spanCount ?? run.traceSpans?.length ?? 0}</strong></div>
      </div>
      <div className="traceCodeCard logsPayloadCard">
        <h4>输入</h4>
        <pre>{run.input || '—'}</pre>
      </div>
      <div className="traceCodeCard logsPayloadCard">
        <h4>输出</h4>
        <pre>{run.output || '—'}</pre>
      </div>
    </div>
  )
}

export function AgentOverview({ run }: { run: AgentRun }) {
  return (
    <div className="logsOverview">
      <div className="logsOverviewIntro">
        <div><span>运行时间</span><strong>{formatTime(run.createdAt)}</strong></div>
        <div><span>智能体</span><strong>{run.agentName}</strong></div>
      </div>
      <div className="logsOverviewFacts">
        <div><span>运行 ID</span><strong>{run.id}</strong></div>
        <div><span>状态</span><strong>{run.status}</strong></div>
        <div><span>模型</span><strong>{run.model}</strong></div>
        <div><span>耗时</span><strong>{formatDuration(run.durationMs)}</strong></div>
        <div><span>Tokens</span><strong>{run.tokens}</strong></div>
      </div>
      <div className="traceCodeCard logsPayloadCard">
        <h4>输入</h4>
        <pre>{JSON.stringify(run.input, null, 2)}</pre>
      </div>
      <div className="traceCodeCard logsPayloadCard">
        <h4>输出</h4>
        <pre>{run.output}</pre>
      </div>
    </div>
  )
}
