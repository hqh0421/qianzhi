'use client'

/**
 * 节点配置面板。
 * 参考 Sim/Dify 的 schema-driven 思路：节点只声明 subBlocks，面板按字段类型渲染表单。
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import type { SubBlockConfig } from '@/blocks/types'
import { getBlock } from '@/blocks/registry'
import type { ModelCatalog } from '@/lib/model-catalog'
import type { WorkflowRun } from '@/lib/workflows'
import { useWorkflowStore } from '@/stores/workflow'
import { NodeNextStep } from './node-next-step'
import { VariableSelector } from './variable-selector'
import { VariableDropdown } from './variable-dropdown'

type VariableItem = {
  id: string
  type: string
  label: string
  required?: boolean
  defaultValue?: string
}

type EndOutputItem = {
  variable: string
  value: string
}

type ModelSelectOption = {
  value: string
  label: string
  hint: string
}

const VARIABLE_TYPES = [
  { label: '短文本', value: 'text' },
  { label: '长文本', value: 'paragraph' },
  { label: '数字', value: 'number' },
  { label: '布尔', value: 'boolean' },
  { label: '文件', value: 'file' },
]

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

  if (!selectedNodeId) {
    return <EmptyState />
  }

  const node = nodes.find((item) => item.id === selectedNodeId)
  if (!node) return <EmptyState />

  const { blockType, name, subBlockValues, color } = node.data as {
    blockType: string
    name: string
    subBlockValues: Record<string, unknown>
    color: string
  }

  const config = getBlock(blockType)
  if (!config) return <EmptyState />

  const handleChange = (subBlockId: string, value: unknown | ((prev: unknown) => unknown)) => {
    if (typeof value === 'function') {
      const updater = value as (prev: unknown) => unknown
      updateNodeData(node.id, (data: any) => ({
        ...data,
        subBlockValues: { ...data.subBlockValues, [subBlockId]: updater(data.subBlockValues[subBlockId]) },
      }))
    } else {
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
                const rawValue = subBlockValues[subBlock.id] ?? subBlock.value ?? ''
                const error = validateSubBlock(subBlock, rawValue)
                return (
                  <ConfigField
                    key={subBlock.id}
                    subBlock={subBlock}
                    value={rawValue}
                    onChange={(value) => handleChange(subBlock.id, value)}
                    allValues={subBlockValues}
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
              {config.outputs.length ? (
                <NodeNextStep
                  nodeId={node.id}
                  blockType={blockType}
                  sourceLabel={name}
                />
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
    <label className="nodeField">
      <span>
        {subBlock.title}
        {subBlock.required ? <span className="nodeFieldRequired"> *</span> : null}
      </span>
      {renderField(subBlock, value, onChange, error, modelOptions, modelCatalogError)}
      {error ? <span className="nodeFieldError">{error}</span> : null}
      {subBlock.helper ? <small>{subBlock.helper}</small> : null}
    </label>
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

function VariablesEditor({
  value,
  onChange,
}: {
  value: VariableItem[]
  onChange: (value: VariableItem[] | ((prev: VariableItem[]) => VariableItem[])) => void
}) {
  const updateVariable = (index: number, patch: Partial<VariableItem>) => {
    onChange((prev) => prev.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item)))
  }

  return (
    <div className="variablesEditor">
      {value.map((item, index) => (
        <div className="variableCard" key={`${item.id}-${index}`}>
          <div className="variableCardHeader">
            <span>Input {index + 1}</span>
            <button
              onClick={() => onChange(value.filter((_, itemIndex) => itemIndex !== index))}
              title="删除"
              type="button"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
            </button>
          </div>
          <div className="fieldRowInline">
            <div className="fieldRow">
              <label>Name</label>
              <input
                onChange={(event) => updateVariable(index, { id: event.target.value })}
                placeholder="变量 ID"
                value={item.id}
              />
            </div>
            <div className="fieldRow">
              <label>Type</label>
              <select
                onChange={(event) => updateVariable(index, { type: event.target.value })}
                value={item.type}
              >
                {VARIABLE_TYPES.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="fieldRow">
            <label>Description</label>
            <input
              onChange={(event) => updateVariable(index, { label: event.target.value })}
              placeholder="描述该字段的用途"
              value={item.label}
            />
          </div>
          {item.type === 'file' ? (
            <FileValueField
              value={item.defaultValue ?? ''}
              onChange={(val) => updateVariable(index, { defaultValue: val })}
            />
          ) : (
            <div className="fieldRow">
              <label>Value</label>
              <input
                onChange={(event) => updateVariable(index, { defaultValue: event.target.value })}
                placeholder="默认值（可选）"
                value={item.defaultValue ?? ''}
              />
            </div>
          )}
        </div>
      ))}
      <button
        className="addFieldButton"
        onClick={() => onChange([...value, { id: `var_${value.length + 1}`, label: '新变量', type: 'text', required: false }])}
        type="button"
      >
        + 添加输入
      </button>
    </div>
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
  const inputRef = useRef<HTMLInputElement | HTMLTextAreaElement>(null)
  const [posStyle, setPosStyle] = useState<React.CSSProperties>({})

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const val = e.target.value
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
      const currentVal = value || ''
      // 找到最后一个 / 的位置，替换为变量
      const cursorPos = inputRef.current?.selectionStart || currentVal.length
      const beforeCursor = currentVal.slice(0, cursorPos)
      const afterCursor = currentVal.slice(cursorPos)
      const lastSlash = beforeCursor.lastIndexOf('/')
      const newVal = beforeCursor.slice(0, lastSlash) + varRef + afterCursor
      onChange(newVal)
      setDropdownOpen(false)
    },
    [value, onChange]
  )

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' && dropdownOpen) {
      setDropdownOpen(false)
      e.preventDefault()
    }
  }

  if (type === 'textarea') {
    return (
      <div style={{ position: 'relative' }}>
        <textarea
          ref={inputRef as React.RefObject<HTMLTextAreaElement>}
          className="codeTextarea"
          onChange={handleChange}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          rows={6}
          value={value}
        />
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
      <input
        ref={inputRef as React.RefObject<HTMLInputElement>}
        onChange={handleChange}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        type="text"
        value={value}
      />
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
function FileValueField({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  // 用 ref 存 onChange，避免异步闭包拿到旧值
  const onChangeRef = useRef(onChange)
  onChangeRef.current = onChange

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    // 清空 input 允许重复上传同一文件
    event.target.value = ''

    const formData = new FormData()
    formData.append('file', file)
    fetch('/api/v1/files/upload', { method: 'POST', body: formData })
      .then((res) => {
        if (!res.ok) throw new Error('上传失败')
        return res.json()
      })
      .then((data) => {
        // 通过 ref 回调，不依赖闭包
        onChangeRef.current(data.url || data.id || '')
      })
      .catch((err) => {
        console.error('文件上传失败:', err)
        alert('文件上传失败，请重试')
      })
  }

  return (
    <div className="fieldRow">
      <div className="fileValueHeader">
        <label>Value</label>
        <input
          ref={fileInputRef}
          accept="*/*"
          onChange={handleFileChange}
          type="file"
          style={{ display: 'none' }}
        />
        <button
          className="fileUploadBtn"
          onClick={() => fileInputRef.current?.click()}
          title="上传文件到服务器"
          type="button"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
          上传文件
        </button>
      </div>
      <input
        onChange={(event) => onChange(event.target.value)}
        placeholder="https://example.com/file.pdf 或上传后自动填入"
        value={value}
      />
    </div>
  )
}

function EndOutputsEditor({
  value,
  onChange,
}: {
  value: EndOutputItem[]
  onChange: (value: EndOutputItem[]) => void
}) {
  const updateItem = (index: number, patch: Partial<EndOutputItem>) => {
    onChange(value.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item)))
  }

  return (
    <div className="variablesEditor">
      {value.map((item, index) => (
        <div className="variableCard" key={`${item.variable}-${index}`}>
          <div className="variableCardHeader">
            <span>Output {index + 1}</span>
            <button
              onClick={() => onChange(value.filter((_, itemIndex) => itemIndex !== index))}
              title="删除"
              type="button"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
            </button>
          </div>
          <div className="fieldRow">
            <label>Name</label>
            <input
              onChange={(event) => updateItem(index, { variable: event.target.value })}
              placeholder="字段名，例如 result"
              value={item.variable}
            />
          </div>
          <div className="fieldRow">
            <label>Value</label>
            <VariableSelector
              onChange={(nextValue) => updateItem(index, { value: String(nextValue) })}
              placeholder="例如：{{llm.output}}"
              value={item.value}
            />
          </div>
        </div>
      ))}
      <button
        className="addFieldButton"
        onClick={() => onChange([...value, { variable: `field_${value.length + 1}`, value: '' }])}
        type="button"
      >
        + 添加输出
      </button>
    </div>
  )
}

function KeyValueEditor({
  value,
  onChange,
}: {
  value: Record<string, unknown>
  onChange: (value: Record<string, unknown>) => void
}) {
  const rows = Object.entries(value)
  const updateKey = (oldKey: string, nextKey: string) => {
    const next = { ...value }
    const oldValue = next[oldKey]
    delete next[oldKey]
    if (nextKey.trim()) next[nextKey.trim()] = oldValue
    onChange(next)
  }
  const updateValue = (key: string, nextValue: string) => {
    onChange({ ...value, [key]: nextValue })
  }

  return (
    <div className="keyValueEditor">
      {rows.length ? rows.map(([key, itemValue], index) => (
        <div className="variableCard" key={key}>
          <div className="variableCardHeader">
            <span>Item {index + 1}</span>
            <button
              onClick={() => {
                const next = { ...value }
                delete next[key]
                onChange(next)
              }}
              title="删除"
              type="button"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
            </button>
          </div>
          <div className="fieldRow">
            <label>Key</label>
            <input onChange={(event) => updateKey(key, event.target.value)} placeholder="字段名" value={key} />
          </div>
          <div className="fieldRow">
            <label>Value</label>
            <input onChange={(event) => updateValue(key, event.target.value)} placeholder="值" value={stringValue(itemValue)} />
          </div>
        </div>
      )) : <p className="emptyHint">暂无扩展配置。</p>}
      <button
        className="addFieldButton"
        onClick={() => onChange({ ...value, [`field_${rows.length + 1}`]: '' })}
        type="button"
      >
        + 添加配置项
      </button>
    </div>
  )
}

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

function stringValue(value: unknown) {
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  if (value == null) return ''
  return JSON.stringify(value)
}

function toObject(value: unknown): Record<string, unknown> {
  if (value && typeof value === 'object' && !Array.isArray(value)) return value as Record<string, unknown>
  if (typeof value === 'string' && value.trim()) {
    try {
      const parsed = JSON.parse(value)
      return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
    } catch {
      return {}
    }
  }
  return {}
}

function toVariables(value: unknown): VariableItem[] {
  if (Array.isArray(value)) return value.map(normalizeVariable)
  if (typeof value === 'string' && value.trim()) {
    try {
      const parsed = JSON.parse(value)
      return Array.isArray(parsed) ? parsed.map(normalizeVariable) : []
    } catch {
      return []
    }
  }
  return []
}

function toEndOutputs(value: unknown): EndOutputItem[] {
  if (!Array.isArray(value)) return []
  return value
    .filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
    .map((item) => ({
      variable: String(item.variable ?? ''),
      value: String(item.value ?? ''),
    }))
}

function normalizeVariable(value: unknown): VariableItem {
  const item = value && typeof value === 'object' ? value as Partial<VariableItem> : {}
  return {
    id: item.id || 'query',
    label: item.label || '用户输入',
    type: item.type || 'paragraph',
    required: item.required !== false,
    defaultValue: item.defaultValue,
  }
}
