import { expect, test } from '@playwright/test'
import { workspacePaths } from '@/features/workspaces/api/workspaces'

test('keeps the authenticated workspace list path unchanged', () => {
  expect(workspacePaths.authenticatedList).toBe('/auth/workspaces')
})
