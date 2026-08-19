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
import { csrfHeaders } from '@/lib/api'
import { directStreamApiUrl } from '@/lib/api-config'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff } from '@/lib/workflows'
import { useConversationStore } from '@/stores/conversation'

interface GenerateStreamCallbacks {
  onWorkflow?: (workflow: WorkflowDefinition, generationTime: number, meta?: GenerateWorkflowMeta) => void | Promise<void>
  onChunk?: (text: string) => void | Promise<void>
  onDone?: (totalTime: number, meta?: GenerateDoneMeta) => void | Promise<void>
  onError?: (error: string) => void | Promise<void>
}

interface GenerateStreamOptions {
  workflowId?: string | null
  /** Client-only state scope. Never sent to the backend. */
  contextKey?: string
  mode?: 'generate' | 'edit'
  requestBody?: Record<string, unknown>
  attachments?: Array<{ id: string; url: string; name: string; size: number; contentType: string }>
}

interface GenerateWorkflowMeta {
  conversationId?: string
  workflowDiff?: WorkflowDiff
  toolCalls?: WorkflowCopilotToolCall[]
  workflowPreviewId?: string
  workflowPreview?: Record<string, unknown>
  status?: string
}

interface GenerateDoneMeta {
  conversationId?: string
  workflowPreviewId?: string
  workflowPreview?: Record<string, unknown>
  status?: string
}

export function useGenerateStream() {
  const abortControllersRef = useRef<Map<string, AbortController>>(new Map())

  const generate = useCallback(async (prompt: string, callbacks?: GenerateStreamCallbacks, options?: GenerateStreamOptions) => {
    const contextKey = options?.contextKey || 'default'
    abortControllersRef.current.get(contextKey)?.abort()
    const abortController = new AbortController()
    abortControllersRef.current.set(contextKey, abortController)

    const backendStreamPath = options?.mode === 'edit' && options.workflowId
      ? `/workflows/${options.workflowId}/copilot/edit/stream`
      : '/workflows/generate/stream'
    // 工作流助手 SSE 强制由浏览器直连 FastAPI。不要回退同源 Next
    // 代理，否则代理缓冲会重新制造“卡在读取上下文”的假象。
    const url = directStreamApiUrl(backendStreamPath)

    try {
      const requestBody = options?.requestBody || { prompt, workflowId: options?.workflowId || undefined }
      // The workflow ID belongs in the edit-stream URL.  Its request schema
      // deliberately forbids extra fields, so never forward workflowId in the
      // JSON body when calling that endpoint.
      const { workflowId: _workflowId, ...editRequestBody } = requestBody
      const requestPayload = {
        ...(options?.mode === 'edit' ? editRequestBody : requestBody),
        ...(options?.attachments?.length ? { attachments: options.attachments } : {}),
      }
      const response = await fetch(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          ...csrfHeaders(),
          ...(localStorage.getItem('qianzhi_auth_token') ? { Authorization: `Bearer ${localStorage.getItem('qianzhi_auth_token')!}` } : {}),
          ...(localStorage.getItem('qianzhi_workspace_id') ? { 'X-Workspace-ID': localStorage.getItem('qianzhi_workspace_id')! } : {}),
        },
        body: JSON.stringify(requestPayload),
        signal: abortController.signal,
        credentials: 'include',
      })
      if (!response.ok) throw new Error(`请求失败 (${response.status})`)
      if (!response.body) throw new Error('无响应体')

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let doneEmitted = false

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        if (process.env.NODE_ENV === 'development') {
          console.debug('[useGenerateStream] raw chunk bytes:', value?.byteLength || 0)
        }
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split(/\r?\n\r?\n/)
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (!line.trim() || !line.startsWith('data: ')) continue
          const data = line.substring(6).trim()
          if (data === '[DONE]') continue

          try {
            const event = JSON.parse(data) as { type: string; data: Record<string, unknown> }
            // 仅开发环境打印 activity 事件，方便调试 SSE 数据流
            if (process.env.NODE_ENV === 'development' && (event.type === 'activity' || event.type === 'heartbeat' || event.type === 'subagent:started' || event.type === 'subagent:tool_started')) {
              console.log('[SSE]', event.type, event.data?.title || event.data?.name || '')
            }
            if (process.env.NODE_ENV === 'development' && (
              event.type === 'steps:init' ||
              event.type.startsWith('step:') ||
              event.type === 'activity' ||
              event.type === 'heartbeat'
            )) {
              console.debug('[useGenerateStream] event:', event.type, event.data)
            }

            switch (event.type) {
              case 'steps:init': {
                const steps = (event.data.steps as Array<Record<string, unknown>> | undefined) || []
                const normalized = steps.map((step) => ({
                  stepId: String(step.stepId || ''),
                  label: String(step.label || ''),
                  description: String(step.description || ''),
                  status: (step.status as 'pending' | 'running' | 'completed' | 'error') || 'pending',
                  detail: typeof step.detail === 'string' ? step.detail : undefined,
                  error: typeof step.error === 'string' ? step.error : undefined,
                }))
                useConversationStore.getState().setGenerationSteps(normalized, contextKey)
                break
              }
              case 'workflow': {
                const wf = event.data.workflow as WorkflowDefinition
                const genTime = event.data.generationTime as number
                if (process.env.NODE_ENV === 'development') {
                  console.log('[useGenerateStream] workflow event:', wf.name, 'nodes:', wf.nodes?.length, 'edges:', wf.edges?.length)
                }
                await callbacks?.onWorkflow?.(wf, genTime, {
                  conversationId: event.data.conversationId as string | undefined,
                  workflowDiff: event.data.workflowDiff as WorkflowDiff | undefined,
                  toolCalls: event.data.toolCalls as WorkflowCopilotToolCall[] | undefined,
                  workflowPreviewId: event.data.workflowPreviewId as string | undefined,
                  workflowPreview: event.data.workflowPreview as Record<string, unknown> | undefined,
                  status: event.data.status as string | undefined,
                })
                break
              }
              case 'step:started': {
                const conv = useConversationStore.getState()
                const snapshot = conv.getContextSnapshot(contextKey)
                const existing = snapshot.generationSteps.find((s) => s.stepId === event.data.stepId)
                if (!existing) {
                  conv.setGenerationSteps([
                    ...snapshot.generationSteps,
                    {
                      stepId: event.data.stepId as string,
                      label: event.data.label as string,
                      description: event.data.description as string,
                      status: 'running',
                    },
                  ], contextKey)
                } else {
                  conv.updateGenerationStep(event.data.stepId as string, { status: 'running' }, contextKey)
                }
                break
              }
              case 'step:updated': {
                const conv = useConversationStore.getState()
                conv.upsertGenerationStep({
                  stepId: event.data.stepId as string,
                  label: (event.data.label as string) || '',
                  description: (event.data.description as string) || '',
                  status: (event.data.status as 'pending' | 'running' | 'completed' | 'error') || 'running',
                  detail: event.data.detail as string | undefined,
                  error: event.data.error as string | undefined,
                }, contextKey)
                break
              }
              case 'step:completed': {
                const conv = useConversationStore.getState()
                conv.updateGenerationStep(event.data.stepId as string, {
                  status: (event.data.status as string) === 'error' ? 'error' : 'completed',
                  detail: event.data.detail as string | undefined,
                  error: event.data.error as string | undefined,
                }, contextKey)
                break
              }
              case 'activity': {
                const conv = useConversationStore.getState()
                conv.appendGenerationActivity({
                  title: (event.data.title as string) || '处理中',
                  detail: (event.data.detail as string) || '',
                  kind: ((event.data.kind as string) || 'info') as 'start' | 'info' | 'analysis' | 'success' | 'error' | 'heartbeat',
                  stepId: (event.data.stepId as string) || undefined,
                  timestamp: Number(event.data.timestamp || Date.now()),
                }, contextKey)
                break
              }
              case 'heartbeat': {
                const conv = useConversationStore.getState()
                conv.updateGenerationStep(event.data.stepId as string, {
                  detail: event.data.message as string | undefined,
                  status: 'running',
                }, contextKey)
                break
              }
              case 'subagent:started': {
                const conv = useConversationStore.getState()
                conv.appendGenerationActivity({
                  title: `启动 ${event.data.name} 子智能体`,
                  detail: String(event.data.task || ''),
                  kind: 'subagent',
                  timestamp: Date.now(),
                }, contextKey)
                break
              }
              case 'subagent:model_step': {
                const conv = useConversationStore.getState()
                const toolCalls = (event.data.toolCalls as string[]) || []
                let detail = `第 ${event.data.step}/${event.data.maxSteps} 步`
                if (toolCalls.length) detail += `，调用: ${toolCalls.join(', ')}`
                conv.appendGenerationActivity({
                  title: `${event.data.name} 分析中`,
                  detail,
                  kind: 'subagent',
                  timestamp: Date.now(),
                }, contextKey)
                break
              }
              case 'subagent:tool_started': {
                const conv = useConversationStore.getState()
                conv.appendGenerationActivity({
                  title: `${event.data.name} 调用 ${event.data.tool}`,
                  detail: '正在执行...',
                  kind: 'tool',
                  timestamp: Date.now(),
                }, contextKey)
                break
              }
              case 'subagent:tool_completed': {
                const conv = useConversationStore.getState()
                const ok = Boolean(event.data.ok)
                conv.appendGenerationActivity({
                  title: `${event.data.tool} ${ok ? '完成' : '失败'}`,
                  detail: String(event.data.summary || `${event.data.tool} 已${ok ? '成功' : '失败'}`),
                  kind: ok ? 'success' : 'error',
                  timestamp: Date.now(),
                }, contextKey)
                break
              }
              case 'subagent:completed': {
                const conv = useConversationStore.getState()
                const ok = Boolean(event.data.ok)
                conv.appendGenerationActivity({
                  title: `${event.data.name} 子智能体${ok ? '完成' : '失败'}`,
                  detail: `执行了 ${event.data.toolCallCount} 个工具，耗时 ${event.data.durationMs}ms`,
                  kind: ok ? 'success' : 'error',
                  timestamp: Date.now(),
                }, contextKey)
                break
              }
              case 'chunk': {
                await callbacks?.onChunk?.(event.data.text as string)
                break
              }
              case 'done': {
                doneEmitted = true
                await callbacks?.onDone?.(event.data.totalTime as number, {
                  conversationId: event.data.conversationId as string | undefined,
                  workflowPreviewId: event.data.workflowPreviewId as string | undefined,
                  workflowPreview: event.data.workflowPreview as Record<string, unknown> | undefined,
                  status: event.data.status as string | undefined,
                })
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
      buffer += decoder.decode()
      if (!doneEmitted) await callbacks?.onDone?.(0)
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      const errMsg = error instanceof Error ? error.message : '生成工作流失败'
      await callbacks?.onError?.(errMsg)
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

  return { generate, cancel }
}
