import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'
import {
  fetchConversationMessages as fetchConversationMessagesCompat,
  type ConversationMessageRecord,
} from '@/lib/workflows'

export type ConversationSummary = {
  id: string
  title: string
  surface: string
  pinned: boolean
  pinnedAt?: string | null
  createdAt: string
  updatedAt: string
}

export type ConversationMessageSummary = {
  id: string
  role: string
  content: string
  toolCalls?: unknown[]
  workflowDiff?: unknown
  metadata?: Record<string, unknown>
  createdAt?: string
}

export const conversationPaths = {
  workspaceAgentList: '/conversations/conversations?surface=workspace_agent&limit=100',
  create: '/conversations/conversations',
  detail: (conversationId: string) => `/conversations/conversations/${conversationId}`,
  messages: (conversationId: string) => `/conversations/conversations/${conversationId}/messages`,
  messageTail: (conversationId: string, messageId: string) => (
    `/conversations/conversations/${conversationId}/messages/${messageId}/tail`
  ),
}

export function listWorkspaceAgentConversations() {
  return apiGet<{ conversations: ConversationSummary[] }>(conversationPaths.workspaceAgentList)
}

export function deleteConversation(conversationId: string) {
  return apiDelete(conversationPaths.detail(conversationId))
}

export function patchConversation(
  conversationId: string,
  patch: { title?: string; pinned?: boolean },
) {
  return apiPatch<{ conversation: ConversationSummary }>(conversationPaths.detail(conversationId), patch)
}

export function renameConversation(conversationId: string, title: string) {
  return apiPut<{ conversation: { title: string; updatedAt: string } }>(
    conversationPaths.detail(conversationId),
    { title },
  )
}

export function listConversationMessages(conversationId: string) {
  return apiGet<{ messages: ConversationMessageSummary[] }>(conversationPaths.messages(conversationId))
}

export function deleteConversationMessageTail(conversationId: string, messageId: string) {
  return apiDelete(conversationPaths.messageTail(conversationId, messageId))
}

export function createWorkspaceConversation(input: { surface: string; title: string }) {
  return apiPost<{ conversation: ConversationSummary }>(conversationPaths.create, input)
}

export function fetchConversationMessages(conversationId: string, limit = 50): Promise<ConversationMessageRecord[]> {
  return fetchConversationMessagesCompat(conversationId, limit)
}
