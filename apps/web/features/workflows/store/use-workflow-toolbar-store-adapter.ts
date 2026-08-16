import type { ReactFlowInstance } from 'reactflow'
import type { CanvasMode } from '@/stores/canvas'
import { useCanvasStore } from '@/stores/canvas'
import { useUndoRedoStore } from '@/stores/undo-redo'

type WorkflowToolbarCanvasSource = {
  isFullscreen: boolean
  mode: CanvasMode
  reactFlowInstance: ReactFlowInstance | null
  setMode: (mode: CanvasMode) => void
  toggleFullscreen: () => void
}

type WorkflowToolbarHistorySource = {
  redoStack: unknown[]
  undoStack: unknown[]
}

export const selectWorkflowToolbarMode = (state: WorkflowToolbarCanvasSource) => state.mode
export const selectWorkflowToolbarSetMode = (state: WorkflowToolbarCanvasSource) => state.setMode
export const selectWorkflowToolbarFullscreen = (state: WorkflowToolbarCanvasSource) => state.isFullscreen
export const selectWorkflowToolbarToggleFullscreen = (state: WorkflowToolbarCanvasSource) => state.toggleFullscreen
export const selectWorkflowToolbarCanUndo = (state: WorkflowToolbarHistorySource) => state.undoStack.length > 0
export const selectWorkflowToolbarCanRedo = (state: WorkflowToolbarHistorySource) => state.redoStack.length > 0

export function getWorkflowToolbarCanvasInstance() {
  return useCanvasStore.getState().reactFlowInstance
}

export function useWorkflowToolbarStoreAdapter() {
  const mode = useCanvasStore(selectWorkflowToolbarMode)
  const setMode = useCanvasStore(selectWorkflowToolbarSetMode)
  const isFullscreen = useCanvasStore(selectWorkflowToolbarFullscreen)
  const toggleFullscreen = useCanvasStore(selectWorkflowToolbarToggleFullscreen)
  const canUndo = useUndoRedoStore(selectWorkflowToolbarCanUndo)
  const canRedo = useUndoRedoStore(selectWorkflowToolbarCanRedo)

  return { canRedo, canUndo, isFullscreen, mode, setMode, toggleFullscreen }
}
