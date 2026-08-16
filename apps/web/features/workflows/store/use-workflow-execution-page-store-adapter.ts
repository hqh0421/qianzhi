import { useExecutionStore } from '@/stores/execution'

type ExecutionStoreState = ReturnType<typeof useExecutionStore.getState>

export function selectWorkflowExecutionPageState(state: ExecutionStoreState) {
  return {
    isRunningNode: state.isRunningNode,
    isRunningWorkflow: state.isRunningWorkflow,
    lastRunPath: state.lastRunPath,
    loadWorkflowRunDetail: state.loadWorkflowRunDetail,
    loadWorkflowRuns: state.loadWorkflowRuns,
    selectedRunId: state.selectedRunId,
    setSelectedRunId: state.setSelectedRunId,
    setWorkflow: state.setWorkflow,
    setWorkflowError: state.setWorkflowError,
    setWorkflowInput: state.setWorkflowInput,
    setWorkflowRun: state.setWorkflowRun,
    setWorkflowRuns: state.setWorkflowRuns,
    setWorkflows: state.setWorkflows,
    workflow: state.workflow,
    workflowError: state.workflowError,
    workflowInput: state.workflowInput,
    workflowRun: state.workflowRun,
    workflowRuns: state.workflowRuns,
    workflows: state.workflows,
  }
}

export function useWorkflowExecutionPageStoreAdapter() {
  return selectWorkflowExecutionPageState(useExecutionStore())
}
