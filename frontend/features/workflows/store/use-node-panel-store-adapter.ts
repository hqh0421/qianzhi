import type { Edge, Node } from 'reactflow'
import { useWorkflowStore } from '@/stores/workflow'

type NodePanelStoreSource = {
  nodes: Node[]
  edges: Edge[]
  selectedNodeId: string | null
  updateNodeData: (
    id: string,
    data: Record<string, unknown> | ((previous: Record<string, unknown>) => Record<string, unknown>),
  ) => void
}

const selectNodes = (state: NodePanelStoreSource) => state.nodes
const selectEdges = (state: NodePanelStoreSource) => state.edges
const selectSelectedNodeId = (state: NodePanelStoreSource) => state.selectedNodeId
const selectUpdateNodeData = (state: NodePanelStoreSource) => state.updateNodeData

export function useNodePanelStoreAdapter() {
  const nodes = useWorkflowStore(selectNodes)
  const edges = useWorkflowStore(selectEdges)
  const selectedNodeId = useWorkflowStore(selectSelectedNodeId)
  const updateNodeData = useWorkflowStore(selectUpdateNodeData)

  return { edges, nodes, selectedNodeId, updateNodeData }
}
