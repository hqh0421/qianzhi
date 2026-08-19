import { useWorkflowStore } from '@/stores/workflow'

type WorkflowEditorStoreSource = {
  selectedNodeId: string | null
}

export const selectWorkflowEditorSelectedNodeId = (state: WorkflowEditorStoreSource) => state.selectedNodeId

export function useWorkflowEditorSelectedNodeId() {
  return useWorkflowStore(selectWorkflowEditorSelectedNodeId)
}
