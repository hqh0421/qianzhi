'use client'

import { useState } from 'react'
import { Bot, ChevronDown, ChevronRight, Cpu, Wrench } from 'lucide-react'
import type { WorkflowTraceSpan } from '@/lib/workflows'
import { formatDuration, formatTime, statusClass } from './utils'

function spanIcon(type: string) {
  if (type === 'tool') return <Wrench size={14} />
  if (type === 'model' || type === 'agent') return <Bot size={14} />
  return <Cpu size={14} />
}

function traceTokenText(span: WorkflowTraceSpan) {
  const total = span.tokens?.total
  return typeof total === 'number' && total > 0 ? `${total} tokens` : ''
}

function TraceTree({
  spans,
  selectedId,
  onSelect,
}: {
  spans: WorkflowTraceSpan[]
  selectedId: string | null
  onSelect: (span: WorkflowTraceSpan) => void
}) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})

  const renderSpan = (span: WorkflowTraceSpan, depth = 0) => {
    const children = span.children || []
    const canExpand = children.length > 0
    const isExpanded = expanded[span.id] ?? true
    return (
      <div key={span.id} className="traceTreeNode">
        <button
          type="button"
          className={`traceTreeRow ${selectedId === span.id ? 'selected' : ''}`}
          style={{ paddingLeft: `${12 + depth * 16}px` }}
          onClick={() => onSelect(span)}
        >
          <span
            className="traceTreeChevron"
            onClick={(event) => {
              if (!canExpand) return
              event.stopPropagation()
              setExpanded((prev) => ({ ...prev, [span.id]: !isExpanded }))
            }}
          >
            {canExpand ? (isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />) : <span style={{ width: 14, display: 'inline-block' }} />}
          </span>
          <span className={`traceTreeType kind-${span.type}`}>{spanIcon(span.type)}</span>
          <span className="traceTreeLabel">{span.name}</span>
          <span className={`traceTreeStatus ${statusClass(span.status)}`}>{span.status === 'error' ? 'Error' : 'Success'}</span>
          <span className="traceTreeDuration">{formatDuration(span.duration)}</span>
        </button>
        {canExpand && isExpanded ? children.map((child) => renderSpan(child, depth + 1)) : null}
      </div>
    )
  }

  return <div className="traceTree">{spans.map((span) => renderSpan(span))}</div>
}

function TraceDetail({ span }: { span: WorkflowTraceSpan | null }) {
  if (!span) return <div className="traceEmptyState">选择左侧一个 span 查看详情。</div>

  return (
    <div className="traceDetailPane">
      <div className="traceDetailHeader">
        <div>
          <h3>{span.name}</h3>
          <p>{span.type} · {span.status === 'error' ? 'Error' : 'Success'} · {formatDuration(span.duration)}</p>
        </div>
        <span className={`traceStatusBadge ${statusClass(span.status)}`}>{span.status === 'error' ? '失败' : '成功'}</span>
      </div>

      <div className="traceMetaGrid">
        <div><span>类型</span><strong>{span.type}</strong></div>
        <div><span>耗时</span><strong>{formatDuration(span.duration)}</strong></div>
        <div><span>开始</span><strong>{formatTime(span.startTime)}</strong></div>
        <div><span>结束</span><strong>{formatTime(span.endTime)}</strong></div>
        <div><span>模型</span><strong>{span.model || '—'}</strong></div>
        <div><span>Tokens</span><strong>{traceTokenText(span) || '—'}</strong></div>
        <div><span>Finish Reason</span><strong>{span.finishReason || '—'}</strong></div>
        <div><span>Block ID</span><strong>{span.blockId || '—'}</strong></div>
      </div>

      {span.errorMessage ? (
        <div className="traceCodeCard error">
          <h4>错误</h4>
          <pre>{span.errorMessage}</pre>
        </div>
      ) : null}

      {span.input && Object.keys(span.input).length ? (
        <div className="traceCodeCard">
          <h4>输入</h4>
          <pre>{JSON.stringify(span.input, null, 2)}</pre>
        </div>
      ) : null}

      {span.output && Object.keys(span.output).length ? (
        <div className="traceCodeCard">
          <h4>输出</h4>
          <pre>{JSON.stringify(span.output, null, 2)}</pre>
        </div>
      ) : null}

      {span.modelToolCalls?.length ? (
        <div className="traceCodeCard">
          <h4>模型请求的工具</h4>
          <pre>{JSON.stringify(span.modelToolCalls, null, 2)}</pre>
        </div>
      ) : null}
    </div>
  )
}

export function WorkflowTraceView({ traceSpans, runStatus, runDurationMs }: { traceSpans: WorkflowTraceSpan[]; runStatus: string; runDurationMs: number }) {
  const [selectedSpanId, setSelectedSpanId] = useState<string | null>(traceSpans[0]?.id || null)

  const allSpans: WorkflowTraceSpan[] = []
  const walk = (spans: WorkflowTraceSpan[]) => {
    spans.forEach((span) => {
      allSpans.push(span)
      if (span.children?.length) walk(span.children)
    })
  }
  walk(traceSpans)

  const selectedSpan = allSpans.find((span) => span.id === selectedSpanId) || traceSpans[0] || null

  if (!traceSpans.length) {
    return <div className="traceEmptyState">暂无 Trace 明细。运行工作流后会展示每一步输入、输出、耗时和错误。</div>
  }

  return (
    <div className="traceWorkbench">
      <div className="tracePaneHeader">
        <span className={`traceStatusBadge ${statusClass(runStatus)}`}>{runStatus === 'failed' ? '失败' : runStatus === 'running' ? '运行中' : '成功'}</span>
        <span>{formatDuration(runDurationMs)}</span>
        <span>{allSpans.length} spans</span>
      </div>
      <div className="traceGrid">
        <div className="traceTreePane">
          <TraceTree spans={traceSpans} selectedId={selectedSpan?.id || null} onSelect={(span) => setSelectedSpanId(span.id)} />
        </div>
        <TraceDetail span={selectedSpan} />
      </div>
    </div>
  )
}
