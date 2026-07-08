/**
 * useAgentChatStream — 通用 Agent SSE 对话 Hook。
 */

import { useCallback, useRef } from 'react'
import { publicApiUrl, publicStreamApiUrl } from '@/lib/api-config'
import type { AgentChatInput, AgentChatResult } from '@/hooks/use-agent-chat'
import { useConversationStore } from '@/stores/conversation'

interface ChatStreamCallbacks {
  onChunk?: (text: string) => void
  onDone?: (meta?: {
    conversationId?: string
    toolCalls?: AgentChatResult['toolCalls']
    citations?: AgentChatResult['citations']
    workflowDiff?: AgentChatResult['workflowDiff']
    workflow?: AgentChatResult['workflow']
  }) => void
  onError?: (error: string) => void
}

export function useAgentChatStream() {
  const abortControllerRef = useRef<AbortController | null>(null)

  const send = useCallback(async (input: AgentChatInput, callbacks?: ChatStreamCallbacks) => {
    abortControllerRef.current?.abort()
    const abortController = new AbortController()
    abortControllerRef.current = abortController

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

      const streamPath = '/agents/chat/stream'
      const urls = Array.from(new Set([publicStreamApiUrl(streamPath), publicApiUrl(streamPath)]))
      let response: Response | null = null
      let lastError: unknown = null
      for (const url of urls) {
        try {
          response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
            signal: abortController.signal,
          })
          break
        } catch (error) {
          lastError = error
        }
      }

      if (!response) throw lastError instanceof Error ? lastError : new Error('对话请求失败')
      if (!response.ok) throw new Error(`请求失败 (${response.status})`)
      if (!response.body) throw new Error('无响应体')

      const reader = response.body.getReader()
      const decoder = new TextDecoder('utf-8')
      let buffer = ''
      let doneEmitted = false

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
              )
              break
            }
            case 'step:started': {
              const conv = useConversationStore.getState()
              const stepId = String(parsed.data?.stepId || '')
              const existing = conv.generationSteps.find((item) => item.stepId === stepId)
              if (!existing) {
                conv.setGenerationSteps([
                  ...conv.generationSteps,
                  {
                    stepId,
                    label: String(parsed.data?.label || ''),
                    description: String(parsed.data?.description || ''),
                    status: 'running',
                  },
                ])
              } else {
                conv.updateGenerationStep(stepId, { status: 'running' })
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
              })
              break
            }
            case 'step:completed': {
              const stepId = String(parsed.data?.stepId || '')
              useConversationStore.getState().updateGenerationStep(stepId, {
                status: (parsed.data?.status as string) === 'error' ? 'error' : 'completed',
                detail: typeof parsed.data?.detail === 'string' ? parsed.data.detail : undefined,
                error: typeof parsed.data?.error === 'string' ? parsed.data.error : undefined,
              })
              break
            }
            case 'activity': {
              useConversationStore.getState().appendGenerationActivity({
                title: (parsed.data?.title as string) || '处理中',
                detail: (parsed.data?.detail as string) || '',
                kind: ((parsed.data?.kind as string) || 'info') as 'start' | 'info' | 'analysis' | 'success' | 'error' | 'heartbeat' | 'subagent' | 'tool',
                stepId: (parsed.data?.stepId as string) || undefined,
                timestamp: Number(parsed.data?.timestamp || Date.now()),
              })
              break
            }
            case 'heartbeat': {
              const stepId = String(parsed.data?.stepId || '')
              useConversationStore.getState().updateGenerationStep(stepId, {
                detail: parsed.data?.message as string | undefined,
                status: 'running',
              })
              break
            }
            case 'subagent:started': {
              useConversationStore.getState().appendGenerationActivity({
                title: `启动 ${parsed.data?.name || '子智能体'} 子智能体`,
                detail: String(parsed.data?.task || ''),
                kind: 'subagent',
                timestamp: Date.now(),
              })
              break
            }
            case 'subagent:model_step': {
              const toolCalls = (parsed.data?.toolCalls as string[]) || []
              let detail = `第 ${parsed.data?.step || 0}/${parsed.data?.maxSteps || 0} 步`
              if (toolCalls.length) detail += `，调用: ${toolCalls.join(', ')}`
              useConversationStore.getState().appendGenerationActivity({
                title: `${parsed.data?.name || '子智能体'} 分析中`,
                detail,
                kind: 'subagent',
                timestamp: Date.now(),
              })
              break
            }
            case 'subagent:tool_started': {
              useConversationStore.getState().appendGenerationActivity({
                title: `${parsed.data?.name || '子智能体'} 调用 ${parsed.data?.tool || '工具'}`,
                detail: '正在执行...',
                kind: 'tool',
                timestamp: Date.now(),
              })
              break
            }
            case 'subagent:tool_completed': {
              const ok = Boolean(parsed.data?.ok)
              useConversationStore.getState().appendGenerationActivity({
                title: `${parsed.data?.tool || '工具'} ${ok ? '完成' : '失败'}`,
                detail: String(parsed.data?.summary || ''),
                kind: ok ? 'success' : 'error',
                timestamp: Date.now(),
              })
              break
            }
            case 'subagent:completed': {
              const ok = Boolean(parsed.data?.ok)
              useConversationStore.getState().appendGenerationActivity({
                title: `${parsed.data?.name || '子智能体'} 子智能体${ok ? '完成' : '失败'}`,
                detail: `执行了 ${parsed.data?.toolCallCount || 0} 个工具，耗时 ${parsed.data?.durationMs || 0}ms`,
                kind: ok ? 'success' : 'error',
                timestamp: Date.now(),
              })
              break
            }
            case 'chunk': {
              const text = (parsed.data?.text as string) || ''
              if (text) callbacks?.onChunk?.(text)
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
              })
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
      if (!doneEmitted) callbacks?.onDone?.({})
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      callbacks?.onError?.(error instanceof Error ? error.message : '对话请求失败')
    }
  }, [])

  const cancel = useCallback(() => {
    abortControllerRef.current?.abort()
  }, [])

  return { send, cancel }
}
