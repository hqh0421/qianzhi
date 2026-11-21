import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'
import {
  fetchConversationMessages as fetchConversationMessagesCompat,
  type ConversationMessageRecord,
} from '@/lib/workflows'
import type { SidebarConversation } from '@/features/conversations/model/sidebar-conversation'

export type ConversationSummary = SidebarConversation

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
  rewindArtifactsUndo: (conversationId: string) => `/conversations/conversations/${conversationId}/rewind/artifacts/undo`,
}

/** 模块 02 FR-2：被回退轮次的产物清单（分级见后端 conversation_rewind 分类口径） */
export type RewoundArtifacts = {
  files: Array<{ fileId: string; name: string; tool: string; reversible: boolean }>
  filesPartial: Array<{ fileId: string; name: string; tool: string; reversible: boolean }>
  workflows: Array<{ workflowId: string; tool: string; reversible: boolean }>
  irreversible: Array<{ tool: string; summary: string }>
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
  return apiDelete<{
    ok: boolean
    deletedCount: number
    kernelRewound: boolean
    artifacts: RewoundArtifacts
  }>(conversationPaths.messageTail(conversationId, messageId))
}

export function undoRewoundArtifacts(conversationId: string, payload: { fileIds: string[]; workflowIds: string[] }) {
  return apiPost<{
    ok: boolean
    undoneFiles: string[]
    failedFiles: Array<{ fileId: string; error: string }>
    undoneWorkflows: Array<{ workflowId: string; checkpointId: string }>
    failedWorkflows: Array<{ workflowId: string; error: string }>
  }>(conversationPaths.rewindArtifactsUndo(conversationId), payload)
}

export function createWorkspaceConversation(input: { surface: string; title: string }) {
  return apiPost<{ conversation: ConversationSummary }>(conversationPaths.create, input)
}

export function fetchConversationMessages(conversationId: string, limit = 50): Promise<ConversationMessageRecord[]> {
  return fetchConversationMessagesCompat(conversationId, limit)
}
