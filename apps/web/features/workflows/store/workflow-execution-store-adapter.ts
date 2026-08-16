import type { WorkflowDefinition } from '@/lib/workflows'
import { useExecutionStore } from '@/stores/execution'

type WorkflowExecutionStoreSource = {
  workflow: WorkflowDefinition | null
}

export const selectExecutionWorkflowId = (state: WorkflowExecutionStoreSource) => state.workflow?.id ?? null

export function getActiveExecutionWorkflowId() {
  return selectExecutionWorkflowId(useExecutionStore.getState())
}
