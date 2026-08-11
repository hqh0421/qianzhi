'use client'

import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ArrowDownToLine, ArrowUpFromLine, Braces, Check, ChevronDown, ChevronUp, ClipboardCopy, Download, ExternalLink, Files, History, RefreshCw, RotateCcw, Search, TriangleAlert, Upload, X } from 'lucide-react'
import { publicApiUrl } from '@/lib/api-config'
import type { WorkflowRun } from '@/lib/workflows'
import { fetchWorkflowCheckpoints, revertWorkflowCheckpoint, type WorkflowCheckpoint } from '@/lib/workflows'
import { MarkdownRenderer } from '@/components/ui/markdown'
import { useToastStore } from '@/stores/toast'

type DetailTab = 'output' | 'input' | 'error' | 'raw'
type Step = WorkflowRun['steps'][number]
type JsonRecord = Record<string, unknown>
type RunArtifactFile = { id: string; name: string; mimeType: string; size?: number }

const statusLabels: Record<string, string> = {
  idle: '等待',
  pending: '等待',
  running: '运行中',
  succeeded: '已完成',
  completed: '已完成',
  failed: '失败',
  cancelled: '已停止',
  skipped: '已跳过',
  waiting_approval: '待审批',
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
  return `${step.nodeId}-${step.executionOrder ?? index}`
}

function formatRunTime(value?: string) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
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

function collectArtifactFiles(value: unknown, result = new Map<string, RunArtifactFile>()): Map<string, RunArtifactFile> {
  if (Array.isArray(value)) {
    value.forEach((item) => collectArtifactFiles(item, result))
    return result
  }
  if (!isRecord(value)) return result
  const id = typeof value.id === 'string' ? value.id : typeof value.fileId === 'string' ? value.fileId : ''
  if (id.startsWith('file_')) {
    result.set(id, {
      id,
      name: typeof value.name === 'string' && value.name ? value.name : id,
      mimeType: typeof value.mime_type === 'string' ? value.mime_type : typeof value.mimeType === 'string' ? value.mimeType : 'application/octet-stream',
      size: typeof value.size === 'number' ? value.size : undefined,
    })
  }
  Object.values(value).forEach((item) => collectArtifactFiles(item, result))
  return result
}

function formatFileSize(size?: number) {
  if (size === undefined) return ''
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function formatErrorCode(error?: string) {
  if (!error) return ''
  const match = error.match(/\b(?:HTTP\s*)?(\d{3})\b|\b([A-Z][A-Z0-9_]{2,})\b/)
  return match?.[1] || match?.[2] || ''
}

function ErrorDetail({ error }: { error?: string }) {
  if (!error) return <p className="resultEmpty">该节点没有错误信息。</p>
  const code = formatErrorCode(error)
  const suggestion = /超时|timeout/i.test(error)
    ? '建议检查外部服务状态或适当调大节点超时时间。'
    : /sourceHandle|分支|出口/.test(error)
      ? '建议检查条件、路由或循环节点的分支出口连线。'
      : /授权|权限|credential|unauthorized|forbidden/i.test(error)
        ? '建议检查当前工作区连接、凭据和成员权限。'
        : /不存在|not found/i.test(error)
          ? '建议检查节点引用的模型、知识库、文件或工具是否仍然可用。'
          : '建议检查节点配置和输入；修正后可重新运行。'
  return (
    <div className="errorDetail">
      <div className="errorDetailHeader">
        <strong>错误详情</strong>
        {code ? <span>{code}</span> : null}
      </div>
      <pre>{error}</pre>
      <p className="errorDetailSuggestion">{suggestion}</p>
    </div>
  )
}

/** 高亮搜索关键词（纯文本） */
function HighlightText({ text, search, caseSensitive = false }: { text: string; search: string; caseSensitive?: boolean }) {
  if (!search) return <>{text}</>
  const escaped = search.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const regex = new RegExp(`(${escaped})`, caseSensitive ? 'g' : 'gi')
  const parts = text.split(regex)
  return <>{parts.map((part, i) => regex.test(part) ? <mark key={i} className="searchHighlight">{part}</mark> : part)}</>
}

/** memo 包裹的 MarkdownRenderer，content 不变时不重渲染 */
const StableMarkdown = memo(function StableMarkdown({ content }: { content: string }) {
  return <MarkdownRenderer content={content} />
})

/** 搜索高亮：渲染 markdown 后，用 useLayoutEffect 在 DOM 文本节点中包裹 <mark> */
function SearchableMarkdown({ content, search, caseSensitive }: { content: string; search: string; caseSensitive: boolean }) {
  const ref = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    // 清除旧高亮
    el.querySelectorAll('mark.searchHighlight').forEach((mark) => {
      const parent = mark.parentNode!
      while (mark.firstChild) parent.insertBefore(mark.firstChild, mark)
      parent.removeChild(mark)
      parent.normalize()
    })
    if (!search) return
    // 遍历文本节点，包裹匹配词
    const escaped = search.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    const regex = new RegExp(escaped, caseSensitive ? 'gi' : 'g')
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
    const textNodes: Text[] = []
    while (walker.nextNode()) textNodes.push(walker.currentNode as Text)
    for (const node of textNodes) {
      const text = node.textContent || ''
      regex.lastIndex = 0
      if (!regex.test(text)) continue
      regex.lastIndex = 0
      const frag = document.createDocumentFragment()
      let lastIdx = 0
      let m: RegExpExecArray | null
      while ((m = regex.exec(text)) !== null) {
        if (m.index > lastIdx) frag.appendChild(document.createTextNode(text.slice(lastIdx, m.index)))
        const mark = document.createElement('mark')
        mark.className = 'searchHighlight'
        mark.textContent = m[0]
        frag.appendChild(mark)
        lastIdx = m.index + m[0].length
      }
      if (lastIdx < text.length) frag.appendChild(document.createTextNode(text.slice(lastIdx)))
      node.parentNode!.replaceChild(frag, node)
    }
  }, [search, caseSensitive, content])

  // key 只跟 content 绑定，search 变化不重渲染 markdown
  return <div ref={ref}><StableMarkdown content={content} /></div>
}

function ResultValue({ value, depth = 0, search = '', caseSensitive = false }: { value: unknown; depth?: number; search?: string; caseSensitive?: boolean }) {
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
            <ResultValue depth={depth + 1} value={item} search={search} caseSensitive={caseSensitive} />
          </details>
        ))}
      </div>
    )
  }

  if (isRecord(value)) {
    return (
      <div className="resultFields">
        {Object.entries(value).map(([key, item]) => {
          const keyMatch = search && key.toLowerCase().includes(search.toLowerCase())
          return (
            <div className={`resultField${keyMatch ? ' searchMatch' : ''}`} key={key}>
              <div className="resultFieldMeta">
                <strong>{search ? <HighlightText text={key} search={search} caseSensitive={caseSensitive} /> : key}</strong>
                <span>{valueType(item)}</span>
              </div>
              {isRecord(item) || Array.isArray(item) ? (
                <ResultValue depth={depth + 1} value={item} search={search} caseSensitive={caseSensitive} />
              ) : typeof item === 'string' ? (
                search ? <SearchableMarkdown content={item} search={search} caseSensitive={caseSensitive} /> : <MarkdownRenderer content={item} />
              ) : (
                <p>{stringifyInline(item)}</p>
              )}
            </div>
          )
        })}
      </div>
    )
  }

  if (typeof value === 'string') {
    if (search) {
      return <SearchableMarkdown content={value} search={search} caseSensitive={caseSensitive} />
    }
    return <MarkdownRenderer content={value} />
  }
  const scalarStr = stringifyInline(value)
  const scalarMatch = search && scalarStr.toLowerCase().includes(search.toLowerCase())
  return <p className={`resultScalar${scalarMatch ? 'searchMatch' : ''}`}>{search ? <HighlightText text={scalarStr} search={search} caseSensitive={caseSensitive} /> : scalarStr}</p>
}

export function TerminalPanel({
  workflowRun,
  workflowError,
  workflowRuns,
  selectedRunId,
  onSelectRun,
  onRefresh,
  onResolveWorkflowApproval,
  onJumpToApprovalNode,
  workflowId,
  onWorkflowCheckpointRestored,
}: {
  workflowRun: WorkflowRun | null
  workflowError?: string
  workflowRuns: WorkflowRun[]
  selectedRunId?: string | null
  onSelectRun?: (runId: string) => void
  onRefresh?: () => void
  onResolveWorkflowApproval?: (decision: 'approve' | 'reject') => Promise<void>
  onJumpToApprovalNode?: (nodeId: string) => void
  workflowId?: string | null
  onWorkflowCheckpointRestored?: (workflowId: string) => Promise<void> | void
}) {
  const [selectedStepKey, setSelectedStepKey] = useState<string | null>(null)
  const [detailTab, setDetailTab] = useState<DetailTab>('output')
  const [logSearch, setLogSearch] = useState('')
  const [contentSearch, setContentSearch] = useState('')
  const [showContentSearch, setShowContentSearch] = useState(false)
  const [searchCaseSensitive, setSearchCaseSensitive] = useState(false)
  const [searchMatchIndex, setSearchMatchIndex] = useState(0)
  const [collapsed, setCollapsed] = useState(false)
  const [approvalSubmitting, setApprovalSubmitting] = useState(false)
  const [checkpoints, setCheckpoints] = useState<WorkflowCheckpoint[]>([])
  const [checkpointOpen, setCheckpointOpen] = useState(false)
  const [checkpointLoading, setCheckpointLoading] = useState(false)
  const [checkpointError, setCheckpointError] = useState('')
  const [revertingCheckpointId, setRevertingCheckpointId] = useState<string | null>(null)

  const loadCheckpoints = async () => {
    if (!workflowId) return
    setCheckpointLoading(true)
    setCheckpointError('')
    try {
      setCheckpoints(await fetchWorkflowCheckpoints(workflowId))
    } catch (error) {
      setCheckpointError(error instanceof Error ? error.message : '加载检查点失败')
    } finally {
      setCheckpointLoading(false)
    }
  }

  const toggleCheckpoints = () => {
    const nextOpen = !checkpointOpen
    setCheckpointOpen(nextOpen)
    if (nextOpen) void loadCheckpoints()
  }

  const restoreCheckpoint = async (checkpoint: WorkflowCheckpoint) => {
    if (revertingCheckpointId) return
    setRevertingCheckpointId(checkpoint.id)
    setCheckpointError('')
    try {
      const result = await revertWorkflowCheckpoint(checkpoint.id)
      await onWorkflowCheckpointRestored?.(result.workflowId)
      setCheckpoints((items) => items.filter((item) => item.id !== checkpoint.id))
      setCheckpointOpen(false)
    } catch (error) {
      setCheckpointError(error instanceof Error ? error.message : '恢复检查点失败')
    } finally {
      setRevertingCheckpointId(null)
    }
  }

  // 计算搜索匹配数（跳过 markdown 列表标记等 DOM 不可见文本）
  function countMatches(value: unknown, search: string, cs: boolean): number {
    if (!search || !value) return 0
    let count = 0
    const flags = cs ? 'g' : 'gi'
    if (typeof value === 'string') {
      // 去掉 markdown 列表标记（1. 2. - * 等），因为浏览器渲染 <ol>/<ul> 时这些不是 DOM 文本
      const clean = value.replace(/^[\s]*(?:\d+\.\s*|[-*+]\s*)/gm, '')
      const regex = new RegExp(search.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), flags)
      count += (clean.match(regex) || []).length
    } else if (Array.isArray(value)) {
      for (const item of value) count += countMatches(item, search, cs)
    } else if (typeof value === 'object' && value !== null) {
      for (const [, v] of Object.entries(value as Record<string, unknown>)) {
        count += countMatches(v, search, cs)
      }
    }
    return count
  }

  const activeRun = workflowRun || workflowRuns[0] || null
  const isRunActive = activeRun?.status === 'running' || activeRun?.status === 'pending'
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
    tokens: selectedStep.tokens,
    inputTokens: selectedStep.inputTokens,
    outputTokens: selectedStep.outputTokens,
    startedAt: selectedStep.startedAt,
    inputs: selectedStep.inputs,
    outputs: selectedStep.outputs,
    output: selectedStep.output,
    error: selectedStep.error,
    data: selectedStepExtra?.data,
  } : null, [selectedStep, selectedStepExtra?.data])
  const runArtifacts = useMemo(() => {
    if (activeRun?.artifacts) {
      return {
        files: activeRun.artifacts.files.map((file) => ({ ...file, size: file.size ?? undefined })),
        structuredOutputs: activeRun.artifacts.structuredOutputs,
      }
    }
    const files = new Map<string, RunArtifactFile>()
    activeSteps.forEach((step) => collectArtifactFiles(step.outputs, files))
    const endSteps = activeSteps.filter((step) => step.type === 'end' && hasMeaningfulValue(step.outputs))
    const structuredOutputs = Object.fromEntries(endSteps.map((step) => [step.title || step.nodeId, step.outputs]))
    return { files: [...files.values()], structuredOutputs }
  }, [activeRun?.artifacts, activeSteps])
  const hasRunArtifacts = runArtifacts.files.length > 0 || Object.keys(runArtifacts.structuredOutputs).length > 0

  useEffect(() => {
    if (!activeRun || !activeSteps.length) {
      setSelectedStepKey(null)
      return
    }
    setSelectedStepKey((current) => {
      if (activeRun.status === 'running' || activeRun.status === 'pending') {
        return getDefaultStepKey(activeSteps)
      }
      if (current && activeSteps.some((step, index) => stepKey(step, index) === current)) return current
      return getDefaultStepKey(activeSteps)
    })
  }, [activeRun?.id, activeRun?.status, activeSteps])

  useEffect(() => {
    if (activeRun?.status === 'running' || activeRun?.status === 'pending' || workflowError) {
      setCollapsed(false)
    }
  }, [activeRun?.id, activeRun?.status, workflowError])

  useEffect(() => {
    if (selectedStep?.status === 'failed') {
      setDetailTab('error')
    } else if (detailTab === 'error' && !selectedStep?.error) {
      setDetailTab('output')
    }
  }, [selectedStepKey, selectedStep?.status])

  const detailValue = detailTab === 'output'
    ? selectedOutput
    : detailTab === 'input'
      ? selectedStep?.inputs
      : detailTab === 'error'
        ? selectedStep?.error
        : selectedRaw
  const detailSize = Array.isArray(detailValue)
    ? `${detailValue.length} 项`
    : isRecord(detailValue)
      ? `${Object.keys(detailValue).length} 个字段`
      : ''

  const copyDetail = async () => {
    if (!selectedStep) return
    await navigator.clipboard.writeText(stringifyInline(detailValue))
  }

  const exportRun = () => {
    if (!activeRun) return
    const blob = new Blob([JSON.stringify(activeRun, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `workflow-run-${activeRun.id}.json`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  const accessArtifactFile = async (file: RunArtifactFile, open: boolean) => {
    try {
      const headers = new Headers()
      const token = localStorage.getItem('qianzhi_auth_token')
      const workspaceId = localStorage.getItem('qianzhi_workspace_id')
      if (token) headers.set('Authorization', `Bearer ${token}`)
      if (workspaceId) headers.set('X-Workspace-ID', workspaceId)
      const response = await fetch(publicApiUrl(`/files/workspace/${file.id}/download`), { headers })
      if (!response.ok) throw new Error(`文件获取失败（${response.status}）`)
      const url = URL.createObjectURL(await response.blob())
      const anchor = document.createElement('a')
      anchor.href = url
      if (open) anchor.target = '_blank'
      else anchor.download = file.name
      anchor.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 30_000)
    } catch (error) {
      useToastStore.getState().addToast('error', error instanceof Error ? error.message : '文件获取失败')
    }
  }

  const matchCount = contentSearch ? countMatches(detailValue, contentSearch, searchCaseSensitive) : 0
  // 上下导航滚动到匹配项
  useEffect(() => {
    if (!contentSearch || matchCount === 0) return
    const viewer = document.querySelector('.resultViewer')
    if (!viewer) return
    const marks = viewer.querySelectorAll<HTMLElement>('mark.searchHighlight')
    if (marks.length === 0) return
    const idx = ((searchMatchIndex % marks.length) + marks.length) % marks.length
    // 更新 current 高亮
    marks.forEach((m, i) => m.classList.toggle('searchHighlightCurrent', i === idx))
    marks[idx].scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [searchMatchIndex, contentSearch, matchCount, searchCaseSensitive])

  return (
    <div className={`terminalPanel${collapsed ? ' collapsed' : ''}`}>
      {workflowError ? <div className="terminalErrorBanner">{workflowError}</div> : null}
      <div className="terminalHeader">
        <div className="terminalTitle">
          <strong>运行日志</strong>
          {workflowRuns.length && onSelectRun ? (
            <select
              aria-label="选择历史运行"
              disabled={isRunActive}
              onChange={(event) => onSelectRun(event.target.value)}
              value={selectedRunId || activeRun?.id || ''}
            >
              {workflowRuns.slice(0, 20).map((run) => (
                <option key={run.id} value={run.id}>
                  {formatRunTime(run.createdAt)} · {statusLabels[run.status] || run.status}
                </option>
              ))}
            </select>
          ) : null}
        </div>
        {activeRun ? (
          <div className="terminalRunMetrics" aria-label="本次运行统计">
            <span>步骤 <b>{activeSteps.length}</b></span>
            <span>总耗时 <b>{formatDuration(activeRun.durationMs)}</b></span>
            <span>Tokens <b>{activeRun.tokens || 0}</b></span>
            <span className={`runStatusBadge ${activeRun.status}`}>{statusLabels[activeRun.status] || activeRun.status}</span>
          </div>
        ) : null}
        <div className="terminalActions">
          <button
            className={showContentSearch ? 'active' : ''}
            onClick={() => { setShowContentSearch(!showContentSearch); if (showContentSearch) { setContentSearch(''); setSearchCaseSensitive(false) } }}
            title="搜索内容"
            type="button"
          >
            <Search size={16} />
          </button>
          <button disabled={!onRefresh || isRunActive} onClick={onRefresh} title="刷新运行记录" type="button"><RefreshCw size={16} /></button>
          <button disabled={!selectedStep} onClick={() => void copyDetail()} title="复制当前详情" type="button"><ClipboardCopy size={16} /></button>
          <button disabled={!activeRun} onClick={exportRun} title="导出本次运行 JSON" type="button"><Upload size={16} /></button>
          <button
            aria-expanded={checkpointOpen}
            aria-label="恢复工作流检查点"
            className={checkpointOpen ? 'active' : ''}
            disabled={!workflowId || isRunActive}
            onClick={toggleCheckpoints}
            title="历史检查点"
            type="button"
          >
            <History size={16} />
          </button>
          <button
            aria-expanded={!collapsed}
            onClick={() => setCollapsed((current) => !current)}
            title={collapsed ? '展开' : '收起'}
            type="button"
          >
            {collapsed ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
          </button>
        </div>
        {showContentSearch && (
          <div className="contentSearchFloat">
            <input
              autoFocus
              className="contentSearchInput"
              placeholder="Search..."
              value={contentSearch}
              onChange={(e) => { setContentSearch(e.target.value); setSearchMatchIndex(0) }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  setSearchMatchIndex((prev) => prev + 1)
                }
                if (e.key === 'Escape') {
                  setShowContentSearch(false)
                  setContentSearch('')
                }
              }}
            />
            <span className="contentSearchCount">
              {contentSearch ? (matchCount > 0 ? `${matchCount} results` : 'No results') : ''}
            </span>
            <button
              className="contentSearchBtn"
              disabled={!contentSearch}
              onClick={() => setSearchMatchIndex((prev) => Math.max(0, prev - 1))}
              title="上一个"
              type="button"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M18 15l-6-6-6 6" /></svg>
            </button>
            <button
              className="contentSearchBtn"
              disabled={!contentSearch}
              onClick={() => setSearchMatchIndex((prev) => prev + 1)}
              title="下一个"
              type="button"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 9l6 6 6-6" /></svg>
            </button>
            <button
              className={`contentSearchBtn ${searchCaseSensitive ? 'active' : ''}`}
              onClick={() => setSearchCaseSensitive(!searchCaseSensitive)}
              title="区分大小写"
              type="button"
            >
              <span style={{ fontSize: 11, fontWeight: 600 }}>Aa</span>
            </button>
            <button
              className="contentSearchBtn"
              onClick={() => { setShowContentSearch(false); setContentSearch('') }}
              title="关闭搜索"
              type="button"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M18 6L6 18M6 6l12 12" /></svg>
            </button>
          </div>
        )}
      </div>
      {checkpointOpen ? (
        <section className="terminalCheckpointPanel">
          <header className="terminalCheckpointHeader">
            <span className="terminalCheckpointIcon"><History size={15} /></span>
            <div>
              <strong>历史检查点</strong>
              <small>恢复后将覆盖当前画布，此检查点也会被移除</small>
            </div>
            <button aria-label="关闭检查点" onClick={() => setCheckpointOpen(false)} title="关闭" type="button"><X size={14} /></button>
          </header>
          {checkpointLoading ? <div className="terminalCheckpointLoading"><RefreshCw size={14} /> 正在加载检查点…</div> : null}
          {checkpointError ? <p className="terminalCheckpointError">{checkpointError}</p> : null}
          {!checkpointLoading && !checkpointError && checkpoints.length === 0 ? (
            <div className="terminalCheckpointEmpty">
              <span><History size={17} /></span>
              <div><strong>暂无可恢复的检查点</strong><small>涉及画布变更的操作会在需要时自动创建检查点</small></div>
            </div>
          ) : null}
          {checkpoints.map((checkpoint) => (
            <div className="terminalCheckpointRow" key={checkpoint.id}>
              <span><b>{checkpoint.label || '未命名检查点'}</b><small>{checkpoint.createdAt ? formatRunTime(checkpoint.createdAt) : ''}</small></span>
              <button disabled={Boolean(revertingCheckpointId)} onClick={() => void restoreCheckpoint(checkpoint)} type="button">
                <RotateCcw size={13} />{revertingCheckpointId === checkpoint.id ? '恢复中…' : '恢复'}
              </button>
            </div>
          ))}
        </section>
      ) : null}
      {activeRun?.status === 'waiting_approval' && activeRun.approvalRequest ? (
        <div className="terminalApprovalBanner">
          <div className="terminalApprovalCopy">
            <strong>工作流等待人工确认</strong>
            <span>{activeRun.approvalRequest.title}{activeRun.approvalRequest.description ? `：${activeRun.approvalRequest.description}` : ''}</span>
          </div>
          <div className="terminalApprovalActions">
            {activeRun.approvalRequest.nodeId && onJumpToApprovalNode ? (
              <button
                className="secondary"
                onClick={() => onJumpToApprovalNode(activeRun.approvalRequest?.nodeId || '')}
                type="button"
              >
                定位审批节点
              </button>
            ) : null}
            <button
              disabled={approvalSubmitting || !onResolveWorkflowApproval}
              onClick={async () => {
                if (!onResolveWorkflowApproval) return
                setApprovalSubmitting(true)
                try { await onResolveWorkflowApproval('approve') } finally { setApprovalSubmitting(false) }
              }}
              type="button"
            >
              <Check size={14} />批准并继续
            </button>
            <button
              className="secondary"
              disabled={approvalSubmitting || !onResolveWorkflowApproval}
              onClick={async () => {
                if (!onResolveWorkflowApproval) return
                setApprovalSubmitting(true)
                try { await onResolveWorkflowApproval('reject') } finally { setApprovalSubmitting(false) }
              }}
              type="button"
            >
              <X size={14} />拒绝
            </button>
          </div>
        </div>
      ) : null}
      {activeRun && !isRunActive && hasRunArtifacts ? (
        <section className="terminalArtifacts">
          <header><span><Files size={15} /></span><div><strong>运行产物</strong><small>{runArtifacts.files.length} 个文件 · {Object.keys(runArtifacts.structuredOutputs).length} 组结构化输出</small></div></header>
          {runArtifacts.files.length ? <div className="terminalArtifactFiles">{runArtifacts.files.map((file) => <div key={file.id}><span><strong>{file.name}</strong><small>{file.mimeType}{file.size !== undefined ? ` · ${formatFileSize(file.size)}` : ''}</small></span><button onClick={() => void accessArtifactFile(file, true)} title="打开" type="button"><ExternalLink size={14} /></button><button onClick={() => void accessArtifactFile(file, false)} title="下载" type="button"><Download size={14} /></button></div>)}</div> : null}
          {Object.keys(runArtifacts.structuredOutputs).length ? <details><summary>结构化输出</summary><button onClick={() => void navigator.clipboard.writeText(JSON.stringify(runArtifacts.structuredOutputs, null, 2))} type="button"><ClipboardCopy size={13} />复制 JSON</button><pre>{JSON.stringify(runArtifacts.structuredOutputs, null, 2)}</pre></details> : null}
        </section>
      ) : null}
      <div className="terminalBody">
        <div className="runLogLayout">
            <section className="runStepList">
              <div className="runStepHeader">
                <span>节点</span>
                <span>状态</span>
                <span>耗时</span>
              </div>
              {activeSteps.length > 3 && (
                <div className="logSearchBox">
                  <Search size={14} />
                  <input
                    placeholder="搜索节点..."
                    value={logSearch}
                    onChange={(e) => setLogSearch(e.target.value)}
                  />
                </div>
              )}
              {activeSteps.length ? activeSteps
                .map((step, index) => ({ step, index }))
                .filter(({ step }) => !logSearch || step.title.toLowerCase().includes(logSearch.toLowerCase()))
                .map(({ step, index }) => {
                const key = stepKey(step, index)
                return (
                  <button className={key === selectedStepKey ? 'runStepRow active' : 'runStepRow'} key={`${activeRun?.id}-${key}`} onClick={() => setSelectedStepKey(key)} type="button">
                    <span className={`logIcon type-${step.type} status-${step.status}`}>{index + 1}</span>
                    <strong>{step.title}</strong>
                    <small className={`status-${step.status}`}>{statusLabels[step.status] || step.status}</small>
                    <em>{formatDuration(step.durationMs)}</em>
                  </button>
                )
              }) : <p className="terminalEmpty">当前工作流暂无运行节点。</p>}
              {logSearch && activeSteps.filter((s) => s.title.toLowerCase().includes(logSearch.toLowerCase())).length === 0 && (
                <p className="terminalEmpty">未找到匹配的节点</p>
              )}
            </section>

            <section className="runDetailPreview">
              <header className="runDetailHeader">
                <div className="runDetailTitle">
                  <strong>{selectedStep?.title || '节点详情'}</strong>
                  {selectedStep ? <span className={`runDetailStatus status-${selectedStep.status}`}>{statusLabels[selectedStep.status] || selectedStep.status}</span> : null}
                </div>
                <div className="runDetailTools">
                  {selectedStep ? <span className="runDetailType">{valueType(detailValue)}{detailSize ? ` · ${detailSize}` : ''}</span> : null}
                  <button disabled={!selectedStep} onClick={() => void copyDetail()} title="复制当前内容" type="button"><ClipboardCopy size={14} /></button>
                </div>
              </header>
              <nav aria-label="节点数据视图" className="stepDetailTabs" role="tablist">
                <button aria-selected={detailTab === 'output'} className={detailTab === 'output' ? 'active' : ''} disabled={!selectedStep} onClick={() => setDetailTab('output')} role="tab" type="button"><ArrowUpFromLine size={13} />输出</button>
                <button aria-selected={detailTab === 'input'} className={detailTab === 'input' ? 'active' : ''} disabled={!selectedStep} onClick={() => setDetailTab('input')} role="tab" type="button"><ArrowDownToLine size={13} />输入</button>
                <button aria-selected={detailTab === 'error'} className={`${detailTab === 'error' ? 'active ' : ''}${selectedStep?.error ? 'hasError' : ''}`} disabled={!selectedStep?.error} onClick={() => setDetailTab('error')} role="tab" type="button"><TriangleAlert size={13} />错误{selectedStep?.error ? <i /> : null}</button>
                <button aria-selected={detailTab === 'raw'} className={detailTab === 'raw' ? 'active' : ''} disabled={!selectedStep} onClick={() => setDetailTab('raw')} role="tab" type="button"><Braces size={13} />原始</button>
              </nav>
              <div className="resultViewer">
                {detailTab === 'error'
                  ? <ErrorDetail error={selectedStep?.error} />
                  : <ResultValue value={detailValue} search={contentSearch} caseSensitive={searchCaseSensitive} />}
              </div>
            </section>
          </div>
      </div>
    </div>
  )
}
