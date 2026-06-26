'use client'

/**
 * 节点配置面板。
 * 参考 Sim/Dify 的 schema-driven 思路：节点只声明 subBlocks，面板按字段类型渲染表单。
 */

import { useEffect, useState } from 'react'
import type { SubBlockConfig } from '@/blocks/types'
import { getBlock } from '@/blocks/registry'
import type { ModelCatalog } from '@/lib/model-catalog'
import type { WorkflowRun } from '@/lib/workflows'
import { useWorkflowStore } from '@/stores/workflow'
import { NodeNextStep } from './node-next-step'
import { VariableSelector } from './variable-selector'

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

  const handleChange = (subBlockId: string, value: unknown) => {
    updateNodeData(node.id, {
      subBlockValues: { ...subBlockValues, [subBlockId]: value },
    })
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
                <pre>{formatJson(lastStep.outputs ?? lastStep.output)}</pre>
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
  onChange: (value: unknown) => void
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

function renderField(
  subBlock: SubBlockConfig,
  value: unknown,
  onChange: (value: unknown) => void,
  error?: string,
  modelOptions: ModelSelectOption[] = [],
  modelCatalogError = '',
) {
  const errorStyle = error ? { borderColor: '#ef4444' } : undefined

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
      <textarea
        className={subBlock.type === 'code' ? 'codeTextarea' : ''}
        onChange={(event) => onChange(event.target.value)}
        placeholder={subBlock.placeholder}
        rows={subBlock.rows ?? 4}
        style={errorStyle}
        value={stringValue(value)}
      />
    )
  }

  return (
    <input
      onChange={(event) => onChange(event.target.value)}
      placeholder={subBlock.placeholder}
      style={errorStyle}
      type="text"
      value={stringValue(value)}
    />
  )
}

function VariablesEditor({
  value,
  onChange,
}: {
  value: VariableItem[]
  onChange: (value: VariableItem[]) => void
}) {
  const updateVariable = (index: number, patch: Partial<VariableItem>) => {
    onChange(value.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item)))
  }

  return (
    <div className="variablesEditor">
      {value.map((item, index) => (
        <div className="variableRow" key={`${item.id}-${index}`}>
          <input
            aria-label="变量标识"
            onChange={(event) => updateVariable(index, { id: event.target.value })}
            placeholder="变量 ID"
            value={item.id}
          />
          <input
            aria-label="变量名称"
            onChange={(event) => updateVariable(index, { label: event.target.value })}
            placeholder="显示名称"
            value={item.label}
          />
          <select
            aria-label="变量类型"
            onChange={(event) => updateVariable(index, { type: event.target.value })}
            value={item.type}
          >
            {VARIABLE_TYPES.map((type) => (
              <option key={type.value} value={type.value}>
                {type.label}
              </option>
            ))}
          </select>
          <input
            aria-label="默认值"
            onChange={(event) => updateVariable(index, { defaultValue: event.target.value })}
            placeholder="默认值（可选）"
            value={item.defaultValue ?? ''}
          />
          <label className="compactCheck">
            <input
              checked={item.required !== false}
              onChange={(event) => updateVariable(index, { required: event.target.checked })}
              type="checkbox"
            />
            必填
          </label>
          <button
            onClick={() => onChange(value.filter((_, itemIndex) => itemIndex !== index))}
            type="button"
          >
            删除
          </button>
        </div>
      ))}
      <button
        className="addFieldButton"
        onClick={() => onChange([...value, { id: `var_${value.length + 1}`, label: '新变量', type: 'text', required: false }])}
        type="button"
      >
        添加变量
      </button>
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
        <div className="variableRow" key={`${item.variable}-${index}`}>
          <input
            aria-label="输出字段名"
            onChange={(event) => updateItem(index, { variable: event.target.value })}
            placeholder="字段名，例如 result"
            value={item.variable}
          />
          <VariableSelector
            onChange={(nextValue) => updateItem(index, { value: String(nextValue) })}
            placeholder="例如：{{llm.output}}"
            value={item.value}
          />
          <button
            onClick={() => onChange(value.filter((_, itemIndex) => itemIndex !== index))}
            type="button"
          >
            删除
          </button>
        </div>
      ))}
      <button
        className="addFieldButton"
        onClick={() => onChange([...value, { variable: `field_${value.length + 1}`, value: '' }])}
        type="button"
      >
        添加输出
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
      {rows.length ? rows.map(([key, itemValue]) => (
        <div className="keyValueRow" key={key}>
          <input aria-label="配置名" onChange={(event) => updateKey(key, event.target.value)} placeholder="字段" value={key} />
          <input aria-label="配置值" onChange={(event) => updateValue(key, event.target.value)} placeholder="值" value={stringValue(itemValue)} />
          <button onClick={() => {
            const next = { ...value }
            delete next[key]
            onChange(next)
          }} type="button">
            删除
          </button>
        </div>
      )) : <p className="emptyHint">暂无扩展配置。</p>}
      <button
        className="addFieldButton"
        onClick={() => onChange({ ...value, [`field_${rows.length + 1}`]: '' })}
        type="button"
      >
        添加配置项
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
