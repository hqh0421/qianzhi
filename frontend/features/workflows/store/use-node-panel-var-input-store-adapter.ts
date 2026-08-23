import type { Node } from 'reactflow'
import { useWorkflowStore } from '@/stores/workflow'

type NodePanelVarInputStoreSource = {
  nodes: Node[]
}

const selectNodes = (state: NodePanelVarInputStoreSource) => state.nodes

export function useNodePanelVarInputStoreAdapter() {
  return useWorkflowStore(selectNodes)
}
