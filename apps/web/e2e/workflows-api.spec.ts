import { expect, test } from '@playwright/test'
import { workflowPaths } from '@/features/workflows/api/workflows'

test.describe('workflows API contract', () => {
  test('keeps collection, schema and state paths unchanged', () => {
    expect(workflowPaths.collection).toBe('/workflows')
    expect(workflowPaths.nodeSchemas).toBe('/workflows/node-schemas')
    expect(workflowPaths.state('workflow-1')).toBe('/workflows/workflow-1/state')
  })

  test('preserves the existing encoded restore path and raw CRUD path', () => {
    expect(workflowPaths.detail('workflow/id')).toBe('/workflows/workflow/id')
    expect(workflowPaths.encodedDetail('workflow/id')).toBe('/workflows/workflow%2Fid')
  })
})
