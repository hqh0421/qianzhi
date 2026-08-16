import { expect, test } from '@playwright/test'
import { selectWorkflowCanRedo, selectWorkflowCanUndo } from '@/features/workflows/store/use-workflow-history-store-adapter'

test.describe('workflow history store adapter', () => {
  test('derives availability strictly from the legacy stack lengths', () => {
    expect(selectWorkflowCanUndo({ undoStack: [], redoStack: [{}] })).toBe(false)
    expect(selectWorkflowCanRedo({ undoStack: [], redoStack: [{}] })).toBe(true)
    expect(selectWorkflowCanUndo({ undoStack: [{}], redoStack: [] })).toBe(true)
    expect(selectWorkflowCanRedo({ undoStack: [{}], redoStack: [] })).toBe(false)
  })
})
