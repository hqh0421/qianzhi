import type { WorkflowCopilotToolCall, WorkflowDiff } from '@/lib/workflows'
import { useConversationStore } from '@/stores/conversation'
import { useToastStore } from '@/stores/toast'

type ConversationListMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: number
  toolCalls?: unknown[]
  workflowDiff?: unknown
  metadata?: Record<string, unknown>
}

export function clearActiveConversation(conversationId: string) {
  const store = useConversationStore.getState()
  if (store.conversationId !== conversationId) return false
  store.clear()
  return true
}

export function activateConversationContext(conversationId: string) {
  useConversationStore.getState().setWorkflowContext(null, conversationId)
  return useConversationStore.getState().contextKey
}

export function isConversationContextGenerating(contextKey: string) {
  return useConversationStore.getState().getContextSnapshot(contextKey).isGenerating
}

export function replaceConversationContextMessages(messages: ConversationListMessage[], contextKey: string) {
  useConversationStore.getState().replaceMessages(
    messages.map((message) => ({
      ...message,
      toolCalls: message.toolCalls as WorkflowCopilotToolCall[] | undefined,
      workflowDiff: message.workflowDiff as WorkflowDiff | undefined,
    })),
    contextKey,
  )
}

export function showConversationListError(message: string) {
  useToastStore.getState().addToast('error', message)
}
