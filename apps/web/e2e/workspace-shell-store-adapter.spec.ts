import { expect, test } from '@playwright/test'
import { selectWorkspaceShellFullscreen } from '@/features/workspace/store/use-workspace-shell-store-adapter'

test.describe('workspace shell store adapter', () => {
  test('maps the legacy canvas fullscreen flag without changing its value', () => {
    expect(selectWorkspaceShellFullscreen({ isFullscreen: false })).toBe(false)
    expect(selectWorkspaceShellFullscreen({ isFullscreen: true })).toBe(true)
  })
})
