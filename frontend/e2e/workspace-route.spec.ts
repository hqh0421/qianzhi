import { expect, test } from '@playwright/test'
import {
  conversationPath,
  logPath,
  routeRecordId,
  workflowPath,
} from '@/features/workspace/model/workspace-route'

test.describe('workspace record routes', () => {
  test('builds stable child URLs from database IDs', () => {
    expect(conversationPath('conv_123')).toBe('/conversations/conv_123')
    expect(workflowPath('wf/a b')).toBe('/workflows/wf%2Fa%20b')
    expect(logPath('run/a b')).toBe('/logs/run%2Fa%20b')
  })

  test('recovers decoded IDs from conversation and workflow paths', () => {
    expect(routeRecordId('/conversations/conv_123', 'conversations')).toBe('conv_123')
    expect(routeRecordId('/workflows/wf%2Fa%20b/', 'workflows')).toBe('wf/a b')
    expect(routeRecordId('/logs/run_123', 'logs')).toBe('run_123')
    expect(routeRecordId('/workflows/wf_1', 'conversations')).toBeNull()
    expect(routeRecordId('/workflows/%E0%A4%A', 'workflows')).toBeNull()
  })
})
