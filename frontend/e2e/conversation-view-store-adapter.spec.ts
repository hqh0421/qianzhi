import { expect, test } from '@playwright/test'
import type { GenerationActivity, GenerationStep, Message } from '@/stores/conversation'
import {
  selectConversationViewEditUserMessage,
  selectConversationViewGenerating,
  selectConversationViewGenerationActivities,
  selectConversationViewGenerationSteps,
  selectConversationViewMessages,
} from '@/features/conversations/store/use-conversation-view-store-adapter'

test.describe('conversation view store adapter', () => {
  test('maps view collections, generating state, and edit action by reference', () => {
    const messages: Message[] = []
    const generationSteps: GenerationStep[] = []
    const generationActivities: GenerationActivity[] = []
    const editUserMessage = () => null
    const source = {
      editUserMessage,
      generationActivities,
      generationSteps,
      isGenerating: true,
      messages,
      reasoningDraft: '',
    }

    expect(selectConversationViewMessages(source)).toBe(messages)
    expect(selectConversationViewGenerating(source)).toBe(true)
    expect(selectConversationViewGenerationSteps(source)).toBe(generationSteps)
    expect(selectConversationViewGenerationActivities(source)).toBe(generationActivities)
    expect(selectConversationViewEditUserMessage(source)).toBe(editUserMessage)
  })
})
