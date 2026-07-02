'use client'

import type { AgentRun } from '@/lib/agents'
import type { WorkflowRun } from '@/lib/workflows'
import { formatDuration } from './utils'

export function WorkflowOverview({ run }: { run: WorkflowRun }) {
  return (
    <div className="logsOverview">
      <div className="traceMetaGrid">
        <div><span>状态</span><strong>{run.status}</strong></div>
        <div><span>模型</span><strong>{run.model}</strong></div>
        <div><span>耗时</span><strong>{formatDuration(run.durationMs)}</strong></div>
        <div><span>Tokens</span><strong>{run.tokens}</strong></div>
        <div><span>步骤数</span><strong>{run.steps.length}</strong></div>
        <div><span>Trace spans</span><strong>{run.traceSummary?.spanCount ?? run.traceSpans?.length ?? 0}</strong></div>
      </div>
      <div className="traceCodeCard">
        <h4>输入</h4>
        <pre>{run.input || '—'}</pre>
      </div>
      <div className="traceCodeCard">
        <h4>输出预览</h4>
        <pre>{run.output || '—'}</pre>
      </div>
    </div>
  )
}

export function AgentOverview({ run }: { run: AgentRun }) {
  return (
    <div className="logsOverview">
      <div className="traceMetaGrid">
        <div><span>状态</span><strong>{run.status}</strong></div>
        <div><span>模型</span><strong>{run.model}</strong></div>
        <div><span>耗时</span><strong>{formatDuration(run.durationMs)}</strong></div>
        <div><span>Tokens</span><strong>{run.tokens}</strong></div>
      </div>
      <div className="traceCodeCard">
        <h4>输入</h4>
        <pre>{JSON.stringify(run.input, null, 2)}</pre>
      </div>
      <div className="traceCodeCard">
        <h4>输出</h4>
        <pre>{run.output}</pre>
      </div>
      <div className="traceEmptyState compact">当前 Agent Run 还没有结构化 trace，后续会接入 AgentRuntime iteration trace 持久化。</div>
    </div>
  )
}
