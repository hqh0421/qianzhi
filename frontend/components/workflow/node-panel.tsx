'use client'

/**
 * 节点配置面板。
 * 参考 Sim/Dify 的 schema-driven 思路：节点只声明 subBlocks，面板按字段类型渲染表单。
 */

import { Bug, Play, Plus, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { SubBlockConfig } from '@/blocks/types'
import { getBlock } from '@/blocks/registry'
import ModelCatalogSelect, { type ModelCatalogSelectOption } from '@/components/ui/model-catalog-select'
import { apiGet } from '@/lib/api'
import { listBuiltinSubAgents, listWorkspaceAgents } from '@/lib/agent-registry'
import type { ModelCatalog } from '@/lib/model-catalog'
import type { WorkflowRun } from '@/lib/workflows'
import { useWorkflowStore } from '@/stores/workflow'
import { ConditionBuilderEditor, EndOutputsEditor, IterationConfigEditor, KeyValueEditor, LoopConfigEditor, VariablesEditor } from './editors'
import { operatorNeedsValue, stringValue, toEndOutputs, toIfElseConfig, toObject, toVariables } from './editors'
import { getNodeControlOutputPorts, getNodeDataOutputPorts } from './dynamic-outputs'
import { NodeNextStep } from './node-next-step'
import { VariableSelector } from './variable-selector'
import { VariableDropdown } from './variable-dropdown'
import { tokenizeVariableReferences } from './variable-reference'

export function NodePanel({
  lastRun = null,
  lastStep = null,
  onResolveWorkflowApproval,
  onRunSelectedNode,
  isRunningNode = false,
}: {
  lastRun?: WorkflowRun | null
  lastStep?: WorkflowRun['steps'][number] | null
  onResolveWorkflowApproval?: (decision: 'approve' | 'reject') => Promise<void>
  onRunSelectedNode?: (mode: 'run' | 'debug') => void
  isRunningNode?: boolean
}) {
  const { nodes, edges, selectedNodeId, updateNodeData } = useWorkflowStore()
  const [approvalSubmitting, setApprovalSubmitting] = useState(false)
  const [panelTab, setPanelTab] = useState<'settings' | 'last-run'>('settings')
  const [llmModelOptions, setLlmModelOptions] = useState<ModelCatalogSelectOption[]>([])
  const [modelCatalogError, setModelCatalogError] = useState('')
  const [dynamicTools, setDynamicTools] = useState<ToolOption[]>([])
  const [dynamicToolsError, setDynamicToolsError] = useState('')
  const [draftSubBlockValues, setDraftSubBlockValues] = useState<Record<string, unknown>>({})

  useEffect(() => {
    setPanelTab('settings')
  }, [selectedNodeId])

  useEffect(() => {
    // A write-action workflow pauses before the tool node is recorded as done.
    // Switch to the result tab so the approval request is visible immediately.
    if (lastRun?.status === 'waiting_approval' && lastRun.approvalRequest) {
      setPanelTab('last-run')
    }
  }, [lastRun?.approvalId, lastRun?.approvalRequest, lastRun?.status])

  useEffect(() => {
    let cancelled = false

    async function loadLlmModels() {
      try {
        const data = await apiGet<{ catalog?: ModelCatalog; error?: string }>('/model/catalog')
        if (!data.catalog)
          throw new Error(data.error || '读取模型配置失败')

        if (cancelled)
          return

        const options = data.catalog.providers.flatMap(provider =>
          provider.models
            .filter(model => model.type === 'llm' && model.enabled)
            .map(model => ({ model, provider })),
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

  useEffect(() => {
    let cancelled = false

    async function loadIntegrationTools() {
      try {
        const data = await apiGet<{ tools?: Array<{ name: string; title: string; description: string; category: string; service?: string; params?: Record<string, unknown>; inputSchema?: ToolInputSchema }> }>('/agents/tools')
        if (cancelled) return
        const tools = (data.tools || [])
          .filter((tool) => tool.category === 'integration')
          .map((tool) => ({
            name: tool.name,
            label: tool.title || tool.name,
            desc: tool.description || '第三方应用动作',
            icon: tool.service === 'dingtalk' ? '钉' : tool.service === 'feishu' ? '飞' : 'G',
            group: `${tool.service} 集成`,
            inputSchema: tool.inputSchema,
            approval: tool.params?.approvalMode === 'always',
          }))
        setDynamicTools(tools)
        setDynamicToolsError('')
      } catch (error) {
        if (!cancelled) {
          setDynamicTools([])
          setDynamicToolsError(error instanceof Error ? error.message : '插件动作加载失败')
        }
      }
    }

    void loadIntegrationTools()
    return () => { cancelled = true }
  }, [])
  const node = selectedNodeId ? nodes.find((item) => item.id === selectedNodeId) ?? null : null
  const nodeData = (node?.data ?? {}) as {
    blockType?: string
    name?: string
    subBlockValues?: Record<string, unknown>
    dataBindings?: DataBinding[]
    color?: string
  }
  const blockType = nodeData.blockType || ''
  const name = nodeData.name || ''
  const subBlockValues = nodeData.subBlockValues || {}
  const color = nodeData.color || '#6366f1'
  const config = blockType ? getBlock(blockType) : null
  const outputPorts = config ? getNodeControlOutputPorts(blockType, subBlockValues) : []
  const dataBindings = nodeData.dataBindings || []
  const upstreamNodeIds = node ? getUpstreamNodeIds(node.id, edges) : new Set<string>()
  const bindingSourceNodes = nodes.filter((item) => upstreamNodeIds.has(item.id))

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

  const updateDataBindings = (nextBindings: DataBinding[]) => {
    updateNodeData(node.id, { dataBindings: nextBindings })
  }

  const updateDataBinding = (index: number, patch: Partial<DataBinding>) => {
    updateDataBindings(dataBindings.map((binding, bindingIndex) => (
      bindingIndex === index ? { ...binding, ...patch } : binding
    )))
  }

  const addDataBinding = () => {
    const sourceNode = bindingSourceNodes[0]
    updateDataBindings([
      ...dataBindings,
      {
        sourceNodeId: sourceNode?.id || '',
        sourceOutput: 'output',
        targetField: '',
      },
    ])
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

      <div className="nodePanelRunActions">
        <button className="nodeActionButton" disabled={isRunningNode} onClick={() => onRunSelectedNode?.('debug')} type="button">
          <Bug size={14} /> 调试当前节点
        </button>
        <button className="nodeActionButton primary" disabled={isRunningNode} onClick={() => onRunSelectedNode?.('run')} type="button">
          <Play size={14} /> 执行当前节点
        </button>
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

          {config.triggers?.enabled && (
            <div className="nodePanelSection">
              <h3>触发器</h3>
              <div className="nodeForm">
                <InfoRow label="模式" value={config.triggers.available.join(' / ')} />
                <small style={{ color: '#94a3b8', fontSize: 12 }}>
                  支持 {config.triggers.available.map((t) => {
                    const labels: Record<string, string> = { chat: '对话', manual: '手动', api: 'API' }
                    return labels[t] || t
                  }).join('、')} 触发方式
                </small>
              </div>
            </div>
          )}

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
                    dynamicTools={dynamicTools}
                    dynamicToolsError={dynamicToolsError}
                    modelCatalogError={modelCatalogError}
                  />
                )
              })}
            </div>
          </div>

          <div className="nodePanelSection">
            <div className="nodeDataBindingHeading">
              <div>
                <h3>数据输入映射</h3>
                <small>将上游节点的输出写入当前节点配置；不会改变画布连线或执行顺序。</small>
              </div>
              <button className="nodeDataBindingAdd" disabled={!bindingSourceNodes.length} onClick={addDataBinding} type="button">
                <Plus size={14} /> 添加映射
              </button>
            </div>
            {dataBindings.length ? (
              <div className="nodeDataBindingList">
                {dataBindings.map((binding, index) => {
                  const sourceNode = bindingSourceNodes.find((item) => item.id === binding.sourceNodeId)
                  const sourceData = (sourceNode?.data ?? {}) as { blockType?: string, subBlockValues?: Record<string, unknown> }
                  const sourceConfig = sourceData.blockType ? getBlock(sourceData.blockType) : null
                  const sourceOutputs = sourceConfig
                    ? getNodeDataOutputPorts(sourceData.blockType || '')
                    : []
                  return (
                    <div className="nodeDataBindingRow" key={`${binding.sourceNodeId}-${binding.targetField}-${index}`}>
                      <select
                        aria-label="来源节点"
                        onChange={(event) => updateDataBinding(index, { sourceNodeId: event.target.value, sourceOutput: 'output' })}
                        value={binding.sourceNodeId}
                      >
                        <option value="">选择来源节点</option>
                        {bindingSourceNodes.map((item) => (
                          <option key={item.id} value={item.id}>{String((item.data as { name?: string }).name || item.id)}</option>
                        ))}
                      </select>
                      <select
                        aria-label="来源输出"
                        disabled={!binding.sourceNodeId}
                        onChange={(event) => updateDataBinding(index, { sourceOutput: event.target.value })}
                        value={binding.sourceOutput || 'output'}
                      >
                        <option value="output">默认输出</option>
                        {sourceOutputs.filter((output) => output.id !== 'output').map((output) => (
                          <option key={output.id} value={output.id}>{output.title}</option>
                        ))}
                      </select>
                      <input
                        aria-label="目标配置字段"
                        onChange={(event) => updateDataBinding(index, { targetField: event.target.value })}
                        placeholder="目标字段，如 body.customer.email"
                        value={binding.targetField}
                      />
                      <button aria-label="删除映射" className="nodeDataBindingDelete" onClick={() => updateDataBindings(dataBindings.filter((_, bindingIndex) => bindingIndex !== index))} type="button">
                        <Trash2 size={15} />
                      </button>
                    </div>
                  )
                })}
              </div>
            ) : (
              <div className="nodeDataBindingEmpty">当前节点暂无显式数据映射。需要引用上游结果时再添加即可。</div>
            )}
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
          {lastRun?.status === 'waiting_approval' && lastRun.approvalRequest?.nodeId === node.id ? (
            <div className="nodeApprovalCard">
              <strong>运行前审批</strong>
              <p>{lastRun.approvalRequest.title}</p>
              <small>{lastRun.approvalRequest.description || '该动作需要批准后才会执行。'}</small>
              {lastRun.approvalRequest.arguments ? <pre>{formatJson(lastRun.approvalRequest.arguments)}</pre> : null}
              <div className="nodeApprovalActions">
                <button disabled={approvalSubmitting || !onResolveWorkflowApproval} onClick={async () => {
                  if (!onResolveWorkflowApproval) return
                  setApprovalSubmitting(true)
                  try { await onResolveWorkflowApproval('approve') } finally { setApprovalSubmitting(false) }
                }} type="button">批准并继续</button>
                <button disabled={approvalSubmitting || !onResolveWorkflowApproval} onClick={async () => {
                  if (!onResolveWorkflowApproval) return
                  setApprovalSubmitting(true)
                  try { await onResolveWorkflowApproval('reject') } finally { setApprovalSubmitting(false) }
                }} type="button">拒绝</button>
              </div>
            </div>
          ) : null}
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
              {getIterationTraces(lastStep.outputs).length ? (
                <div className="nodeLastRunBlock">
                  <span>迭代明细</span>
                  <details>
                    <summary>{`查看 ${getIterationTraces(lastStep.outputs).length} 个元素的子步骤`}</summary>
                    {getIterationTraces(lastStep.outputs).map((trace, index) => (
                      <pre key={`${String(trace.index ?? index)}-${trace.status ?? 'unknown'}`}>
                        {formatJson(trace)}
                      </pre>
                    ))}
                  </details>
                </div>
              ) : null}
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

function getIterationTraces(outputs: unknown): Array<Record<string, unknown>> {
  if (!outputs || typeof outputs !== 'object') return []
  const traces = (outputs as Record<string, unknown>).traces
  return Array.isArray(traces)
    ? traces.filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === 'object')
    : []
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
  dynamicTools,
  dynamicToolsError,
}: {
  subBlock: SubBlockConfig
  value: unknown
  onChange: (value: unknown | ((prev: unknown) => unknown)) => void
  allValues?: Record<string, unknown>
  error?: string
  modelOptions: ModelCatalogSelectOption[]
  modelCatalogError: string
  dynamicTools: ToolOption[]
  dynamicToolsError: string
}) {
  if (subBlock.condition && allValues) {
    const { field, value: requiredValue } = subBlock.condition
    const actualValue = String(allValues[field])
    const matches = Array.isArray(requiredValue)
      ? requiredValue.includes(actualValue)
      : actualValue === requiredValue
    if (!matches) {
      return null
    }
  }
  const selectedIntegrationTool = subBlock.id === 'payload'
    ? dynamicTools.find((tool) => tool.name === stringValue(allValues?.tool))
    : undefined

  return (
    <div className="nodeField">
      <span>
        {subBlock.title}
        {subBlock.required ? <span className="nodeFieldRequired"> *</span> : null}
      </span>
      {selectedIntegrationTool?.inputSchema ? (
        <IntegrationPayloadEditor
          schema={selectedIntegrationTool.inputSchema}
          value={toObject(value)}
          onChange={onChange}
        />
      ) : renderField(subBlock, value, onChange, error, modelOptions, modelCatalogError, dynamicTools, dynamicToolsError)}
      {error ? <span className="nodeFieldError">{error}</span> : null}
      {subBlock.helper ? <small>{subBlock.helper}</small> : null}
    </div>
  )
}

/** 可用工具列表（对齐 Sim 的 tool-input，中文标签） */
/**
 * 平台实际注册的工具列表（与 backend ToolRegistryProvider 保持一致）。
 * 参考 Sim 的 tool-input 组件：内置工具来自 block 注册表中 category === 'tools' 的 blocks。
 * 我们平台的 agent 可用工具 = ToolRegistryProvider 注册的 workflow tools。
 */
type DataBinding = {
  sourceNodeId: string
  sourceOutput?: string
  targetField: string
}

function getUpstreamNodeIds(targetNodeId: string, edges: Array<{ source: string, target: string }>) {
  const upstreamIds = new Set<string>()
  const pending = [targetNodeId]
  while (pending.length) {
    const targetId = pending.pop()
    if (!targetId) continue
    for (const edge of edges) {
      if (edge.target !== targetId || upstreamIds.has(edge.source)) continue
      upstreamIds.add(edge.source)
      pending.push(edge.source)
    }
  }
  return upstreamIds
}

interface ToolParamDef { id: string; label: string; type: 'input' | 'textarea' | 'dropdown' | 'switch'; placeholder?: string; options?: { label: string; value: string }[]; defaultValue?: unknown }
type ToolInputSchema = {
  properties?: Record<string, {
    title?: string
    description?: string
    type?: string
    items?: { type?: string }
    enum?: unknown[]
    default?: unknown
  }>
  required?: string[]
}
type ToolOption = { name: string; label: string; desc: string; icon: string; group: string; params?: ToolParamDef[]; inputSchema?: ToolInputSchema; approval?: boolean }

function actionKeyFingerprint(value: string) {
  return value.replace(/[^a-z0-9]/gi, '').toLowerCase()
}

function readActionValue(payload: Record<string, unknown>, key: string) {
  if (key in payload) return payload[key]
  const fingerprint = actionKeyFingerprint(key)
  const legacyKey = Object.keys(payload).find((candidate) => actionKeyFingerprint(candidate) === fingerprint)
  return legacyKey ? payload[legacyKey] : undefined
}

function writeActionValue(payload: Record<string, unknown>, key: string, value: unknown) {
  const fingerprint = actionKeyFingerprint(key)
  const withoutLegacyKeys = Object.fromEntries(
    Object.entries(payload).filter(([candidate]) => actionKeyFingerprint(candidate) !== fingerprint),
  )
  return { ...withoutLegacyKeys, [key]: value }
}

function hasConfiguredActionValue(payload: Record<string, unknown>, key: string) {
  const value = readActionValue(payload, key)
  if (Array.isArray(value)) return value.some((item) => String(item).trim())
  if (value && typeof value === 'object') return Object.keys(value).length > 0
  return value !== undefined && value !== null && String(value).trim() !== ''
}

function IntegrationStringList({ value, onChange, placeholder }: {
  value: unknown
  onChange: (value: string[]) => void
  placeholder?: string
}) {
  const items = Array.isArray(value)
    ? value.map((item) => String(item))
    : typeof value === 'string' && value.trim() ? [value] : ['']
  const update = (index: number, nextValue: string) => {
    const next = items.map((item, itemIndex) => itemIndex === index ? nextValue : item)
    onChange(next)
  }
  return (
    <div className="integrationStringList">
      {items.map((item, index) => (
        <div className="integrationStringRow" key={index}>
          <div className="integrationStringInput">
            <VarInput value={item} onChange={(next) => update(index, next)} placeholder={placeholder} />
          </div>
          {items.length > 1 ? (
            <button
              aria-label="删除此项"
              className="integrationListRemove"
              onClick={() => onChange(items.filter((_, itemIndex) => itemIndex !== index))}
              title="删除"
              type="button"
            >
              <Trash2 size={15} />
            </button>
          ) : null}
        </div>
      ))}
      <button className="integrationListAdd" onClick={() => onChange([...items, ''])} type="button">
        <Plus size={15} /> 添加一项
      </button>
    </div>
  )
}

function IntegrationPayloadEditor({ schema, value, onChange }: {
  schema: ToolInputSchema
  value: Record<string, unknown>
  onChange: (value: unknown) => void
}) {
  const properties = schema.properties || {}
  const required = new Set(schema.required || [])
  const update = (key: string, nextValue: unknown) => onChange(writeActionValue(value, key, nextValue))
  const entries = Object.entries(properties)
  const primaryEntries = entries.filter(([key]) => required.has(key) || hasConfiguredActionValue(value, key))
  const optionalEntries = entries.filter(([key]) => !required.has(key) && !hasConfiguredActionValue(value, key))

  const renderActionField = ([key, definition]: [string, NonNullable<ToolInputSchema['properties']>[string]]) => {
    const fieldValue = readActionValue(value, key) ?? definition.default ?? ''
    const title = definition.title || key
    const multiline = /(?:body|text|description)/i.test(key)
    return (
      <label className="integrationActionField" key={key}>
        <span className="integrationActionFieldTitle">
          <span>{title}{required.has(key) ? <b> *</b> : null}</span>
          {title !== key ? <code>{key}</code> : null}
        </span>
        {definition.type === 'array' ? (
          <IntegrationStringList
            value={fieldValue}
            onChange={(next) => update(key, next)}
            placeholder={key === 'to' ? 'recipient@example.com 或 {{start.to}}' : `{{start.${key}}}`}
          />
        ) : definition.type === 'object' ? (
          <KeyValueEditor value={toObject(fieldValue)} onChange={(next) => update(key, next)} />
        ) : Array.isArray(definition.enum) ? (
          <select value={stringValue(fieldValue)} onChange={(event) => update(key, event.target.value)}>
            <option value="" disabled>请选择</option>
            {definition.enum.map((option) => <option key={String(option)} value={String(option)}>{String(option)}</option>)}
          </select>
        ) : definition.type === 'integer' || definition.type === 'number' ? (
          <input type="number" value={typeof fieldValue === 'number' ? fieldValue : Number(fieldValue || 0)} onChange={(event) => update(key, Number(event.target.value))} />
        ) : (
          <VarInput
            value={stringValue(fieldValue)}
            onChange={(next) => update(key, next)}
            placeholder={`{{start.${key}}}`}
            type={multiline ? 'textarea' : 'text'}
            rows={multiline ? 4 : 1}
          />
        )}
        {definition.description ? <small>{definition.description}</small> : null}
      </label>
    )
  }

  return (
    <div className="integrationPayloadEditor">
      <div className="integrationPayloadHint">字段来自已选插件动作；可填写固定值，也可选择上游变量。</div>
      {primaryEntries.map(renderActionField)}
      {optionalEntries.length ? (
        <details className="integrationOptionalFields">
          <summary>可选参数 <span>{optionalEntries.length}</span></summary>
          <div>{optionalEntries.map(renderActionField)}</div>
        </details>
      ) : null}
    </div>
  )
}

const AVAILABLE_TOOLS: ToolOption[] = [
  // 搜索与浏览
  { name: 'web_search', label: '网络搜索', desc: '通过 DuckDuckGo 搜索网络内容', icon: '🔍', group: '搜索与浏览', params: [
    { id: 'query', label: '搜索关键词', type: 'input', placeholder: '{{start.query}}', defaultValue: '' },
    { id: 'maxResults', label: '最大结果数', type: 'input', placeholder: '5', defaultValue: '5' },
  ]},
  { name: 'browser', label: '浏览器自动化', desc: '控制浏览器进行网页操作', icon: '🌐', group: '搜索与浏览', params: [
    { id: 'url', label: '目标 URL', type: 'input', placeholder: 'https://example.com' },
    { id: 'action', label: '操作', type: 'dropdown', options: [{ label: '打开页面', value: 'open' }, { label: '提取内容', value: 'extract' }, { label: '截图', value: 'screenshot' }], defaultValue: 'open' },
  ]},
  // 数据与请求
  { name: 'http_request', label: 'HTTP 请求', desc: '发送自定义 HTTP 请求', icon: '🔗', group: '数据与请求', params: [
    { id: 'url', label: 'URL', type: 'input', placeholder: 'https://api.example.com/data' },
    { id: 'method', label: '方法', type: 'dropdown', options: [{ label: 'GET', value: 'GET' }, { label: 'POST', value: 'POST' }, { label: 'PUT', value: 'PUT' }, { label: 'DELETE', value: 'DELETE' }], defaultValue: 'GET' },
    { id: 'headers', label: 'Headers (JSON)', type: 'textarea', placeholder: '{"Content-Type": "application/json"}' },
    { id: 'body', label: 'Body', type: 'textarea', placeholder: '请求体' },
  ]},
  { name: 'knowledge_retrieval', label: '知识库检索', desc: '从知识库中检索相关内容', icon: '📚', group: '数据与请求', params: [
    { id: 'query', label: '检索查询', type: 'input', placeholder: '{{start.query}}' },
    { id: 'topK', label: '返回条数', type: 'input', placeholder: '3', defaultValue: '3' },
  ]},
  { name: 'knowledge_index', label: '知识库索引', desc: '向知识库中写入文档', icon: '📝', group: '数据与请求', params: [
    { id: 'content', label: '文档内容', type: 'textarea', placeholder: '要索引的文本内容' },
    { id: 'metadata', label: '元数据 (JSON)', type: 'textarea', placeholder: '{"source": "workflow"}' },
  ]},
  // 文件操作
  { name: 'file_read', label: '读取文件', desc: '读取项目 workspace 中的文件', icon: '📄', group: '文件操作', params: [
    { id: 'path', label: '文件路径', type: 'input', placeholder: './data/input.txt' },
  ]},
  { name: 'file_write', label: '写入文件', desc: '向项目 workspace 写入文件', icon: '✏️', group: '文件操作', params: [
    { id: 'path', label: '文件路径', type: 'input', placeholder: './output/result.txt' },
    { id: 'content', label: '文件内容', type: 'textarea', placeholder: '要写入的内容' },
  ]},
  { name: 'file_list', label: '列出文件', desc: '列出目录中的文件', icon: '📋', group: '文件操作', params: [
    { id: 'path', label: '目录路径', type: 'input', placeholder: './data' },
  ]},
  { name: 'file_delete', label: '删除文件', desc: '删除项目 workspace 中的文件', icon: '🗑️', group: '文件操作', params: [
    { id: 'path', label: '文件路径', type: 'input', placeholder: './output/temp.txt' },
  ]},
  // 生成
  { name: 'text_to_image', label: '文本生成图片', desc: '通过 Pollinations 生成图片', icon: '🎨', group: '生成', params: [
    { id: 'prompt', label: '图片描述', type: 'textarea', placeholder: '描述要生成的图片内容' },
  ]},
  { name: 'tts', label: '文本转语音', desc: '通过 MiniMax TTS 将文本转为语音', icon: '🔊', group: '生成', params: [
    { id: 'text', label: '文本内容', type: 'textarea', placeholder: '要转换的文本' },
  ]},
]

function ToolSelector({ value, onChange, dynamicTools = [] }: { value?: unknown; onChange: (v: unknown) => void; dynamicTools?: ToolOption[] }) {
  // 数据格式: [{ name: 'web_search', params: { query: '...' } }]
  const toolArray: { name: string; params?: Record<string, any> }[] = Array.isArray(value)
    ? value.map((t: any) => typeof t === 'string' ? { name: t, params: {} } : { name: t?.name || '', params: t?.params || {} }).filter((t: any) => t.name)
    : []
  const selectedNames = toolArray.map((t) => t.name)
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [expandedTool, setExpandedTool] = useState<string | null>(null)

  const toggle = (toolName: string) => {
    const exists = toolArray.find((t) => t.name === toolName)
    const next = exists
      ? toolArray.filter((t) => t.name !== toolName)
      : [...toolArray, { name: toolName, params: {} }]
    onChange(next)
  }

  const updateToolParams = (toolName: string, paramId: string, paramValue: any) => {
    const next = toolArray.map((t) => {
      if (t.name !== toolName) return t
      return { ...t, params: { ...t.params, [paramId]: paramValue } }
    })
    onChange(next)
  }

  const toolCatalog = [...AVAILABLE_TOOLS, ...dynamicTools]
  const filtered = search
    ? toolCatalog.filter((t) => t.label.toLowerCase().includes(search.toLowerCase()) || t.name.toLowerCase().includes(search.toLowerCase()))
    : toolCatalog

  const groups = new Map<string, ToolOption[]>()
  for (const tool of filtered) {
    const g = groups.get(tool.group) || []
    g.push(tool)
    groups.set(tool.group, g)
  }

  const selectedToolDefs = toolArray.map((t) => ({
    ...toolCatalog.find((d) => d.name === t.name)!,
    storedParams: t.params,
  })).filter((t) => t.name)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {/* 已选工具 + 配置面板 */}
      {selectedToolDefs.map((tool) => (
        <div key={tool.name} style={{ border: '1px solid #e2e8f0', borderRadius: 6, overflow: 'hidden' }}>
          {/* 工具 header */}
          <div
            style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '5px 8px', background: '#f8fafc', cursor: 'pointer' }}
            onClick={() => setExpandedTool(expandedTool === tool.name ? null : tool.name)}
          >
            <span style={{ fontSize: 13 }}>{tool.icon}</span>
            <span style={{ flex: 1, fontSize: 12, fontWeight: 500, color: '#1e293b' }}>{tool.label}</span>
            <span style={{ fontSize: 10, color: '#94a3b8' }}>{expandedTool === tool.name ? '收起' : '展开'}</span>
            <button type="button" onClick={(e) => { e.stopPropagation(); toggle(tool.name) }}
              style={{ background: 'none', border: 'none', color: '#ef4444', cursor: 'pointer', fontSize: 12, padding: 0 }}>×</button>
          </div>
          {/* 工具参数配置 */}
          {expandedTool === tool.name && tool.params && tool.params.length > 0 && (
            <div style={{ padding: '6px 8px', borderTop: '1px solid #e2e8f0', display: 'flex', flexDirection: 'column', gap: 4 }}>
              {tool.params.map((param: ToolParamDef) => (
                <div key={param.id} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <label style={{ fontSize: 10, color: '#64748b', fontWeight: 500 }}>{param.label}</label>
                  {param.type === 'dropdown' ? (
                    <select
                      value={tool.storedParams?.[param.id] ?? param.defaultValue ?? ''}
                      onChange={(e) => updateToolParams(tool.name, param.id, e.target.value)}
                      style={{ padding: '3px 6px', borderRadius: 4, border: '1px solid #e2e8f0', background: '#fff', color: '#1e293b', fontSize: 11, outline: 'none' }}
                    >
                      {param.options?.map((opt) => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
                    </select>
                  ) : param.type === 'textarea' ? (
                    <textarea
                      value={tool.storedParams?.[param.id] ?? ''}
                      onChange={(e) => updateToolParams(tool.name, param.id, e.target.value)}
                      placeholder={param.placeholder}
                      rows={2}
                      style={{ padding: '3px 6px', borderRadius: 4, border: '1px solid #e2e8f0', background: '#fff', color: '#1e293b', fontSize: 11, outline: 'none', resize: 'vertical', fontFamily: 'inherit' }}
                    />
                  ) : (
                    <input
                      type="text"
                      value={tool.storedParams?.[param.id] ?? ''}
                      onChange={(e) => updateToolParams(tool.name, param.id, e.target.value)}
                      placeholder={param.placeholder}
                      style={{ padding: '3px 6px', borderRadius: 4, border: '1px solid #e2e8f0', background: '#fff', color: '#1e293b', fontSize: 11, outline: 'none' }}
                    />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ))}

      {/* Combobox 触发器 */}
      <button type="button" onClick={() => setOpen(!open)}
        style={{ display: 'flex', alignItems: 'center', gap: 6, width: '100%', padding: '6px 8px', borderRadius: 6, border: '1px solid #e2e8f0', background: '#ffffff', color: '#64748b', fontSize: 12, cursor: 'pointer', textAlign: 'left' }}>
        <span style={{ flex: 1 }}>选择工具...</span>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" style={{ transform: open ? 'rotate(180deg)' : 'rotate(0deg)', transition: 'transform 0.15s' }}>
          <path d="M3 5L6 8L9 5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
      </button>

      {/* 下拉面板 */}
      {open && (
        <div style={{ border: '1px solid #e2e8f0', borderRadius: 6, background: '#ffffff', maxHeight: 240, overflow: 'hidden', display: 'flex', flexDirection: 'column', boxShadow: '0 4px 12px rgba(0,0,0,0.08)' }}>
          <div style={{ padding: '6px 8px', borderBottom: '1px solid #f1f5f9' }}>
            <input type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="搜索工具..." autoFocus
              style={{ width: '100%', padding: '4px 6px', borderRadius: 4, border: '1px solid #e2e8f0', background: '#f8fafc', color: '#1e293b', fontSize: 11, outline: 'none' }} />
          </div>
          <div style={{ overflowY: 'auto', flex: 1 }}>
            {Array.from(groups.entries()).map(([group, tools]) => (
              <div key={group}>
                <div style={{ fontSize: 10, color: '#94a3b8', padding: '6px 8px 2px', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>{group}</div>
                {tools.map((tool) => {
                  const active = selectedNames.includes(tool.name)
                  return (
                    <button key={tool.name} type="button" onClick={() => toggle(tool.name)}
                      style={{ display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '5px 8px', background: active ? '#eff6ff' : 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left', color: '#1e293b', fontSize: 12 }}>
                      <span style={{ fontSize: 13, width: 20, textAlign: 'center', flexShrink: 0 }}>{tool.icon}</span>
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontWeight: 500 }}>{tool.label}</div>
                        <div style={{ fontSize: 10, color: '#94a3b8', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{tool.desc}</div>
                      </div>
                      {tool.approval && <span style={{ color: '#b45309', fontSize: 10 }}>需审批</span>}
                      {active && <span style={{ color: '#2563eb', fontSize: 12 }}>✓</span>}
                    </button>
                  )
                })}
              </div>
            ))}
            {filtered.length === 0 && <div style={{ padding: '12px 8px', color: '#94a3b8', fontSize: 11, textAlign: 'center' }}>无匹配工具</div>}
          </div>
        </div>
      )}
    </div>
  )
}

/**
 * 多角色消息数组编辑器（对齐 Sim messages-input）。
 */
function MessagesInput({ value, onChange }: { value?: unknown; onChange: (v: unknown) => void }) {
  const messages: { role: string; content: string }[] = Array.isArray(value) && value.length > 0
    ? value as any[]
    : [{ role: 'user', content: '' }]

  const updateMessage = (index: number, field: 'role' | 'content', val: string) => {
    const next = messages.map((m, i) => i === index ? { ...m, [field]: val } : m)
    onChange(next)
  }
  const addMessage = (afterIndex: number) => {
    const next = [...messages]
    next.splice(afterIndex + 1, 0, { role: 'assistant', content: '' })
    onChange(next)
  }
  const removeMessage = (index: number) => {
    if (messages.length <= 1) return
    onChange(messages.filter((_, i) => i !== index))
  }
  const moveMessage = (index: number, dir: -1 | 1) => {
    const target = index + dir
    if (target < 0 || target >= messages.length) return
    const next = [...messages]
    ;[next[index], next[target]] = [next[target], next[index]]
    onChange(next)
  }

  const roleColors: Record<string, { bg: string; text: string; border: string }> = {
    system: { bg: '#f0fdf4', text: '#16a34a', border: '#bbf7d0' },
    user: { bg: '#eff6ff', text: '#2563eb', border: '#bfdbfe' },
    assistant: { bg: '#faf5ff', text: '#9333ea', border: '#e9d5ff' },
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {messages.map((msg, idx) => {
        const rc = roleColors[msg.role] || roleColors.user
        return (
          <div key={idx} style={{ border: `1px solid ${rc.border}`, borderRadius: 6, overflow: 'hidden' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '4px 8px', background: rc.bg }}>
              <select value={msg.role} onChange={(e) => updateMessage(idx, 'role', e.target.value)}
                style={{ border: 'none', background: 'transparent', color: rc.text, fontWeight: 600, fontSize: 11, outline: 'none', cursor: 'pointer' }}>
                <option value="system">System</option>
                <option value="user">User</option>
                <option value="assistant">Assistant</option>
              </select>
              <div style={{ display: 'flex', gap: 2 }}>
                <button type="button" onClick={() => moveMessage(idx, -1)} disabled={idx === 0}
                  style={{ background: 'none', border: 'none', cursor: idx === 0 ? 'default' : 'pointer', color: idx === 0 ? '#d1d5db' : '#6b7280', fontSize: 12, padding: '0 2px' }}>↑</button>
                <button type="button" onClick={() => moveMessage(idx, 1)} disabled={idx === messages.length - 1}
                  style={{ background: 'none', border: 'none', cursor: idx === messages.length - 1 ? 'default' : 'pointer', color: idx === messages.length - 1 ? '#d1d5db' : '#6b7280', fontSize: 12, padding: '0 2px' }}>↓</button>
                <button type="button" onClick={() => addMessage(idx)}
                  style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#6b7280', fontSize: 12, padding: '0 2px' }}>+</button>
                {messages.length > 1 && (
                  <button type="button" onClick={() => removeMessage(idx)}
                    style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#ef4444', fontSize: 12, padding: '0 2px' }}>×</button>
                )}
              </div>
            </div>
            <textarea value={msg.content} onChange={(e) => updateMessage(idx, 'content', e.target.value)}
              placeholder={msg.role === 'system' ? '定义 Agent 的角色和行为准则...' : msg.role === 'user' ? '用户消息模板，支持 {{变量}}...' : '助手回复模板...'}
              rows={3}
              style={{ width: '100%', padding: '6px 8px', border: 'none', borderTop: `1px solid ${rc.border}`, background: '#fff', color: '#1e293b', fontSize: 12, resize: 'vertical', minHeight: 60, outline: 'none', fontFamily: 'inherit' }} />
          </div>
        )
      })}
    </div>
  )
}

/**
 * 技能选择器（对齐 Sim skill-input）。
 */
function SkillSelector({ value, onChange }: { value?: unknown; onChange: (v: unknown) => void }) {
  const selected: { skillId: string; name: string }[] = Array.isArray(value) ? value.filter(Boolean) : []
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [skills, setSkills] = useState<{ id: string; name: string; description: string }[]>([])

  useEffect(() => {
    apiGet<{ skills?: { id: string; name: string; description: string }[] } | { id: string; name: string; description: string }[]>('/agent_registry/skills')
      .then((data) => {
        if (Array.isArray(data)) setSkills(data)
        else if (Array.isArray(data.skills)) setSkills(data.skills)
      })
      .catch(() => {})
  }, [])

  const toggle = (skill: { id?: string; skillId?: string; name: string }) => {
    const skillId = skill.skillId || skill.id || ''
    const exists = selected.find((s) => s.skillId === skillId)
    const next = exists ? selected.filter((s) => s.skillId !== skillId) : [...selected, { skillId, name: skill.name }]
    onChange(next)
  }

  const filtered = search ? skills.filter((s) => s.name.toLowerCase().includes(search.toLowerCase())) : skills

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {selected.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {selected.map((s) => (
            <div key={s.skillId} style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '5px 8px', borderRadius: 6, border: '1px solid #e9d5ff', background: '#faf5ff' }}>
              <span style={{ fontSize: 13 }}>⚡</span>
              <span style={{ flex: 1, fontSize: 12, color: '#1e293b', fontWeight: 500 }}>{s.name}</span>
              <button type="button" onClick={() => toggle(s)} style={{ background: 'none', border: 'none', color: '#ef4444', cursor: 'pointer', fontSize: 12, padding: 0 }}>×</button>
            </div>
          ))}
        </div>
      )}
      <button type="button" onClick={() => setOpen(!open)}
        style={{ display: 'flex', alignItems: 'center', gap: 6, width: '100%', padding: '6px 8px', borderRadius: 6, border: '1px solid #e2e8f0', background: '#fff', color: '#64748b', fontSize: 12, cursor: 'pointer', textAlign: 'left' }}>
        <span style={{ flex: 1 }}>添加技能...</span>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" style={{ transform: open ? 'rotate(180deg)' : 'rotate(0deg)', transition: 'transform 0.15s' }}>
          <path d="M3 5L6 8L9 5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
      </button>
      {open && (
        <div style={{ border: '1px solid #e2e8f0', borderRadius: 6, background: '#fff', maxHeight: 200, overflow: 'hidden', display: 'flex', flexDirection: 'column', boxShadow: '0 4px 12px rgba(0,0,0,0.08)' }}>
          <div style={{ padding: '6px 8px', borderBottom: '1px solid #f1f5f9' }}>
            <input type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="搜索技能..."
              autoFocus style={{ width: '100%', padding: '4px 6px', borderRadius: 4, border: '1px solid #e2e8f0', background: '#f8fafc', color: '#1e293b', fontSize: 11, outline: 'none' }} />
          </div>
          <div style={{ overflowY: 'auto', flex: 1 }}>
            {filtered.map((skill) => {
              const active = selected.some((s) => s.skillId === skill.id)
              return (
                <button key={skill.id} type="button" onClick={() => toggle(skill)}
                  style={{ display: 'flex', alignItems: 'center', gap: 8, width: '100%', padding: '6px 8px', background: active ? '#faf5ff' : 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left', color: '#1e293b', fontSize: 12 }}>
                  <span style={{ fontSize: 13 }}>⚡</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ fontWeight: 500 }}>{skill.name}</div>
                    {skill.description && <div style={{ fontSize: 10, color: '#94a3b8', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{skill.description}</div>}
                  </div>
                  {active && <span style={{ color: '#9333ea', fontSize: 12 }}>✓</span>}
                </button>
              )
            })}
            {filtered.length === 0 && <div style={{ padding: '12px 8px', color: '#94a3b8', fontSize: 11, textAlign: 'center' }}>无可用技能</div>}
          </div>
        </div>
      )}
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
        const data = await apiGet<{ items?: { id: string; name: string }[] }>('/knowledge-bases?page_size=100')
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
      <option value="" disabled>{loading ? '加载中...' : '请选择知识库'}</option>
      {options.map((kb) => (
        <option key={kb.id} value={kb.id}>
          {kb.name}
        </option>
      ))}
    </select>
  )
}

function AgentDefinitionSelector({ value, onChange, error }: { value: string; onChange: (v: string) => void; error?: string }) {
  const [options, setOptions] = useState<Array<{ value: string; label: string; group: string }>>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    Promise.all([listBuiltinSubAgents(), listWorkspaceAgents()])
      .then(([builtin, workspace]) => {
        if (cancelled) return
        const systemAllowed = new Set(['knowledge', 'research', 'file', 'data'])
        setOptions([
          ...builtin
            .filter((agent) => systemAllowed.has(agent.id))
            .map((agent) => ({ value: `system:${agent.id}`, label: agent.displayName, group: '系统智能体' })),
          ...workspace
            .filter((agent) => agent.status === 'published')
            .map((agent) => ({ value: `workspace:${agent.id}:${agent.revision}`, label: `${agent.name} · 修订 ${agent.revision}`, group: '用户智能体' })),
        ])
      })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [])

  const groups = ['系统智能体', '用户智能体']
  return (
    <select disabled={loading} onChange={(event) => onChange(event.target.value)} style={error ? { borderColor: '#ef4444' } : undefined} value={value || 'inline'}>
      <option value="inline">节点内临时智能体</option>
      {groups.map((group) => (
        <optgroup key={group} label={group}>
          {options.filter((item) => item.group === group).map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </optgroup>
      ))}
    </select>
  )
}

function renderField(
  subBlock: SubBlockConfig,
  value: unknown,
  onChange: (value: unknown) => void,
  error?: string,
  modelOptions: ModelCatalogSelectOption[] = [],
  modelCatalogError = '',
  dynamicTools: ToolOption[] = [],
  dynamicToolsError = '',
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

  if (subBlock.type === 'agent-selector') {
    return <AgentDefinitionSelector value={stringValue(value)} onChange={onChange} error={error} />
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
      <ModelCatalogSelect
        allowClear
        ariaLabel={subBlock.title || '选择模型'}
        emptyLabel={modelCatalogError ? '模型配置读取失败，使用全局默认' : '使用全局默认模型'}
        onChange={(model) => onChange(model.id)}
        onClear={() => onChange('')}
        options={modelOptions}
        value={stringValue(value)}
      />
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

  if (subBlock.type === 'iteration-config') {
    return <IterationConfigEditor value={value} onChange={onChange} />
  }

  if (subBlock.type === 'loop-config') {
    return <LoopConfigEditor value={value} onChange={onChange} />
  }

  if (subBlock.type === 'response-format') {
    return <KeyValueEditor value={toObject(value)} onChange={onChange} />
  }

  if (subBlock.type === 'input-format') {
    return <VariablesEditor value={toVariables(value)} onChange={onChange} />
  }

  if (subBlock.type === 'condition-builder') {
    return <ConditionBuilderEditor value={toIfElseConfig(value)} onChange={onChange} />
  }

  if (subBlock.type === 'tool-selector') {
    return <ToolSelector value={value} onChange={onChange} dynamicTools={dynamicTools} />
  }

  if (subBlock.type === 'integration-tool') {
    return <IntegrationToolSelector value={stringValue(value)} onChange={(next) => onChange(next)} dynamicTools={dynamicTools} dynamicToolsError={dynamicToolsError} error={error} />
  }

  if (subBlock.type === 'tool-input') {
    return <ToolSelector value={value} onChange={onChange} dynamicTools={dynamicTools} />
  }

  if (subBlock.type === 'messages-input') {
    return <MessagesInput value={value} onChange={onChange} />
  }

  if (subBlock.type === 'skill-selector') {
    return <SkillSelector value={value} onChange={onChange} />
  }

  if (subBlock.type === 'tool-array') {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <small style={{ color: '#94a3b8', fontSize: 11 }}>
          JSON 数组格式，每项包含 name 和可选 params。例如：[&#123;"name":"search"&#125;, &#123;"name":"http_request","params":&#123;"method":"GET"&#125;&#125;]
        </small>
        <VarInput
          onChange={onChange}
          placeholder={subBlock.placeholder || '[{"name": "tool_name"}]'}
          type="textarea"
          value={typeof value === 'string' ? value : JSON.stringify(value ?? [], null, 2)}
          rows={4}
        />
      </div>
    )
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

function IntegrationToolSelector({
  value,
  onChange,
  dynamicTools,
  dynamicToolsError,
  error,
}: {
  value: string
  onChange: (value: string) => void
  dynamicTools: ToolOption[]
  dynamicToolsError: string
  error?: string
}) {
  const selected = dynamicTools.find((tool) => tool.name === value)
  const properties = selected?.inputSchema?.properties || {}
  const required = selected?.inputSchema?.required || []
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
    <select onChange={(event) => onChange(event.target.value)} style={error ? { borderColor: '#ef4444' } : undefined} value={value || ''}>
      <option value="" disabled>
        {dynamicToolsError
          ? `${dynamicToolsError}，请刷新页面或检查登录状态`
          : dynamicTools.length
            ? '选择已授权的插件动作'
            : '暂无可用插件动作，请先在集成中心完成连接并启用动作'}
      </option>
      {dynamicTools.map((tool) => <option key={tool.name} value={tool.name}>{tool.label}{tool.approval ? ' · 运行前审批' : ''}</option>)}
    </select>
    {selected && required.length > 0 ? (
      <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 7, color: '#64748b', fontSize: 11, lineHeight: 1.6, padding: '7px 9px' }}>
        <strong style={{ color: '#334155' }}>配置动作参数</strong>
        <div>必填：{required.map((key) => properties[key]?.title || key).join('、')}</div>
        <div>请在下方“动作参数”中填写固定资源或映射上游节点输出。</div>
      </div>
    ) : null}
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
  rows = 3,
}: {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  type?: 'text' | 'textarea'
  rows?: number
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
            rows={rows}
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
