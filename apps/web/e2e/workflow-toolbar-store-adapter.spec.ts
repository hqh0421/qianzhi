import { expect, test } from '@playwright/test'
import {
  selectWorkflowToolbarCanRedo,
  selectWorkflowToolbarCanUndo,
  selectWorkflowToolbarFullscreen,
  selectWorkflowToolbarMode,
  selectWorkflowToolbarSetMode,
  selectWorkflowToolbarToggleFullscreen,
} from '@/features/workflows/store/use-workflow-toolbar-store-adapter'

test.describe('workflow toolbar store adapter', () => {
  test('maps canvas values and actions without wrapping them', () => {
    const setMode = () => undefined
    const toggleFullscreen = () => undefined
    const source = {
      isFullscreen: true,
      mode: 'hand' as const,
      reactFlowInstance: null,
      setMode,
      toggleFullscreen,
    }

    expect(selectWorkflowToolbarMode(source)).toBe('hand')
    expect(selectWorkflowToolbarSetMode(source)).toBe(setMode)
    expect(selectWorkflowToolbarFullscreen(source)).toBe(true)
    expect(selectWorkflowToolbarToggleFullscreen(source)).toBe(toggleFullscreen)
  })

  test('derives undo and redo availability from the legacy stacks', () => {
    expect(selectWorkflowToolbarCanUndo({ undoStack: [], redoStack: [{}] })).toBe(false)
    expect(selectWorkflowToolbarCanRedo({ undoStack: [], redoStack: [{}] })).toBe(true)
    expect(selectWorkflowToolbarCanUndo({ undoStack: [{}], redoStack: [] })).toBe(true)
    expect(selectWorkflowToolbarCanRedo({ undoStack: [{}], redoStack: [] })).toBe(false)
  })
})
