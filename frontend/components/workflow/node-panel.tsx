'use client'

/**
 * 节点配置面板。
 * 参考 Sim/Dify 的 schema-driven 思路：节点只声明 subBlocks，面板按字段类型渲染表单。
 */

import { Bug, Play, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { getBlock } from '@/blocks/registry'
import { ConfigField, EmptyState, InfoRow } from '@/features/workflows/components/node-panel-fields'
import { useIntegrationTools, useLlmModels } from '@/features/workflows/hooks/use-node-panel-api'
import type { DataBinding } from '@/features/workflows/model/node-panel'
import { formatDuration, formatJson, getIterationTraces, getOutputNumber, getUpstreamNodeIds, hasMeaningfulValue, validateSubBlock } from '@/features/workflows/utils/node-panel-utils'
import type { WorkflowRun } from '@/lib/workflows'
import { useWorkflowStore } from '@/stores/workflow'
import { getNodeControlOutputPorts, getNodeDataOutputPorts } from './dynamic-outputs'
import { NodeNextStep } from './node-next-step'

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
  const { llmModelOptions, modelCatalogError } = useLlmModels()
  const { dynamicTools, dynamicToolsError } = useIntegrationTools()
  const [approvalSubmitting, setApprovalSubmitting] = useState(false)
  const [panelTab, setPanelTab] = useState<'settings' | 'last-run'>('settings')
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
