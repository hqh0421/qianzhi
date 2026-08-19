import { expect, test } from '@playwright/test'
import {
  selectWorkflowCanvasMode,
  selectWorkflowCanvasSetMode,
  selectWorkflowCanvasSetReactFlowInstance,
} from '@/features/workflows/store/use-workflow-canvas-store-adapter'

test.describe('workflow canvas store adapter', () => {
  test('maps legacy canvas mode and action references without wrapping them', () => {
    const setMode = () => undefined
    const setReactFlowInstance = () => undefined
    const source = {
      mode: 'pointer' as const,
      reactFlowInstance: null,
      setMode,
      setReactFlowInstance,
    }

    expect(selectWorkflowCanvasMode(source)).toBe('pointer')
    expect(selectWorkflowCanvasSetMode(source)).toBe(setMode)
    expect(selectWorkflowCanvasSetReactFlowInstance(source)).toBe(setReactFlowInstance)
  })
})
