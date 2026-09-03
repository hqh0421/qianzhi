'use client'

/**
 * 节点配置面板。
 * 参考 Sim/Dify 的 schema-driven 思路：节点只声明 subBlocks，面板按字段类型渲染表单。
 */

import { Bug, Play, Plus, Trash2 } from 'lucide-react'
import { getBlock } from '@/blocks/registry'
import { ConfigField, EmptyState, InfoRow } from '@/features/workflows/components/node-panel-fields'
import { useIntegrationTools, useLlmModels } from '@/features/workflows/hooks/use-node-panel-api'
import { useNodePanelController } from '@/features/workflows/hooks/use-node-panel-controller'
import { formatDuration, formatJson, getIterationTraces, getOutputNumber, hasMeaningfulValue, validateSubBlock } from '@/features/workflows/utils/node-panel-utils'
import type { WorkflowRun } from '@/lib/workflows'
import { getNodeDataOutputPorts } from '@/components/workflow/dynamic-outputs'
import { NodeNextStep } from '@/components/workflow/node-next-step'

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
  const ctrl = useNodePanelController({ lastRun, lastStep, onResolveWorkflowApproval, onRunSelectedNode, isRunningNode })
  const { llmModelOptions, modelCatalogError } = useLlmModels()
  const { dynamicTools, dynamicToolsError } = useIntegrationTools()

  if (!ctrl.selectedNodeId || !ctrl.node || !ctrl.config) {
    return <EmptyState />
  }

  return (
    <div className="nodePanel">
      <div className="nodePanelHeader">
        <span style={{ background: ctrl.color }} />
        <div>
          <input
            aria-label="节点名称"
            className="nodeTitleInput"
            onChange={(event) => ctrl.handleRename(event.target.value)}
            value={ctrl.name}
          />
          <small>{ctrl.config.description}</small>
        </div>
        <label className="nodeEnableToggle">
          <input
            checked={(ctrl.node.data as { enabled?: boolean }).enabled !== false}
            onChange={(event) => ctrl.handleToggleEnabled(event.target.checked)}
            type="checkbox"
          />
          启用
        </label>
      </div>

      <div className="nodePanelRunActions">
        <button className="nodeActionButton" disabled={ctrl.isRunningNode} onClick={() => ctrl.onRunSelectedNode?.('debug')} type="button">
          <Bug size={14} /> 调试当前节点
        </button>
        <button className="nodeActionButton primary" disabled={ctrl.isRunningNode} onClick={() => ctrl.onRunSelectedNode?.('run')} type="button">
          <Play size={14} /> 执行当前节点
        </button>
      </div>

      <div className="nodePanelTabs">
        <button className={ctrl.panelTab === 'settings' ? 'active' : ''} onClick={() => ctrl.setPanelTab('settings')} type="button">
          设置
        </button>
        <button className={ctrl.panelTab === 'last-run' ? 'active' : ''} onClick={() => ctrl.setPanelTab('last-run')} type="button">
          上次运行
        </button>
      </div>

      {ctrl.panelTab === 'settings' ? (
        <>
          <div className="nodePanelSection">
            <h3>基础信息</h3>
            <InfoRow label="类型" value={ctrl.config.name} />
            <InfoRow label="优先级" value={ctrl.config.priority} />
            <InfoRow label="节点 ID" value={ctrl.node.id} />
          </div>

          {ctrl.config.triggers?.enabled && (
            <div className="nodePanelSection">
              <h3>触发器</h3>
              <div className="nodeForm">
                <InfoRow label="模式" value={ctrl.config.triggers.available.join(' / ')} />
                <small style={{ color: '#94a3b8', fontSize: 12 }}>
                  支持 {ctrl.config.triggers.available.map((t) => {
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
              {ctrl.config.subBlocks.map((subBlock) => {
                const rawValue = ctrl.draftSubBlockValues[subBlock.id] ?? ctrl.subBlockValues[subBlock.id] ?? subBlock.value ?? ''
                const error = validateSubBlock(subBlock, rawValue)
                return (
                  <ConfigField
                    key={subBlock.id}
                    subBlock={subBlock}
                    value={rawValue}
                    onChange={(value) => ctrl.handleChange(subBlock.id, value)}
                    allValues={ctrl.draftSubBlockValues}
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
              <button className="nodeDataBindingAdd" disabled={!ctrl.bindingSourceNodes.length} onClick={ctrl.addDataBinding} type="button">
                <Plus size={14} /> 添加映射
              </button>
            </div>
            {ctrl.dataBindings.length ? (
              <div className="nodeDataBindingList">
                {ctrl.dataBindings.map((binding, index) => {
                  const sourceNode = ctrl.bindingSourceNodes.find((item) => item.id === binding.sourceNodeId)
                  const sourceData = (sourceNode?.data ?? {}) as { blockType?: string, subBlockValues?: Record<string, unknown> }
                  const sourceConfig = sourceData.blockType ? getBlock(sourceData.blockType) : null
                  const sourceOutputs = sourceConfig
                    ? getNodeDataOutputPorts(sourceData.blockType || '')
                    : []
                  return (
                    <div className="nodeDataBindingRow" key={`${binding.sourceNodeId}-${binding.targetField}-${index}`}>
                      <select
                        aria-label="来源节点"
                        onChange={(event) => ctrl.updateDataBinding(index, { sourceNodeId: event.target.value, sourceOutput: 'output' })}
                        value={binding.sourceNodeId}
                      >
                        <option value="">选择来源节点</option>
                        {ctrl.bindingSourceNodes.map((item) => (
                          <option key={item.id} value={item.id}>{String((item.data as { name?: string }).name || item.id)}</option>
                        ))}
                      </select>
                      <select
                        aria-label="来源输出"
                        disabled={!binding.sourceNodeId}
                        onChange={(event) => ctrl.updateDataBinding(index, { sourceOutput: event.target.value })}
                        value={binding.sourceOutput || 'output'}
                      >
                        <option value="output">默认输出</option>
                        {sourceOutputs.filter((output) => output.id !== 'output').map((output) => (
                          <option key={output.id} value={output.id}>{output.title}</option>
                        ))}
                      </select>
                      <input
                        aria-label="目标配置字段"
                        onChange={(event) => ctrl.updateDataBinding(index, { targetField: event.target.value })}
                        placeholder="目标字段，如 body.customer.email"
                        value={binding.targetField}
                      />
                      <button aria-label="删除映射" className="nodeDataBindingDelete" onClick={() => ctrl.updateDataBindings(ctrl.dataBindings.filter((_, bindingIndex) => bindingIndex !== index))} type="button">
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
              {ctrl.outputPorts.length ? (
                ctrl.outputPorts.map((output) => (
                  <NodeNextStep
                    key={output.id}
                    nodeId={ctrl.node!.id}
                    blockType={ctrl.blockType}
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
          {ctrl.lastRun?.status === 'waiting_approval' && ctrl.lastRun.approvalRequest?.nodeId === ctrl.node.id ? (
            <div className="nodeApprovalCard">
              <strong>运行前审批</strong>
              <p>{ctrl.lastRun.approvalRequest.title}</p>
              <small>{ctrl.lastRun.approvalRequest.description || '该动作需要批准后才会执行。'}</small>
              {ctrl.lastRun.approvalRequest.arguments ? <pre>{formatJson(ctrl.lastRun.approvalRequest.arguments)}</pre> : null}
              <div className="nodeApprovalActions">
                <button disabled={ctrl.approvalSubmitting || !ctrl.hasApprovalHandler} onClick={() => ctrl.handleApproval('approve')} type="button">批准并继续</button>
                <button disabled={ctrl.approvalSubmitting || !ctrl.hasApprovalHandler} onClick={() => ctrl.handleApproval('reject')} type="button">拒绝</button>
              </div>
            </div>
          ) : null}
          {ctrl.lastStep ? (
            <div className="nodeLastRunView">
              <div className={`nodeLastRunStatus ${ctrl.lastStep.status}`}>
                <InfoRow label="状态" value={String(ctrl.lastStep.status).toUpperCase()} />
                <InfoRow label="运行时间" value={formatDuration(ctrl.lastStep.durationMs)} />
                <InfoRow label="总 TOKEN 数" value={String(ctrl.lastStep.tokens ?? getOutputNumber(ctrl.lastStep.outputs, 'tokens') ?? 0)} />
              </div>
              {hasMeaningfulValue(ctrl.lastStep.inputs) ? (
                <div className="nodeLastRunBlock">
                  <span>输入</span>
                  <pre>{formatJson(ctrl.lastStep.inputs)}</pre>
                </div>
              ) : null}
              <div className="nodeLastRunBlock">
                <span>输出</span>
                <pre>{formatJson(ctrl.lastStep.output || (ctrl.lastStep.outputs as any)?.output || ctrl.lastStep.outputs)}</pre>
              </div>
              {getIterationTraces(ctrl.lastStep.outputs).length ? (
                <div className="nodeLastRunBlock">
                  <span>迭代明细</span>
                  <details>
                    <summary>{`查看 ${getIterationTraces(ctrl.lastStep.outputs).length} 个元素的子步骤`}</summary>
                    {getIterationTraces(ctrl.lastStep.outputs).map((trace, index) => (
                      <pre key={`${String(trace.index ?? index)}-${trace.status ?? 'unknown'}`}>
                        {formatJson(trace)}
                      </pre>
                    ))}
                  </details>
                </div>
              ) : null}
              <div className="nodeLastRunMeta">
                <InfoRow label="开始时间" value={ctrl.lastStep.startedAt || ctrl.lastRun?.createdAt || 'N/A'} />
                <InfoRow label="模型" value={ctrl.lastRun?.model || 'N/A'} />
                <InfoRow label="运行 ID" value={ctrl.lastRun?.id || 'N/A'} />
              </div>
              {ctrl.lastStep.error ? (
                <div className="nodeLastRunBlock error">
                  <span>错误</span>
                  <pre>{ctrl.lastStep.error}</pre>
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
