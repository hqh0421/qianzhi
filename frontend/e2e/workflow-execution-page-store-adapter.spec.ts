import { expect, test } from '@playwright/test'
import { selectWorkflowExecutionPageState } from '@/features/workflows/store/use-workflow-execution-page-store-adapter'
import { useExecutionStore } from '@/stores/execution'

test.describe('workflow execution page store adapter', () => {
  test('maps legacy state and action references without wrapping them', () => {
    const source = useExecutionStore.getState()
    const mapped = selectWorkflowExecutionPageState(source)

    expect(mapped.workflow).toBe(source.workflow)
    expect(mapped.workflowRuns).toBe(source.workflowRuns)
    expect(mapped.lastRunPath).toBe(source.lastRunPath)
    expect(mapped.setWorkflow).toBe(source.setWorkflow)
    expect(mapped.setWorkflowError).toBe(source.setWorkflowError)
    expect(mapped.loadWorkflowRuns).toBe(source.loadWorkflowRuns)
    expect(mapped.loadWorkflowRunDetail).toBe(source.loadWorkflowRunDetail)
  })
})
