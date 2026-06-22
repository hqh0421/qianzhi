'use client'

import { memo, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, MoreHorizontal, Search, Trash2, Upload } from 'lucide-react'
import type { BlockConfig } from '@/blocks/types'
import type { WorkflowRun, WorkflowStarterVariable } from '@/lib/workflows'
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
  terminalTab,
  workflowInput,
  workflowInputFields,
  selectedBlockConfig,
  workflowRun,
  workflowError,
  workflowRuns,
  onTerminalTabChange,
  onWorkflowInputChange,
  onClearLogs,
}: {
  terminalTab: TerminalTab
  workflowInput: Record<string, string>
  workflowInputFields: WorkflowStarterVariable[]
  selectedBlockConfig?: BlockConfig | null
  workflowRun: WorkflowRun | null
  workflowError?: string
  workflowRuns: WorkflowRun[]
  selectedRunId: string | null
  onTerminalTabChange: (tab: TerminalTab) => void
  onWorkflowInputChange: (value: Record<string, string>) => void
  onSelectRun: (runId: string) => void
  onClearLogs?: () => void
}) {
  const [selectedStepKey, setSelectedStepKey] = useState<string | null>(null)
  const [detailTab, setDetailTab] = useState<DetailTab>('output')
  const [logSearch, setLogSearch] = useState('')
  const [contentSearch, setContentSearch] = useState('')
  const [showContentSearch, setShowContentSearch] = useState(false)
  const [searchCaseSensitive, setSearchCaseSensitive] = useState(false)
  const [searchMatchIndex, setSearchMatchIndex] = useState(0)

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

  const matchCount = contentSearch ? countMatches(detailValue, contentSearch, searchCaseSensitive) : 0
  const selectedNodeAcceptsInput = selectedBlockConfig ? selectedBlockConfig.inputs.length > 0 : true
  const inputEmptyTextMessage = selectedBlockConfig && !selectedNodeAcceptsInput
    ? `当前节点「${selectedBlockConfig.name}」没有输入端口，但会继续按固定配置执行。`
    : '当前工作流没有配置开始节点输入变量。'
  const inputEmptyText = selectedBlockConfig && !selectedNodeAcceptsInput
    ? `当前节点「${selectedBlockConfig.name}」不需要输入。`
    : '当前工作流没有配置开始节点输入变量。'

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
    <div className="terminalPanel">
      {workflowError ? <div className="terminalErrorBanner">{workflowError}</div> : null}
      <div className="terminalTabs">
        <div className="terminalTabGroup">
          {(['logs', 'output', 'input'] as const).map((tab) => (
            <button className={terminalTab === tab ? 'active' : ''} key={tab} onClick={() => onTerminalTabChange(tab)} type="button">
              {terminalLabels[tab]}
            </button>
          ))}
        </div>
        <div className="terminalActions">
          <button
            className={showContentSearch ? 'active' : ''}
            onClick={() => { setShowContentSearch(!showContentSearch); if (showContentSearch) { setContentSearch(''); setSearchCaseSensitive(false) } }}
            title="搜索内容"
            type="button"
          >
            <Search size={16} />
          </button>
          <button onClick={() => { setSelectedStepKey(null); onClearLogs?.() }} title="清空" type="button"><Trash2 size={16} /></button>
          <button title="导出" type="button"><Upload size={16} /></button>
          <button title="更多" type="button"><MoreHorizontal size={16} /></button>
          <button title="收起" type="button"><ChevronDown size={16} /></button>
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
      <div className="terminalBody">
        {terminalTab === 'logs' && (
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
                .filter((step) => !logSearch || step.title.toLowerCase().includes(logSearch.toLowerCase()))
                .map((step, index) => {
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
              {logSearch && activeSteps.filter((s) => s.title.toLowerCase().includes(logSearch.toLowerCase())).length === 0 && (
                <p className="terminalEmpty">未找到匹配的节点</p>
              )}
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
                <ResultValue value={detailValue} search={contentSearch} caseSensitive={searchCaseSensitive} />
              </div>
            </section>
          </div>
        )}
        {terminalTab === 'output' && (
          <div className="outputPane"><ResultValue value={activeRun?.output} /></div>
        )}
        {terminalTab === 'input' && (
          <div className="inputPane">
            {selectedNodeAcceptsInput && workflowInputFields.length ? (
              <div className="workflowInputForm">
                {workflowInputFields.map((field) => (
                  <label className="workflowInputField" key={field.id}>
                    <span>
                      {field.label}
                      {field.required ? <em> *</em> : null}
                    </span>
                    {field.type === 'paragraph' ? (
                      <textarea
                        onChange={(event) => onWorkflowInputChange({ ...workflowInput, [field.id]: event.target.value })}
                        rows={4}
                        value={workflowInput[field.id] || ''}
                      />
                    ) : field.type === 'number' ? (
                      <input
                        onChange={(event) => onWorkflowInputChange({ ...workflowInput, [field.id]: event.target.value })}
                        type="number"
                        value={workflowInput[field.id] || ''}
                      />
                    ) : field.type === 'boolean' ? (
                      <select
                        onChange={(event) => onWorkflowInputChange({ ...workflowInput, [field.id]: event.target.value })}
                        value={workflowInput[field.id] || ''}
                      >
                        <option value="">请选择</option>
                        <option value="true">True</option>
                        <option value="false">False</option>
                      </select>
                    ) : field.type === 'select' && field.options?.length ? (
                      <select
                        onChange={(event) => onWorkflowInputChange({ ...workflowInput, [field.id]: event.target.value })}
                        value={workflowInput[field.id] || ''}
                      >
                        <option value="">请选择</option>
                        {field.options.map((option) => (
                          <option key={option} value={option}>{option}</option>
                        ))}
                      </select>
                    ) : (
                      <input
                        onChange={(event) => onWorkflowInputChange({ ...workflowInput, [field.id]: event.target.value })}
                        type="text"
                        value={workflowInput[field.id] || ''}
                      />
                    )}
                  </label>
                ))}
              </div>
            ) : (
              <p className="terminalEmpty">{inputEmptyTextMessage}</p>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
