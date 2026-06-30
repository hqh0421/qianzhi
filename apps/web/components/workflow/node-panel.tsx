'use client'

/**
 * 节点配置面板。
 * 参考 Sim/Dify 的 schema-driven 思路：节点只声明 subBlocks，面板按字段类型渲染表单。
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { SubBlockConfig } from '@/blocks/types'
import { getBlock } from '@/blocks/registry'
import type { ModelCatalog } from '@/lib/model-catalog'
import type { WorkflowRun } from '@/lib/workflows'
import { useWorkflowStore } from '@/stores/workflow'
import { ConditionBuilderEditor, EndOutputsEditor, KeyValueEditor, VariablesEditor } from './editors'
import { operatorNeedsValue, stringValue, toEndOutputs, toIfElseConfig, toObject, toVariables } from './editors'
import { getNodeOutputPorts } from './dynamic-outputs'
import { NodeNextStep } from './node-next-step'
import { VariableSelector } from './variable-selector'
import { VariableDropdown } from './variable-dropdown'
import { tokenizeVariableReferences } from './variable-reference'

type ModelSelectOption = {
  value: string
  label: string
  hint: string
}


export function NodePanel({
  lastRun = null,
  lastStep = null,
}: {
  lastRun?: WorkflowRun | null
  lastStep?: WorkflowRun['steps'][number] | null
}) {
  const { nodes, selectedNodeId, updateNodeData } = useWorkflowStore()
  const [panelTab, setPanelTab] = useState<'settings' | 'last-run'>('settings')
  const [llmModelOptions, setLlmModelOptions] = useState<ModelSelectOption[]>([])
  const [modelCatalogError, setModelCatalogError] = useState('')
  const [draftSubBlockValues, setDraftSubBlockValues] = useState<Record<string, unknown>>({})

  useEffect(() => {
    setPanelTab('settings')
  }, [selectedNodeId])

  useEffect(() => {
    let cancelled = false

    async function loadLlmModels() {
      try {
        const response = await fetch('/api/v1/model/catalog', { cache: 'no-store' })
        const data = await response.json() as { catalog?: ModelCatalog; error?: string }
        if (!response.ok || !data.catalog)
          throw new Error(data.error || '读取模型配置失败')

        if (cancelled)
          return

        const options = data.catalog.providers.flatMap(provider =>
          provider.models
            .filter(model => model.type === 'llm' && model.enabled)
            .map(model => ({
              value: model.id,
              label: `${provider.name} / ${model.name}`,
              hint: model.modelId,
            })),
        )
        setLlmModelOptions(options)
        setModelCatalogError('')
      }
      catch (error) {
        if (cancelled)
          return
        setLlmModelOptions([])
        setModelCatalogError(error instanceof Error ? error.message : '读取模型配置失败')
      }
    }

    void loadLlmModels()
    return () => {
      cancelled = true
    }
  }, [])
  const node = selectedNodeId ? nodes.find((item) => item.id === selectedNodeId) ?? null : null
  const nodeData = (node?.data ?? {}) as {
    blockType?: string
    name?: string
    subBlockValues?: Record<string, unknown>
    color?: string
  }
  const blockType = nodeData.blockType || ''
  const name = nodeData.name || ''
  const subBlockValues = nodeData.subBlockValues || {}
  const color = nodeData.color || '#6366f1'
  const config = blockType ? getBlock(blockType) : null
  const outputPorts = config ? getNodeOutputPorts(blockType, subBlockValues) : []

  const prevSubBlockValuesRef = useRef(subBlockValues)
  const prevSubBlockValuesJsonRef = useRef(JSON.stringify(subBlockValues))
  useEffect(() => {
    const currentJson = JSON.stringify(subBlockValues)
    if (prevSubBlockValuesJsonRef.current !== currentJson) {
      prevSubBlockValuesRef.current = subBlockValues
      prevSubBlockValuesJsonRef.current = currentJson
      setDraftSubBlockValues(subBlockValues || {})
    }
  }, [selectedNodeId, subBlockValues])

  if (!selectedNodeId || !node || !config) {
    return <EmptyState />
  }

  const handleChange = (subBlockId: string, value: unknown | ((prev: unknown) => unknown)) => {
    if (typeof value === 'function') {
      const updater = value as (prev: unknown) => unknown
      setDraftSubBlockValues((prev) => ({
        ...prev,
        [subBlockId]: updater(prev[subBlockId]),
      }))
      updateNodeData(node.id, (data: any) => ({
        ...data,
        subBlockValues: { ...data.subBlockValues, [subBlockId]: updater(data.subBlockValues[subBlockId]) },
      }))
    } else {
      setDraftSubBlockValues((prev) => ({
        ...prev,
        [subBlockId]: value,
      }))
      updateNodeData(node.id, (data: any) => ({
        ...data,
        subBlockValues: { ...data.subBlockValues, [subBlockId]: value },
      }))
    }
  }

  const handleRename = (value: string) => {
    updateNodeData(node.id, { name: value })
  }

  return (
    <div className="nodePanel">
      <div className="nodePanelHeader">
        <span style={{ background: color }} />
        <div>
          <input
            aria-label="节点名称"
            className="nodeTitleInput"
            onChange={(event) => handleRename(event.target.value)}
            value={name}
          />
          <small>{config.description}</small>
        </div>
        <label className="nodeEnableToggle">
          <input
            checked={(node.data as { enabled?: boolean }).enabled !== false}
            onChange={(event) => updateNodeData(node.id, { enabled: event.target.checked })}
            type="checkbox"
          />
          启用
        </label>
      </div>

      <div className="nodePanelTabs">
        <button className={panelTab === 'settings' ? 'active' : ''} onClick={() => setPanelTab('settings')} type="button">
          设置
        </button>
        <button className={panelTab === 'last-run' ? 'active' : ''} onClick={() => setPanelTab('last-run')} type="button">
          上次运行
        </button>
      </div>

      {panelTab === 'settings' ? (
        <>
          <div className="nodePanelSection">
            <h3>基础信息</h3>
            <InfoRow label="类型" value={config.name} />
            <InfoRow label="优先级" value={config.priority} />
            <InfoRow label="节点 ID" value={node.id} />
          </div>

          <div className="nodePanelSection">
            <h3>配置</h3>
            <div className="nodeForm">
              {config.subBlocks.map((subBlock) => {
                const rawValue = draftSubBlockValues[subBlock.id] ?? subBlockValues[subBlock.id] ?? subBlock.value ?? ''
                const error = validateSubBlock(subBlock, rawValue)
                return (
                  <ConfigField
                    key={subBlock.id}
                    subBlock={subBlock}
                    value={rawValue}
                    onChange={(value) => handleChange(subBlock.id, value)}
                    allValues={draftSubBlockValues}
                    error={error}
                    modelOptions={llmModelOptions}
                    modelCatalogError={modelCatalogError}
                  />
                )
              })}
            </div>
          </div>

          <div className="nodePanelSection">
            <h3>下一步</h3>
            <div className="nodeNextStepSection">
              {outputPorts.length ? (
                outputPorts.map((output) => (
                  <NodeNextStep
                    key={output.id}
                    nodeId={node.id}
                    blockType={blockType}
                    sourceHandle={output.id}
                    sourceLabel={output.title}
                  />
                ))
              ) : (
                <div className="nodeNextStepEmpty">当前节点暂时没有可添加的下游节点。</div>
              )}
            </div>
          </div>
        </>
      ) : (
        <div className="nodePanelSection nodePanelSectionLastRun">
          <h3>运行结果</h3>
          {lastStep ? (
            <div className="nodeLastRunView">
              <div className={`nodeLastRunStatus ${lastStep.status}`}>
                <InfoRow label="状态" value={String(lastStep.status).toUpperCase()} />
                <InfoRow label="运行时间" value={formatDuration(lastStep.durationMs)} />
                <InfoRow label="总 TOKEN 数" value={String(lastStep.tokens ?? getOutputNumber(lastStep.outputs, 'tokens') ?? 0)} />
              </div>
              {hasMeaningfulValue(lastStep.inputs) ? (
                <div className="nodeLastRunBlock">
                  <span>输入</span>
                  <pre>{formatJson(lastStep.inputs)}</pre>
                </div>
              ) : null}
              <div className="nodeLastRunBlock">
                <span>输出</span>
                <pre>{formatJson(lastStep.output || (lastStep.outputs as any)?.output || lastStep.outputs)}</pre>
              </div>
              <div className="nodeLastRunMeta">
                <InfoRow label="开始时间" value={lastStep.startedAt || lastRun?.createdAt || 'N/A'} />
                <InfoRow label="模型" value={lastRun?.model || 'N/A'} />
                <InfoRow label="运行 ID" value={lastRun?.id || 'N/A'} />
              </div>
              {lastStep.error ? (
                <div className="nodeLastRunBlock error">
                  <span>错误</span>
                  <pre>{lastStep.error}</pre>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="nodeLastRunEmpty">当前节点还没有运行记录。</div>
          )}
        </div>
      )}
    </div>
  )
}

function formatDuration(ms?: number) {
  if (!ms) return '0ms'
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(3)}s`
}

function formatJson(value: unknown) {
  if (value === undefined || value === null || value === '') return '暂无数据'
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

function hasMeaningfulValue(value: unknown) {
  if (value === undefined || value === null || value === '') return false
  if (Array.isArray(value)) return value.length > 0
  if (typeof value === 'object') return Object.keys(value).length > 0
  return true
}

function getOutputNumber(outputs: unknown, key: string) {
  if (!outputs || typeof outputs !== 'object') return undefined
  const value = (outputs as Record<string, unknown>)[key]
  if (typeof value === 'number') return value
  if (typeof value === 'string' && value.trim()) {
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : undefined
  }
  return undefined
}

/** 校验单个字段，返回错误消息或 undefined */
function validateSubBlock(subBlock: SubBlockConfig, value: unknown): string | undefined {
  if (subBlock.type === 'end-outputs') {
    const outputs = toEndOutputs(value)
    if (!outputs.length) return `${subBlock.title}不能为空`
    const invalidItem = outputs.find((item) => !item.variable.trim() || !item.value.trim())
    return invalidItem ? `${subBlock.title}不能为空` : undefined
  }
  if (subBlock.type === 'condition-builder') {
    const config = toIfElseConfig(value)
    if (!config.cases.length) return `${subBlock.title}至少需要一个 IF 条件分支`
    const invalidCase = config.cases.find((item) => !item.conditions.length)
    if (invalidCase) return `${subBlock.title}中的每个分支至少需要一个条件`
    const invalidCondition = config.cases
      .flatMap((item) => item.conditions)
      .find((item) => !item.variable_selector.length || !item.comparison_operator || (operatorNeedsValue(item.comparison_operator) && !String(item.value ?? '').trim()))
    return invalidCondition ? `${subBlock.title}中存在未填写完整的条件` : undefined
  }
  if (!subBlock.required) return undefined
  const v = stringValue(value).trim()
  if (!v || v === '0') return `${subBlock.title}不能为空`
  return undefined
}

function ConfigField({
  subBlock,
  value,
  onChange,
  allValues,
  error,
  modelOptions,
  modelCatalogError,
}: {
  subBlock: SubBlockConfig
  value: unknown
  onChange: (value: unknown | ((prev: unknown) => unknown)) => void
  allValues?: Record<string, unknown>
  error?: string
  modelOptions: ModelSelectOption[]
  modelCatalogError: string
}) {
  if (subBlock.condition && allValues) {
    const { field, value: requiredValue } = subBlock.condition
    if (String(allValues[field]) !== requiredValue) {
      return null
    }
  }

  return (
    <div className="nodeField">
      <span>
        {subBlock.title}
        {subBlock.required ? <span className="nodeFieldRequired"> *</span> : null}
      </span>
      {renderField(subBlock, value, onChange, error, modelOptions, modelCatalogError)}
      {error ? <span className="nodeFieldError">{error}</span> : null}
      {subBlock.helper ? <small>{subBlock.helper}</small> : null}
    </div>
  )
}

function KnowledgeBaseSelector({
  value,
  onChange,
  error,
}: {
  value: string
  onChange: (v: string) => void
  error?: string
}) {
  const [options, setOptions] = useState<{ id: string; name: string }[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    const fetchKBs = async () => {
      try {
        const res = await fetch('/api/v1/knowledge-bases?page_size=100', { headers: { Accept: 'application/json' } })
        if (!res.ok) return
        const data = await res.json()
        if (!cancelled && data.items) {
          setOptions(data.items.map((kb: any) => ({ id: kb.id, name: kb.name })))
        }
      } catch {
        // ignore
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    fetchKBs()
    return () => { cancelled = true }
  }, [])

  const errorStyle = error ? { borderColor: '#ef4444' } : undefined

  return (
    <select
      onChange={(e) => onChange(e.target.value)}
      style={errorStyle}
      value={value || ''}
      disabled={loading}
    >
      {!value && <option value="">{loading ? '加载中...' : '请选择知识库'}</option>}
      {options.map((kb) => (
        <option key={kb.id} value={kb.id}>
          {kb.name}
        </option>
      ))}
    </select>
  )
}

function renderField(
  subBlock: SubBlockConfig,
  value: unknown,
  onChange: (value: unknown) => void,
  error?: string,
  modelOptions: ModelSelectOption[] = [],
  modelCatalogError = '',
) {
  const errorStyle = error ? { borderColor: '#ef4444' } : undefined

  if (subBlock.type === 'knowledge-base-selector') {
    return (
      <KnowledgeBaseSelector
        value={stringValue(value)}
        onChange={onChange}
        error={error}
      />
    )
  }

  if (subBlock.type === 'select' || subBlock.type === 'dropdown') {
    return (
      <select onChange={(event) => onChange(event.target.value)} style={errorStyle} value={stringValue(value)}>
        {subBlock.options?.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    )
  }

  if (subBlock.type === 'number') {
    return (
      <input
        onChange={(event) => onChange(Number(event.target.value))}
        placeholder={subBlock.placeholder}
        style={errorStyle}
        type="number"
        value={typeof value === 'number' ? value : Number(value || 0)}
      />
    )
  }

  if (subBlock.type === 'switch') {
    return (
      <button
        className={value ? 'switchControl active' : 'switchControl'}
        onClick={() => onChange(!value)}
        type="button"
      >
        <span />
        {value ? '已开启' : '已关闭'}
      </button>
    )
  }

  if (subBlock.type === 'variable') {
    return (
      <VariableSelector
        value={stringValue(value)}
        onChange={onChange}
        placeholder={subBlock.placeholder}
      />
    )
  }

  if (subBlock.type === 'model-select') {
    return (
      <select onChange={(event) => onChange(event.target.value)} style={errorStyle} value={stringValue(value)}>
        <option value="">{modelCatalogError ? '模型配置读取失败，使用全局默认' : '使用全局默认模型'}</option>
        {modelOptions.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label} · {option.hint}
          </option>
        ))}
      </select>
    )
  }

  if (subBlock.type === 'variables') {
    return <VariablesEditor value={toVariables(value)} onChange={onChange} />
  }

  if (subBlock.type === 'end-outputs') {
    return <EndOutputsEditor value={toEndOutputs(value)} onChange={onChange} />
  }

  if (subBlock.type === 'json') {
    return <KeyValueEditor value={toObject(value)} onChange={onChange} />
  }

  if (subBlock.type === 'condition-builder') {
    return <ConditionBuilderEditor value={toIfElseConfig(value)} onChange={onChange} />
  }

  if (subBlock.type === 'textarea' || subBlock.type === 'code') {
    return (
      <VarInput
        onChange={onChange}
        placeholder={subBlock.placeholder}
        type="textarea"
        value={stringValue(value)}
      />
    )
  }

  return (
    <VarInput
      onChange={onChange}
      placeholder={subBlock.placeholder}
      value={stringValue(value)}
    />
  )
}

/**
 * 支持 / 触发变量选择的输入框。
 * 输入 / 弹出变量下拉列表，选择后插入 {{variable}} 格式。
 */
function VarInput({
  value,
  onChange,
  placeholder,
  type = 'text',
}: {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  type?: 'text' | 'textarea'
}) {
  const [dropdownOpen, setDropdownOpen] = useState(false)
  const [dropdownFilter, setDropdownFilter] = useState('')
  const [isEditingRaw, setIsEditingRaw] = useState(false)
  const [draftValue, setDraftValue] = useState(value)
  const inputRef = useRef<HTMLInputElement | HTMLTextAreaElement>(null)
  const [posStyle, setPosStyle] = useState<React.CSSProperties>({})
  const nodes = useWorkflowStore((state) => state.nodes)
  const displaySegments = useMemo(() => tokenizeVariableReferences(value || '', nodes), [value, nodes])

  useEffect(() => {
    if (!isEditingRaw) {
      setDraftValue(value)
    }
  }, [value, isEditingRaw])

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const val = e.target.value
    setDraftValue(val)
    onChange(val)

    // 检测 / 触发
    const cursorPos = e.target.selectionStart || 0
    const beforeCursor = val.slice(0, cursorPos)
    if (beforeCursor.endsWith('/') || beforeCursor.endsWith(' /')) {
      setDropdownOpen(true)
      setDropdownFilter('')
      // 计算下拉位置
      if (inputRef.current) {
        const rect = inputRef.current.getBoundingClientRect()
        setPosStyle({
          position: 'fixed',
          top: rect.bottom + 4,
          left: rect.left,
          zIndex: 200,
        })
      }
    }
  }

  const handleVarSelect = useCallback(
    (varRef: string) => {
      const currentVal = draftValue || value || ''
      // 找到最后一个 / 的位置，替换为变量
      const cursorPos = inputRef.current?.selectionStart || currentVal.length
      const beforeCursor = currentVal.slice(0, cursorPos)
      const afterCursor = currentVal.slice(cursorPos)
      const lastSlash = beforeCursor.lastIndexOf('/')
      const newVal = beforeCursor.slice(0, lastSlash) + varRef + afterCursor
      setDraftValue(newVal)
      onChange(newVal)
      setDropdownOpen(false)
      setIsEditingRaw(false)
      inputRef.current?.blur()
    },
    [draftValue, value, onChange]
  )

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' && dropdownOpen) {
      setDropdownOpen(false)
      e.preventDefault()
    }
  }

  const previewCommonStyle: React.CSSProperties = {
    width: '100%',
    border: '1px solid #e5e7eb',
    borderRadius: 8,
    background: '#fff',
    fontSize: 13,
    lineHeight: 1.6,
    cursor: 'text',
  }

  const previewContent = (
    <div
      onClick={() => {
        setIsEditingRaw(true)
        setDraftValue(value)
        setTimeout(() => inputRef.current?.focus(), 0)
      }}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          setIsEditingRaw(true)
          setDraftValue(value)
          setTimeout(() => inputRef.current?.focus(), 0)
        }
      }}
      style={{
        ...previewCommonStyle,
        minHeight: type === 'textarea' ? 120 : 38,
        padding: type === 'textarea' ? '10px 12px' : '8px 12px',
        display: 'flex',
        alignItems: type === 'textarea' ? 'flex-start' : 'center',
        flexWrap: 'wrap',
        gap: 6,
      }}
    >
      {value ? (
        displaySegments.map((segment, index) =>
          segment.type === 'text' ? (
            <span
              key={`text-${index}`}
              style={{
                whiteSpace: 'pre-wrap',
                color: '#111827',
              }}
            >
              {segment.value}
            </span>
          ) : (
            <span
              key={`ref-${index}`}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '3px 9px',
                borderRadius: 10,
                background: '#f8fafc',
                border: '1px solid #dbe4ff',
                color: '#1f2937',
                maxWidth: '100%',
              }}
              title={`${segment.nodeId}.${segment.outputId}`}
            >
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  minWidth: 18,
                  height: 18,
                  padding: '0 4px',
                  borderRadius: 6,
                  background: '#eef2ff',
                  color: '#4f46e5',
                  fontSize: 11,
                  fontWeight: 700,
                  flexShrink: 0,
                }}
              >
                {'</>'}
              </span>
              <span
                style={{
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  fontWeight: 500,
                }}
              >
                {segment.nodeName}
              </span>
              <span style={{ color: '#4f46e5', fontWeight: 600, whiteSpace: 'nowrap' }}>
                {'{x}'}
                {segment.outputTitle}
              </span>
            </span>
          )
        )
      ) : (
        <span style={{ color: '#9ca3af' }}>{placeholder}</span>
      )}
    </div>
  )

  if (type === 'textarea') {
    return (
      <div style={{ position: 'relative' }}>
        {isEditingRaw ? (
          <textarea
            ref={inputRef as React.RefObject<HTMLTextAreaElement>}
            className="codeTextarea"
            onChange={handleChange}
            onBlur={() => setIsEditingRaw(false)}
            onFocus={() => {
              setIsEditingRaw(true)
              setDraftValue(value)
            }}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            rows={6}
            value={draftValue}
          />
        ) : previewContent}
        <VariableDropdown
          open={dropdownOpen}
          onClose={() => setDropdownOpen(false)}
          onSelect={handleVarSelect}
          filter={dropdownFilter}
        />
      </div>
    )
  }

  return (
    <div style={{ position: 'relative' }}>
      {isEditingRaw ? (
        <input
          ref={inputRef as React.RefObject<HTMLInputElement>}
          onChange={handleChange}
          onBlur={() => setIsEditingRaw(false)}
          onFocus={() => {
            setIsEditingRaw(true)
            setDraftValue(value)
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          type="text"
          value={draftValue}
        />
      ) : previewContent}
      <VariableDropdown
        open={dropdownOpen}
        onClose={() => setDropdownOpen(false)}
        onSelect={handleVarSelect}
        filter={dropdownFilter}
      />
    </div>
  )
}

/**
 * 文件类型变量的 Value 字段：URL 输入 + 文件上传按钮。
 * 文件上传到后端 MinIO，返回 URL 后写入 value。
 * 上传逻辑用 useRef + 回调绕过闭包问题，不触发组件重渲染。
 */
function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="nodeInfoRow">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  )
}

function PortList({ title, items, empty }: { title: string; items: string[]; empty: string }) {
  return (
    <div>
      <span>{title}</span>
      {items.length ? items.map((item) => <em key={item}>{item}</em>) : <em>{empty}</em>}
    </div>
  )
}

function EmptyState() {
  return (
    <div className="nodePanelEmpty">
      选择一个节点来编辑配置
    </div>
  )
}
