import type { Edge, Node, ReactFlowInstance } from 'reactflow'
import type { CanvasMode } from '@/stores/canvas'
import { useCanvasStore } from '@/stores/canvas'
import { useUndoRedoStore } from '@/stores/undo-redo'
import { useWorkflowStore } from '@/stores/workflow'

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

type WorkflowToolbarEditorSource = {
  nodes: Node[]
  edges: Edge[]
  setNodes: (nodes: Node[]) => void
  addBlock: (type: string, position: { x: number; y: number }) => void
  undo: () => void
  redo: () => void
}

export const selectWorkflowToolbarMode = (state: WorkflowToolbarCanvasSource) => state.mode
export const selectWorkflowToolbarSetMode = (state: WorkflowToolbarCanvasSource) => state.setMode
export const selectWorkflowToolbarFullscreen = (state: WorkflowToolbarCanvasSource) => state.isFullscreen
export const selectWorkflowToolbarToggleFullscreen = (state: WorkflowToolbarCanvasSource) => state.toggleFullscreen
export const selectWorkflowToolbarCanUndo = (state: WorkflowToolbarHistorySource) => state.undoStack.length > 0
export const selectWorkflowToolbarCanRedo = (state: WorkflowToolbarHistorySource) => state.redoStack.length > 0
export const selectWorkflowToolbarUndo = (state: WorkflowToolbarEditorSource) => state.undo
export const selectWorkflowToolbarRedo = (state: WorkflowToolbarEditorSource) => state.redo


export function getWorkflowToolbarCanvasInstance() {
  return useCanvasStore.getState().reactFlowInstance
}

export function getWorkflowToolbarEditorState() {
  const { addBlock, edges, nodes, setNodes } = useWorkflowStore.getState() as WorkflowToolbarEditorSource
  return { addBlock, edges, nodes, setNodes }
}

export function useWorkflowToolbarStoreAdapter() {
  const mode = useCanvasStore(selectWorkflowToolbarMode)
  const setMode = useCanvasStore(selectWorkflowToolbarSetMode)
  const isFullscreen = useCanvasStore(selectWorkflowToolbarFullscreen)
  const toggleFullscreen = useCanvasStore(selectWorkflowToolbarToggleFullscreen)
  const canUndo = useUndoRedoStore(selectWorkflowToolbarCanUndo)
  const canRedo = useUndoRedoStore(selectWorkflowToolbarCanRedo)

  const undo = useWorkflowStore(selectWorkflowToolbarUndo)
  const redo = useWorkflowStore(selectWorkflowToolbarRedo)
  return { canRedo, canUndo, isFullscreen, mode, redo, setMode, toggleFullscreen, undo }
}
