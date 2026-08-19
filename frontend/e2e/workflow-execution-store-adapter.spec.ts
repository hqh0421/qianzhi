import { expect, test } from '@playwright/test'
import { selectExecutionWorkflowId } from '@/features/workflows/store/workflow-execution-store-adapter'
import type { WorkflowDefinition } from '@/lib/workflows'

test.describe('workflow execution store adapter', () => {
  test('maps the active workflow id while preserving the null state', () => {
    expect(selectExecutionWorkflowId({ workflow: null })).toBeNull()
    expect(selectExecutionWorkflowId({ workflow: { id: 'workflow-1' } as WorkflowDefinition })).toBe('workflow-1')
  })
})
