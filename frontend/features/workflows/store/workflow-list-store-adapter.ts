import { getActiveExecutionWorkflowId } from '@/features/workflows/store/workflow-execution-store-adapter'
import { useToastStore } from '@/stores/toast'

export function getActiveWorkflowListId() {
  return getActiveExecutionWorkflowId()
}

export function showWorkflowListError(message: string) {
  useToastStore.getState().addToast('error', message)
}
