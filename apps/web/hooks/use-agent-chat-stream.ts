/**
 * useAgentChatStream — 通用 Agent SSE 对话 Hook。
 */

import { useCallback, useRef } from 'react'
import { publicApiUrl, publicStreamApiUrl } from '@/lib/api-config'
import type { AgentChatInput, AgentChatResult } from '@/hooks/use-agent-chat'

interface ChatStreamCallbacks {
  onChunk?: (text: string) => void
  onDone?: (meta?: {
    conversationId?: string
    toolCalls?: AgentChatResult['toolCalls']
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
          if (parsed.type === 'chunk') {
            const text = (parsed.data?.text as string) || ''
            if (text) callbacks?.onChunk?.(text)
          } else if (parsed.type === 'done') {
            doneEmitted = true
            callbacks?.onDone?.({
              conversationId: parsed.data?.conversationId as string | undefined,
              toolCalls: parsed.data?.toolCalls as AgentChatResult['toolCalls'],
              workflowDiff: parsed.data?.workflowDiff as AgentChatResult['workflowDiff'],
              workflow: parsed.data?.workflow as AgentChatResult['workflow'],
            })
          } else if (parsed.type === 'error') {
            throw new Error((parsed.data?.error as string) || '对话出错')
          } else if (parsed.type === 'aborted') {
            // 后端主动取消，视为正常结束
            doneEmitted = true
            callbacks?.onDone?.({})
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
