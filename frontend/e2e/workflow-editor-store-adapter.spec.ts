import { expect, test } from '@playwright/test'
import { selectWorkflowEditorSelectedNodeId } from '@/features/workflows/store/use-workflow-editor-store-adapter'

test.describe('workflow editor store adapter', () => {
  test('maps the selected node id without changing null or string values', () => {
    expect(selectWorkflowEditorSelectedNodeId({ selectedNodeId: null })).toBeNull()
    expect(selectWorkflowEditorSelectedNodeId({ selectedNodeId: 'node-1' })).toBe('node-1')
  })
})
