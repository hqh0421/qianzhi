/**
 * useAgentChatStream — 通用 Agent SSE 对话 Hook。
 */

import { useCallback, useRef } from 'react'
import {
  canApplyAgentReplay,
  replayAgentEvents,
} from '@/features/conversations/model/agent-event-replay'
import { csrfHeaders } from '@/lib/api'
import { directStreamApiUrl } from '@/lib/api-config'
import type { AgentChatInput, AgentChatResult } from '@/hooks/use-agent-chat'
import { useConversationStore } from '@/stores/conversation'

interface ChatStreamCallbacks {
  onChunk?: (text: string) => void
  /** 工具轮收口：把正文末尾 N 个字符迁移进思考过程区（后端 chunk:demote 裁决）。 */
  onDemote?: (chars: number) => void
  onDone?: (meta?: {
    conversationId?: string
    toolCalls?: AgentChatResult['toolCalls']
    citations?: AgentChatResult['citations']
    workflowDiff?: AgentChatResult['workflowDiff']
    workflow?: AgentChatResult['workflow']
    approvalRequests?: Array<{
      tool: string
      arguments: Record<string, unknown>
      approvalKey: string
      approvalId: string
      approvalKeys: string[]
      subagentName?: string
    }>
    selectedSkill?: string | null
    loadedSkills?: string[]
    skillExecutions?: AgentChatResult['skillExecutions']
    status?: string
    recovered?: boolean
  }) => void
  onError?: (error: string) => void
  onApprovalRequired?: (approval: {
    tool: string
    arguments: Record<string, unknown>
    approvalKey: string
    approvalId: string
    approvalKeys: string[]
    subagentName?: string
  }) => void
}

export function useAgentChatStream() {
  const abortControllersRef = useRef<Map<string, AbortController>>(new Map())

  const send = useCallback(async (input: AgentChatInput, callbacks?: ChatStreamCallbacks) => {
    const contextKey = input.contextKey || 'default'
    abortControllersRef.current.get(contextKey)?.abort()
    const abortController = new AbortController()
    abortControllersRef.current.set(contextKey, abortController)

    const recoverInterruptedStream = async () => {
      if (!input.conversationId) return false
      for (let attempt = 0; attempt < 3; attempt += 1) {
        const conv = useConversationStore.getState()
        const snapshot = conv.getContextSnapshot(contextKey)
        if (!canApplyAgentReplay(snapshot, input.conversationId)) return false
        const replay = await replayAgentEvents(input.conversationId)
        for (const step of replay.steps) conv.upsertGenerationStep(step, contextKey)
        for (const activity of replay.activities) conv.appendGenerationActivity(activity, contextKey)
        if (['succeeded', 'waiting_approval'].includes(replay.terminalStatus || '')) {
          callbacks?.onDone?.({
            conversationId: input.conversationId,
            status: replay.terminalStatus,
            recovered: true,
          })
          return true
        }
        if (['failed', 'aborted'].includes(replay.terminalStatus || '')) return false
        await new Promise((resolve) => window.setTimeout(resolve, 500 * (attempt + 1)))
      }
      return false
    }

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

      const streamPath = '/agents/chat/stream'
      const response = await fetch(directStreamApiUrl(streamPath), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          ...csrfHeaders(),
          ...(localStorage.getItem('qianzhi_workspace_id') ? { 'X-Workspace-ID': localStorage.getItem('qianzhi_workspace_id')! } : {}),
        },
        body: JSON.stringify(body),
        signal: abortController.signal,
        credentials: 'include',
      })
      if (!response.ok) throw new Error(`请求失败 (${response.status})`)
      if (!response.body) throw new Error('无响应体')

      const reader = response.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''
      let doneEmitted = false
      const approvalRequests: Array<{
        tool: string
        arguments: Record<string, unknown>
        approvalKey: string
        approvalId: string
        approvalKeys: string[]
        subagentName?: string
      }> = []

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const frames = buffer.split(/\r?\n\r?\n/)
        buffer = frames.pop() || ''
        for (const frame of frames) {
          const line = frame.split(/\r?\n/).find((item) => item.startsWith('data: '))
          if (!line) continue
          const raw = line.slice(6).trim()
          if (!raw || raw === '[DONE]') continue
          const parsed = JSON.parse(raw) as { type?: string; data?: Record<string, unknown> }
          switch (parsed.type) {
            case 'steps:init': {
              const steps = (parsed.data?.steps as Array<Record<string, unknown>> | undefined) || []
              useConversationStore.getState().setGenerationSteps(
                steps.map((step) => ({
                  stepId: String(step.stepId || ''),
                  label: String(step.label || ''),
                  description: String(step.description || ''),
                  status: (step.status as 'pending' | 'running' | 'completed' | 'error') || 'pending',
                  detail: typeof step.detail === 'string' ? step.detail : undefined,
                  error: typeof step.error === 'string' ? step.error : undefined,
                })),
                contextKey,
              )
              break
            }
            case 'step:started': {
              const conv = useConversationStore.getState()
              const stepId = String(parsed.data?.stepId || '')
              const snapshot = conv.getContextSnapshot(contextKey)
              const existing = snapshot.generationSteps.find((item) => item.stepId === stepId)
              if (!existing) {
                conv.setGenerationSteps([
                  ...snapshot.generationSteps,
                  {
                    stepId,
                    label: String(parsed.data?.label || ''),
                    description: String(parsed.data?.description || ''),
                    status: 'running',
                  },
                ], contextKey)
              } else {
                conv.updateGenerationStep(stepId, { status: 'running' }, contextKey)
              }
              break
            }
            case 'step:updated': {
              useConversationStore.getState().upsertGenerationStep({
                stepId: String(parsed.data?.stepId || ''),
                label: String(parsed.data?.label || ''),
                description: String(parsed.data?.description || ''),
                status: (parsed.data?.status as 'pending' | 'running' | 'completed' | 'error') || 'running',
                detail: typeof parsed.data?.detail === 'string' ? parsed.data.detail : undefined,
                error: typeof parsed.data?.error === 'string' ? parsed.data.error : undefined,
              }, contextKey)
              break
            }
            case 'step:completed': {
              const stepId = String(parsed.data?.stepId || '')
              useConversationStore.getState().updateGenerationStep(stepId, {
                status: (parsed.data?.status as string) === 'error' ? 'error' : 'completed',
                detail: typeof parsed.data?.detail === 'string' ? parsed.data.detail : undefined,
                error: typeof parsed.data?.error === 'string' ? parsed.data.error : undefined,
              }, contextKey)
              break
            }
            case 'activity': {
              useConversationStore.getState().appendGenerationActivity({
                title: (parsed.data?.title as string) || '处理中',
                detail: (parsed.data?.detail as string) || '',
                kind: ((parsed.data?.kind as string) || 'info') as 'start' | 'info' | 'analysis' | 'success' | 'error' | 'heartbeat' | 'subagent' | 'tool',
                stepId: (parsed.data?.stepId as string) || undefined,
                timestamp: Number(parsed.data?.timestamp || Date.now()),
              }, contextKey)
              break
            }
            case 'approval:required': {
              const approvalKey = String(parsed.data?.approvalKey || '')
              const approvalId = String(parsed.data?.approvalId || '')
              if (approvalKey && approvalId) {
                const approval = {
                  tool: String(parsed.data?.tool || '工具'),
                  arguments: (parsed.data?.arguments as Record<string, unknown>) || {},
                  approvalKey,
                  approvalId,
                  approvalKeys: Array.isArray(parsed.data?.approvalKeys)
                    ? parsed.data.approvalKeys.map(String)
                    : [approvalKey],
                  subagentName: typeof parsed.data?.subagentName === 'string' ? parsed.data.subagentName : undefined,
                }
                approvalRequests.push(approval)
                callbacks?.onApprovalRequired?.(approval)
              }
              break
            }
            case 'approval:rejected': {
              useConversationStore.getState().appendGenerationActivity({
                title: '审核未批准，正在重新规划',
                detail: String(parsed.data?.feedback || '已收到新的执行建议'),
                kind: 'analysis',
                timestamp: Date.now(),
              }, contextKey)
              break
            }
            case 'heartbeat': {
              const stepId = String(parsed.data?.stepId || '')
              useConversationStore.getState().updateGenerationStep(stepId, {
                detail: parsed.data?.message as string | undefined,
                status: 'running',
              }, contextKey)
              break
            }
            // subagent:* 结构化帧不再在这里转成 activity：后端对同一事件还会发
            // 'activity' 帧（agent.py / workflow_generate_stream.py 双发），
            // 两个分支都渲染会导致每条子智能体进度在界面上重复出现。
            // activity 帧是唯一展示源（与 workflow 页一致）。
            case 'reasoning': {
              // 模型思考原文：直写 store 草稿，思考面板流式展示；收尾由调用方折叠进活动区
              const reasoningText = (parsed.data?.text as string) || ''
              if (reasoningText) {
                useConversationStore.getState().appendReasoningDelta(reasoningText, contextKey)
              }
              break
            }
            case 'tool:completed': {
              // 模块 20 FR-2/FR-6：工具协议时长入台账（完成后由调用方折叠进消息 metadata）
              const toolName = String(parsed.data?.tool || '')
              if (toolName) {
                const raw = parsed.data?.durationMs
                useConversationStore
                  .getState()
                  .recordToolDuration(toolName, typeof raw === 'number' ? raw : null, contextKey)
              }
              break
            }
            case 'chunk': {
              const text = (parsed.data?.text as string) || ''
              if (text) callbacks?.onChunk?.(text)
              break
            }
            case 'chunk:demote': {
              const chars = Number(parsed.data?.chars || 0)
              if (chars > 0) callbacks?.onDemote?.(chars)
              break
            }
            case 'done': {
              doneEmitted = true
              callbacks?.onDone?.({
                conversationId: parsed.data?.conversationId as string | undefined,
                toolCalls: parsed.data?.toolCalls as AgentChatResult['toolCalls'],
                citations: parsed.data?.citations as AgentChatResult['citations'],
                workflowDiff: parsed.data?.workflowDiff as AgentChatResult['workflowDiff'],
                workflow: parsed.data?.workflow as AgentChatResult['workflow'],
                approvalRequests: (
                  parsed.data?.approvalRequests as typeof approvalRequests | undefined
                ) || approvalRequests,
                selectedSkill: parsed.data?.selectedSkill as string | null | undefined,
                loadedSkills: parsed.data?.loadedSkills as string[] | undefined,
                skillExecutions: parsed.data?.skillExecutions as AgentChatResult['skillExecutions'],
                status: parsed.data?.status as string | undefined,
              })
              if (input.conversationId) void replayAgentEvents(input.conversationId).catch(() => undefined)
              break
            }
            case 'error': {
              throw new Error((parsed.data?.error as string) || '对话出错')
            }
            case 'aborted': {
              doneEmitted = true
              callbacks?.onDone?.({})
              break
            }
          }
        }
      }
      if (!doneEmitted) throw new Error('流式连接已中断，任务仍可能在后台运行，请稍后重试恢复')
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      try {
        if (await recoverInterruptedStream()) return
      } catch {
        // Preserve the original transport error when event replay is also unavailable.
      }
      callbacks?.onError?.(error instanceof Error ? error.message : '对话请求失败')
    } finally {
      if (abortControllersRef.current.get(contextKey) === abortController) {
        abortControllersRef.current.delete(contextKey)
      }
    }
  }, [])

  const cancel = useCallback((contextKey?: string) => {
    if (contextKey) {
      abortControllersRef.current.get(contextKey)?.abort()
      return
    }
    abortControllersRef.current.forEach((controller) => controller.abort())
  }, [])

  return { send, cancel }
}
