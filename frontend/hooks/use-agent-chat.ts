/**
 * useAgentChat — 通用 Agent 对话 Hook。
 *
 * 对接 POST /agents/chat，支持 workspace_agent / file_agent / knowledge_agent 等 surface。
 * 与 useGenerateStream 分离：generate 走 SSE 流式生成工作流，chat 走普通 JSON 对话。
 */

import { useCallback, useRef } from 'react'
import { apiPost } from '@/lib/api'

export type AgentSurface = 'workflow_copilot' | 'workspace_agent' | 'file_agent' | 'knowledge_agent'
export type AgentApprovalMode = 'full_access' | 'ask_every_time' | 'risk_only'

export interface AgentAttachment {
  id: string
  url: string
  name: string
  size: number
  contentType: string
}

export interface AgentResourceRef {
  type: string
  id: string
  title?: string | null
  active?: boolean | null
}

export interface AgentChatInput {
  surface: AgentSurface
  prompt: string
  /** Client-only state scope. Never sent to the backend. */
  contextKey?: string
  workflowId?: string | null
  workspaceId?: string | null
  conversationId?: string | null
  attachments?: AgentAttachment[]
  resourceRefs?: AgentResourceRef[]
  maxSteps?: number
  approvalMode?: AgentApprovalMode
  approvedToolCallKeys?: string[]
  approvalId?: string
  approvalDecision?: 'approve' | 'reject'
  approvalFeedback?: string
}

export interface AgentChatResult {
  surface: AgentSurface
  workflowId?: string | null
  workspaceId?: string | null
  conversationId: string
  content: string
  status: string
  toolCalls?: Array<{ name: string; arguments?: Record<string, unknown>; result?: Record<string, unknown> }>
  citations?: Array<{
    type: string
    title: string
    url?: string | null
    documentId?: string | null
    documentName?: string | null
    snippet?: string
    score?: number | null
    toolName?: string
    sourceIndex?: number
  }>
  workflowDiff?: Record<string, unknown>
  workflow?: Record<string, unknown> | null
  selectedSkill?: string | null
  loadedSkills?: string[]
  skillExecutions?: Array<{
    action: string
    skillName: string
    skillVersion?: string | null
    ok: boolean
  }>
  errors?: string[]
}

interface AgentChatCallbacks {
  onSuccess?: (result: AgentChatResult) => void
  onError?: (error: string) => void
}

export function useAgentChat() {
  const abortControllerRef = useRef<AbortController | null>(null)

  const send = useCallback(async (input: AgentChatInput, callbacks?: AgentChatCallbacks) => {
    abortControllerRef.current?.abort()
    const ac = new AbortController()
    abortControllerRef.current = ac

    try {
      const body: Record<string, unknown> = {
        surface: input.surface,
        prompt: input.prompt,
      }
      if (input.workflowId) body.workflowId = input.workflowId
      if (input.workspaceId) body.workspaceId = input.workspaceId
      if (input.conversationId) body.conversationId = input.conversationId
      if (input.attachments?.length) body.attachments = input.attachments
      if (input.resourceRefs?.length) body.resourceRefs = input.resourceRefs
      if (input.maxSteps) body.maxSteps = input.maxSteps
      if (input.approvalMode) body.approvalMode = input.approvalMode
      if (input.approvedToolCallKeys?.length) body.approvedToolCallKeys = input.approvedToolCallKeys
      if (input.approvalId) body.approvalId = input.approvalId
      if (input.approvalDecision) body.approvalDecision = input.approvalDecision
      if (input.approvalFeedback) body.approvalFeedback = input.approvalFeedback

      const wrapper = await apiPost<{ result: AgentChatResult }>('/agents/chat', body, { signal: ac.signal })
      callbacks?.onSuccess?.(wrapper.result)
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return
      const msg = err instanceof Error ? err.message : (err as { message?: string })?.message || '对话请求失败'
      callbacks?.onError?.(msg)
    }
  }, [])

  const cancel = useCallback(() => {
    abortControllerRef.current?.abort()
  }, [])

  return { send, cancel }
}
