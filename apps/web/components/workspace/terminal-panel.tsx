'use client'

import { useEffect, useMemo, useState } from 'react'
import { ChevronDown, MoreHorizontal, Search, Trash2, Upload } from 'lucide-react'
import type { WorkflowRun } from '@/lib/workflows'
import { MarkdownRenderer } from '@/components/ui/markdown'

type TerminalTab = 'logs' | 'output' | 'input'
type DetailTab = 'output' | 'input' | 'error' | 'raw'
type Step = WorkflowRun['steps'][number]
type JsonRecord = Record<string, unknown>

const terminalLabels: Record<TerminalTab, string> = { logs: '运行日志', output: '输出结果', input: '输入数据' }
const statusLabels: Record<string, string> = {
  idle: '等待',
  pending: '等待',
  running: '运行中',
  succeeded: '已完成',
  failed: '失败',
  skipped: '已跳过',
}

function formatDuration(ms?: number) {
  if (!ms) return '0ms'
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

function hasMeaningfulValue(value: unknown) {
  if (value === undefined || value === null || value === '') return false
  if (Array.isArray(value)) return value.length > 0
  if (typeof value === 'object') return Object.keys(value).length > 0
  return true
}

function stepKey(step: Step, index: number) {
  return `${step.nodeId}-${index}`
}

function getDefaultStepKey(steps: Step[]) {
  if (!steps.length) return null
  const failedIndex = steps.findIndex((step) => step.status === 'failed')
  const index = failedIndex >= 0 ? failedIndex : steps.length - 1
  return stepKey(steps[index], index)
}

function isRecord(value: unknown): value is JsonRecord {
  return !!value && typeof value === 'object' && !Array.isArray(value)
}

function valueType(value: unknown) {
  if (Array.isArray(value)) return `array · ${value.length}`
  if (value === null) return 'null'
  return typeof value
}

function stringifyInline(value: unknown) {
  if (value === undefined || value === null || value === '') return '暂无数据'
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value, null, 2)
}

function ResultValue({ value, depth = 0 }: { value: unknown; depth?: number }) {
  if (!hasMeaningfulValue(value)) return <p className="resultEmpty">暂无数据</p>

  if (Array.isArray(value)) {
    return (
      <div className="resultList">
        {value.map((item, index) => (
          <details className="resultNested" key={index} open={depth < 1}>
            <summary>
              <span>{index + 1}</span>
              <em>{valueType(item)}</em>
            </summary>
            <ResultValue depth={depth + 1} value={item} />
          </details>
        ))}
      </div>
    )
  }

  if (isRecord(value)) {
    return (
      <div className="resultFields">
        {Object.entries(value).map(([key, item]) => (
          <div className="resultField" key={key}>
            <div className="resultFieldMeta">
              <strong>{key}</strong>
              <span>{valueType(item)}</span>
            </div>
            {isRecord(item) || Array.isArray(item) ? (
              <ResultValue depth={depth + 1} value={item} />
            ) : typeof item === 'string' ? (
              <MarkdownRenderer content={item} />
            ) : (
              <p>{stringifyInline(item)}</p>
            )}
          </div>
        ))}
      </div>
    )
  }

  if (typeof value === 'string') {
    return <MarkdownRenderer content={value} />
  }
  return <p className="resultScalar">{stringifyInline(value)}</p>
}

export function TerminalPanel({
  terminalTab,
  workflowInput,
  workflowRun,
  workflowRuns,
  onTerminalTabChange,
  onWorkflowInputChange,
}: {
  terminalTab: TerminalTab
  workflowInput: string
  workflowRun: WorkflowRun | null
  workflowRuns: WorkflowRun[]
  selectedRunId: string | null
  onTerminalTabChange: (tab: TerminalTab) => void
  onWorkflowInputChange: (value: string) => void
  onSelectRun: (runId: string) => void
}) {
  const [selectedStepKey, setSelectedStepKey] = useState<string | null>(null)
  const [detailTab, setDetailTab] = useState<DetailTab>('output')

  const activeRun = workflowRun || workflowRuns[0] || null
  const activeSteps = activeRun?.steps || []
  const selectedIndex = activeSteps.findIndex((step, index) => stepKey(step, index) === selectedStepKey)
  const fallbackKey = getDefaultStepKey(activeSteps)
  const fallbackIndex = fallbackKey ? activeSteps.findIndex((step, index) => stepKey(step, index) === fallbackKey) : -1
  const selectedStepIndex = selectedIndex >= 0 ? selectedIndex : Math.max(0, fallbackIndex)
  const selectedStep = activeSteps[selectedStepIndex]
  const selectedStepExtra = selectedStep as (Step & { data?: unknown }) | undefined
  const selectedOutput = hasMeaningfulValue(selectedStep?.outputs) ? selectedStep?.outputs : selectedStep?.output
  const selectedRaw = useMemo(() => selectedStep ? {
    nodeId: selectedStep.nodeId,
    title: selectedStep.title,
    type: selectedStep.type,
    status: selectedStep.status,
    durationMs: selectedStep.durationMs ?? 0,
    inputs: selectedStep.inputs,
    outputs: selectedStep.outputs,
    output: selectedStep.output,
    error: selectedStep.error,
    data: selectedStepExtra?.data,
  } : null, [selectedStep, selectedStepExtra?.data])

  useEffect(() => {
    if (!activeRun || !activeSteps.length) {
      setSelectedStepKey(null)
      return
    }
    setSelectedStepKey((current) => {
      if (current && activeSteps.some((step, index) => stepKey(step, index) === current)) return current
      return getDefaultStepKey(activeSteps)
    })
  }, [activeRun?.id, activeSteps])

  const detailValue = detailTab === 'output'
    ? selectedOutput
    : detailTab === 'input'
      ? selectedStep?.inputs
      : detailTab === 'error'
        ? selectedStep?.error
        : selectedRaw

  return (
    <div className="terminalPanel">
      <div className="terminalTabs">
        <div className="terminalTabGroup">
          {(['logs', 'output', 'input'] as const).map((tab) => (
            <button className={terminalTab === tab ? 'active' : ''} key={tab} onClick={() => onTerminalTabChange(tab)} type="button">
              {terminalLabels[tab]}
            </button>
          ))}
        </div>
        <div className="terminalActions">
          <Search size={16} />
          <Trash2 size={16} />
          <Upload size={16} />
          <MoreHorizontal size={16} />
          <ChevronDown size={16} />
        </div>
      </div>
      <div className="terminalBody">
        {terminalTab === 'logs' && (
          <div className="runLogLayout">
            <section className="runStepList">
              <div className="runStepHeader">
                <span>节点</span>
                <span>状态</span>
                <span>耗时</span>
              </div>
              {activeSteps.length ? activeSteps.map((step, index) => {
                const key = stepKey(step, index)
                return (
                  <button className={key === selectedStepKey ? 'runStepRow active' : 'runStepRow'} key={`${activeRun?.id}-${key}`} onClick={() => setSelectedStepKey(key)} type="button">
                    <span className={`logIcon type-${step.type}`}>{index + 1}</span>
                    <strong>{step.title}</strong>
                    <small>{statusLabels[step.status] || step.status}</small>
                    <em>{formatDuration(step.durationMs)}</em>
                  </button>
                )
              }) : <p className="terminalEmpty">当前工作流暂无运行节点。</p>}
            </section>

            <section className="runDetailPreview">
              <header>
                <span>节点详情</span>
                <strong>{selectedStep ? `${selectedStep.title} · ${statusLabels[selectedStep.status] || selectedStep.status}` : '暂无节点'}</strong>
              </header>
              <div className="stepDetailTabs">
                {(['output', 'input', 'error', 'raw'] as const).map((tab) => (
                  <button className={detailTab === tab ? 'active' : ''} key={tab} onClick={() => setDetailTab(tab)} type="button">
                    {tab === 'output' ? '输出' : tab === 'input' ? '输入' : tab === 'error' ? '错误' : '原始'}
                  </button>
                ))}
              </div>
              <div className="resultViewer">
                <ResultValue value={detailValue} />
              </div>
            </section>
          </div>
        )}
        {terminalTab === 'output' && (
          <div className="outputPane"><ResultValue value={activeRun?.output} /></div>
        )}
        {terminalTab === 'input' && (
          <div className="inputPane"><textarea onChange={(event) => onWorkflowInputChange(event.target.value)} rows={7} value={workflowInput} /></div>
        )}
      </div>
    </div>
  )
}
