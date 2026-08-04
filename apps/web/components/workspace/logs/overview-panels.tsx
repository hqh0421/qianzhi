'use client'

import { useState } from 'react'
import { Check, Copy } from 'lucide-react'
import type { WorkflowRun } from '@/lib/workflows'
import { formatDuration, formatTime, statusClass } from './utils'

const invocationLabels: Record<string, string> = {
  platform: '平台直接运行',
  external_api: '外部 API',
  workflow_tool: '智能体工具调用',
}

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
        <div><span>调用来源</span><strong>{invocationLabels[run.invocationSource || 'platform'] || run.invocationSource}</strong></div>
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
