import { useUndoRedoStore } from '@/stores/undo-redo'

type WorkflowHistoryStoreSource = {
  redoStack: unknown[]
  undoStack: unknown[]
}

export const selectWorkflowCanUndo = (state: WorkflowHistoryStoreSource) => state.undoStack.length > 0
export const selectWorkflowCanRedo = (state: WorkflowHistoryStoreSource) => state.redoStack.length > 0

export function useWorkflowHistoryAvailability() {
  const canUndo = useUndoRedoStore(selectWorkflowCanUndo)
  const canRedo = useUndoRedoStore(selectWorkflowCanRedo)

  return { canRedo, canUndo }
}
