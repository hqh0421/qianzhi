import { expect, test } from '@playwright/test'
import { selectCurrentConversationId } from '@/features/conversations/store/use-conversation-context-store-adapter'

test.describe('conversation context store adapter', () => {
  test('maps the current conversation id without changing null or string values', () => {
    expect(selectCurrentConversationId({ conversationId: null })).toBeNull()
    expect(selectCurrentConversationId({ conversationId: 'conversation-1' })).toBe('conversation-1')
  })
})
