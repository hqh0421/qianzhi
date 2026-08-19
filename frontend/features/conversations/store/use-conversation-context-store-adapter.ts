import { useConversationStore } from '@/stores/conversation'

type ConversationContextStoreSource = {
  conversationId: string | null
}

export const selectCurrentConversationId = (state: ConversationContextStoreSource) => state.conversationId

export function useCurrentConversationId() {
  return useConversationStore(selectCurrentConversationId)
}
