/**
 * useGenerateStream — 流式生成工作流。
 *
 * 只负责 SSE 流的建立和数据解析。
 * conversation 状态由 page.tsx 外部管理，不在 hook 内操作。
 *
 * SSE 事件：
 * - workflow: 工作流数据（画布立即更新）
 * - chunk: 解释文本片段（逐块推送）
 * - done: 完成
 * - error: 错误
 */

import { useCallback, useRef } from 'react'
import type { WorkflowDefinition } from '@/lib/workflows'
import { useExecutionStore } from '@/stores/execution'
import { useConversationStore } from '@/stores/conversation'

interface GenerateStreamCallbacks {
  onWorkflow?: (workflow: WorkflowDefinition, generationTime: number) => void
  onChunk?: (text: string) => void
  onDone?: (totalTime: number) => void
  onError?: (error: string) => void
}

export function useGenerateStream() {
  const abortControllerRef = useRef<AbortController | null>(null)

  const generate = useCallback(async (prompt: string, callbacks?: GenerateStreamCallbacks) => {
    const apiBase = process.env.NEXT_PUBLIC_API_BASE || 'http://localhost:8500'

    abortControllerRef.current?.abort()
    const abortController = new AbortController()
    abortControllerRef.current = abortController

    try {
      const response = await fetch(`${apiBase}/api/v1/workflows/generate/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt }),
        signal: abortController.signal,
      })

      if (!response.ok) throw new Error(`请求失败 (${response.status})`)
      if (!response.body) throw new Error('无响应体')

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (!line.trim() || !line.startsWith('data: ')) continue
          const data = line.substring(6).trim()
          if (data === '[DONE]') continue

          try {
            const event = JSON.parse(data) as { type: string; data: Record<string, unknown> }
            switch (event.type) {
              case 'workflow': {
                const wf = event.data.workflow as WorkflowDefinition
                const genTime = event.data.generationTime as number
                console.log('[useGenerateStream] workflow event:', wf.name, 'nodes:', wf.nodes?.length, 'edges:', wf.edges?.length)
                // 画布立即更新
                useExecutionStore.getState().setWorkflow(wf)
                useExecutionStore.getState().setWorkflows((c) => [wf, ...c.filter((i) => i.id !== wf.id)])
                callbacks?.onWorkflow?.(wf, genTime)
                break
              }
              case 'step:started': {
                const conv = useConversationStore.getState()
                const existing = conv.generationSteps.find((s) => s.stepId === event.data.stepId)
                if (!existing) {
                  conv.setGenerationSteps([
                    ...conv.generationSteps,
                    {
                      stepId: event.data.stepId as string,
                      label: event.data.label as string,
                      description: event.data.description as string,
                      status: 'running',
                    },
                  ])
                } else {
                  conv.updateGenerationStep(event.data.stepId as string, { status: 'running' })
                }
                break
              }
              case 'step:completed': {
                const conv = useConversationStore.getState()
                conv.updateGenerationStep(event.data.stepId as string, {
                  status: (event.data.status as string) === 'error' ? 'error' : 'completed',
                  detail: event.data.detail as string | undefined,
                  error: event.data.error as string | undefined,
                })
                break
              }
              case 'chunk': {
                callbacks?.onChunk?.(event.data.text as string)
                break
              }
              case 'done': {
                callbacks?.onDone?.(event.data.totalTime as number)
                break
              }
              case 'error': {
                throw new Error(event.data.error as string)
              }
            }
          } catch (parseErr) {
            if (parseErr instanceof Error && parseErr.message !== 'Unexpected end of JSON input') {
              throw parseErr
            }
          }
        }
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      const errMsg = error instanceof Error ? error.message : '生成工作流失败'
      callbacks?.onError?.(errMsg)
    }
  }, [])

  const cancel = useCallback(() => {
    abortControllerRef.current?.abort()
  }, [])

  return { generate, cancel }
}
