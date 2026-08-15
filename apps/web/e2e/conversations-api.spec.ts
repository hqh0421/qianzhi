import { expect, test } from '@playwright/test'
import { conversationPaths } from '@/features/conversations/api/conversations'

test.describe('conversations API contract', () => {
  test('keeps collection and workspace-agent list paths unchanged', () => {
    expect(conversationPaths.create).toBe('/conversations/conversations')
    expect(conversationPaths.workspaceAgentList)
      .toBe('/conversations/conversations?surface=workspace_agent&limit=100')
  })

  test('keeps detail and message paths unchanged without implicit encoding', () => {
    expect(conversationPaths.detail('conversation-1'))
      .toBe('/conversations/conversations/conversation-1')
    expect(conversationPaths.messages('conversation-1'))
      .toBe('/conversations/conversations/conversation-1/messages')
    expect(conversationPaths.messageTail('conversation-1', 'message-1'))
      .toBe('/conversations/conversations/conversation-1/messages/message-1/tail')
  })
})
