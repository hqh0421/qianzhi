import { expect, test } from '@playwright/test'
import { getAgentApprovalRequests } from '../features/conversations/model/agent-approval'

test.describe('conversation approval pure model', () => {
  test('keeps only actionable approval requests', () => {
    expect(getAgentApprovalRequests({
      metadata: {
        approvalRequests: [
          {
            tool: 'file_delete',
            arguments: { fileId: 'file-1' },
            approvalKey: 'key-1',
            approvalId: 'approval-1',
            approvalKeys: ['key-1'],
          },
          { tool: 'file_delete', approvalKey: 'missing-approval-id' },
          null,
        ],
      },
    })).toEqual([
      {
        tool: 'file_delete',
        arguments: { fileId: 'file-1' },
        approvalKey: 'key-1',
        approvalId: 'approval-1',
        approvalKeys: ['key-1'],
      },
    ])
  })
})
