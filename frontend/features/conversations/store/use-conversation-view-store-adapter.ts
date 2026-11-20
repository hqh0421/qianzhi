import type { GenerationActivity, GenerationStep, Message } from '@/stores/conversation'
import { useConversationStore } from '@/stores/conversation'

type ConversationViewStoreSource = {
  editUserMessage: (messageId: string) => string | null
  generationActivities: GenerationActivity[]
  generationSteps: GenerationStep[]
  isGenerating: boolean
  messages: Message[]
  reasoningDraft: string
}

export const selectConversationViewMessages = (state: ConversationViewStoreSource) => state.messages
export const selectConversationViewGenerating = (state: ConversationViewStoreSource) => state.isGenerating
export const selectConversationViewGenerationSteps = (state: ConversationViewStoreSource) => state.generationSteps
export const selectConversationViewGenerationActivities = (state: ConversationViewStoreSource) => state.generationActivities
export const selectConversationViewReasoningDraft = (state: ConversationViewStoreSource) => state.reasoningDraft
export const selectConversationViewEditUserMessage = (state: ConversationViewStoreSource) => state.editUserMessage

export function useConversationViewStoreAdapter() {
  const messages = useConversationStore(selectConversationViewMessages)
  const isGenerating = useConversationStore(selectConversationViewGenerating)
  const generationSteps = useConversationStore(selectConversationViewGenerationSteps)
  const generationActivities = useConversationStore(selectConversationViewGenerationActivities)
  const reasoningDraft = useConversationStore(selectConversationViewReasoningDraft)
  const editUserMessage = useConversationStore(selectConversationViewEditUserMessage)

  return { editUserMessage, generationActivities, generationSteps, isGenerating, messages, reasoningDraft }
}

export function useConversationCopilotStoreAdapter() {
  const messages = useConversationStore(selectConversationViewMessages)
  const generationSteps = useConversationStore(selectConversationViewGenerationSteps)
  const generationActivities = useConversationStore(selectConversationViewGenerationActivities)
  const editUserMessage = useConversationStore(selectConversationViewEditUserMessage)

  return { editUserMessage, generationActivities, generationSteps, messages }
}
