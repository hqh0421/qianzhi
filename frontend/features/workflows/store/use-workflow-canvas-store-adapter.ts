import type { ReactFlowInstance } from 'reactflow'
import type { CanvasMode } from '@/stores/canvas'
import { useCanvasStore } from '@/stores/canvas'

type WorkflowCanvasStoreSource = {
  mode: CanvasMode
  reactFlowInstance: ReactFlowInstance | null
  setMode: (mode: CanvasMode) => void
  setReactFlowInstance: (instance: ReactFlowInstance | null) => void
}

export const selectWorkflowCanvasMode = (state: WorkflowCanvasStoreSource) => state.mode
export const selectWorkflowCanvasSetMode = (state: WorkflowCanvasStoreSource) => state.setMode
export const selectWorkflowCanvasSetReactFlowInstance = (state: WorkflowCanvasStoreSource) => state.setReactFlowInstance

export function getWorkflowCanvasInstance() {
  return useCanvasStore.getState().reactFlowInstance
}

export function useWorkflowCanvasStoreAdapter() {
  const mode = useCanvasStore(selectWorkflowCanvasMode)
  const setMode = useCanvasStore(selectWorkflowCanvasSetMode)
  const setReactFlowInstance = useCanvasStore(selectWorkflowCanvasSetReactFlowInstance)

  return { mode, setMode, setReactFlowInstance }
}
