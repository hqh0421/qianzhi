import type { Node } from 'reactflow'
import { useWorkflowStore } from '@/stores/workflow'

type FloatingPaletteStoreSource = {
  nodes: Node[]
  addBlock: (type: string, position: { x: number; y: number }) => void
  addToolBlock: (
    toolName: string,
    toolTitle: string,
    position: { x: number; y: number },
  ) => void
}

const selectNodes = (state: FloatingPaletteStoreSource) => state.nodes
const selectAddBlock = (state: FloatingPaletteStoreSource) => state.addBlock
const selectAddToolBlock = (state: FloatingPaletteStoreSource) => state.addToolBlock

export function useFloatingPaletteStoreAdapter() {
  const nodes = useWorkflowStore(selectNodes)
  const addBlock = useWorkflowStore(selectAddBlock)
  const addToolBlock = useWorkflowStore(selectAddToolBlock)

  return { addBlock, addToolBlock, nodes }
}
