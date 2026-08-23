import { useEffect, useRef, useState } from 'react'
import type { BlockConfig } from '@/blocks/types'
import { getBlock } from '@/blocks/registry'
import type { DataBinding } from '@/features/workflows/model/node-panel'
import { getUpstreamNodeIds } from '@/features/workflows/utils/node-panel-utils'
import type { WorkflowRun } from '@/lib/workflows'
import { useNodePanelStoreAdapter } from '@/features/workflows/store/use-node-panel-store-adapter'
import { getNodeControlOutputPorts, type WorkflowOutputPort } from '@/components/workflow/dynamic-outputs'

export function useNodePanelController({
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
} = {}) {
  const { nodes, edges, selectedNodeId, updateNodeData } = useNodePanelStoreAdapter()
  const [approvalSubmitting, setApprovalSubmitting] = useState(false)
  const [panelTab, setPanelTab] = useState<'settings' | 'last-run'>('settings')
  const [draftSubBlockValues, setDraftSubBlockValues] = useState<Record<string, unknown>>({})

  useEffect(() => {
    setPanelTab('settings')
  }, [selectedNodeId])

  useEffect(() => {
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
  const config: BlockConfig | undefined = blockType ? getBlock(blockType) : undefined
  const outputPorts: WorkflowOutputPort[] = config ? getNodeControlOutputPorts(blockType, subBlockValues) : []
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

  const handleChange = (subBlockId: string, value: unknown | ((prev: unknown) => unknown)) => {
    if (typeof value === 'function') {
      const updater = value as (prev: unknown) => unknown
      setDraftSubBlockValues((prev) => ({
        ...prev,
        [subBlockId]: updater(prev[subBlockId]),
      }))
      updateNodeData(node!.id, (data: any) => ({
        ...data,
        subBlockValues: { ...data.subBlockValues, [subBlockId]: updater(data.subBlockValues[subBlockId]) },
      }))
    } else {
      setDraftSubBlockValues((prev) => ({
        ...prev,
        [subBlockId]: value,
      }))
      updateNodeData(node!.id, (data: any) => ({
        ...data,
        subBlockValues: { ...data.subBlockValues, [subBlockId]: value },
      }))
    }
  }

  const handleRename = (value: string) => {
    updateNodeData(node!.id, { name: value })
  }

  const updateDataBindings = (nextBindings: DataBinding[]) => {
    updateNodeData(node!.id, { dataBindings: nextBindings })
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

  const handleToggleEnabled = (enabled: boolean) => {
    updateNodeData(node!.id, { enabled })
  }

  const handleApproval = async (decision: 'approve' | 'reject') => {
    if (!onResolveWorkflowApproval) return
    setApprovalSubmitting(true)
    try { await onResolveWorkflowApproval(decision) } finally { setApprovalSubmitting(false) }
  }

  return {
    // State
    approvalSubmitting,
    panelTab,
    setPanelTab,
    draftSubBlockValues,

    // External props pass-through
    lastRun,
    lastStep,
    onRunSelectedNode,
    isRunningNode,
    hasApprovalHandler: !!onResolveWorkflowApproval,

    // Derived
    selectedNodeId,
    node,
    blockType,
    name,
    subBlockValues,
    color,
    config,
    outputPorts,
    dataBindings,
    bindingSourceNodes,

    // Actions
    handleChange,
    handleRename,
    updateDataBinding,
    addDataBinding,
    updateDataBindings,
    handleToggleEnabled,
    handleApproval,
  }
}
