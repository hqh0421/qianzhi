/**
 * useWorkflowStream — 对齐 Sim 的 useExecutionStream。
 *
 * 通过 SSE 接收后端逐节点推送的 block:started / block:completed / block:error 事件，
 * 实时更新 executionStore 的 lastRunPath，实现节点按顺序逐个着色。
 *
 * 复用 Sim 的核心模式：
 * - fetch + response.body.getReader() 读取 SSE 流
 * - 按 \n\n 分割事件
 * - JSON.parse 解析后 dispatch 到 store
 */

import { useCallback, useRef } from 'react'
import { csrfHeaders } from '@/lib/api'
import { directStreamApiUrl } from '@/lib/api-config'
import { useExecutionStore } from '@/stores/execution'

type BlockRunStatus = 'success' | 'error'

interface BlockStartedData {
  executionId: string
  blockId: string
  blockName: string
  blockType: string
  executionOrder: number
}

interface BlockCompletedData {
  executionId: string
  blockId: string
  blockName: string
  blockType: string
  output: unknown
  durationMs: number
  executionOrder: number
}

interface BlockErrorData {
  executionId: string
  blockId: string
  blockName: string
  blockType: string
  error: string
  durationMs: number
  executionOrder: number
}

interface ExecutionCompletedData {
  executionId: string
  workflowId: string
  success: boolean
  output: unknown
  duration: number
  tokens?: number
  createdAt?: string
  steps?: Array<{
    nodeId: string
    title: string
    type: string
    status: string
    output: string
    durationMs: number
    inputs?: Record<string, unknown>
    outputs?: Record<string, unknown>
    error?: string
    tokens?: number
    inputTokens?: number
    outputTokens?: number
    startedAt?: string
  }>
}

interface ExecutionErrorData {
  executionId: string
  workflowId: string
  error: string
  duration: number
}

interface WorkflowStreamCallbacks {
  onBlockStarted?: (data: BlockStartedData) => void
  onBlockCompleted?: (data: BlockCompletedData) => void
  onBlockError?: (data: BlockErrorData) => void
  onExecutionCompleted?: (data: ExecutionCompletedData) => void
  onExecutionError?: (data: ExecutionErrorData) => void
}

interface ExecuteStreamOptions {
  workflowId: string
  input: string
  nodeId?: string
  callbacks?: WorkflowStreamCallbacks
}

// 复用 Sim 的 SSE 解析模式：读流 + 按 \n\n 分割 + JSON.parse
async function processSSEStream(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  callbacks: WorkflowStreamCallbacks,
): Promise<void> {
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
        const event = JSON.parse(data) as { type: string; data: unknown }
        switch (event.type) {
          case 'block:started':
            await callbacks.onBlockStarted?.(event.data as BlockStartedData)
            break
          case 'block:completed':
            await callbacks.onBlockCompleted?.(event.data as BlockCompletedData)
            break
          case 'block:error':
            await callbacks.onBlockError?.(event.data as BlockErrorData)
            break
          case 'execution:completed':
            await callbacks.onExecutionCompleted?.(event.data as ExecutionCompletedData)
            break
          case 'execution:error':
            await callbacks.onExecutionError?.(event.data as ExecutionErrorData)
            break
        }
      } catch {
        // 忽略解析错误
      }
    }
  }
}

export function useWorkflowStream() {
  const abortControllerRef = useRef<AbortController | null>(null)

  const execute = useCallback(async (options: ExecuteStreamOptions) => {
    const { workflowId, input, nodeId, callbacks = {} } = options

    // 取消之前的流
    abortControllerRef.current?.abort()
    const abortController = new AbortController()
    abortControllerRef.current = abortController

    const store = useExecutionStore.getState()
    store.setIsRunningWorkflow(!nodeId)
    store.setIsRunningNode(!!nodeId)
    store.setWorkflowError('')
    store.setWorkflowRun(null)
    // 清除上次着色，准备实时着色
    store.clearRunPath()

    // 实时进度追踪 ID，用于 onBlockStarted 时初始化 workflowRun
    const liveExecutionId = `exec_${Date.now()}`

    try {
      const body: Record<string, unknown> = { workflowId, input }
      if (nodeId) body.nodeId = nodeId

      const response = await fetch(directStreamApiUrl('/workflows/run/stream'), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          ...csrfHeaders(),
          ...(localStorage.getItem('qianzhi_auth_token') ? { Authorization: `Bearer ${localStorage.getItem('qianzhi_auth_token')!}` } : {}),
          ...(localStorage.getItem('qianzhi_workspace_id') ? { 'X-Workspace-ID': localStorage.getItem('qianzhi_workspace_id')! } : {}),
        },
        body: JSON.stringify(body),
        signal: abortController.signal,
        credentials: 'include',
      })

      if (!response.ok) {
        throw new Error(`SSE 请求失败 (${response.status})`)
      }
      if (!response.body) {
        throw new Error('无响应体')
      }

      const reader = response.body.getReader()

      await processSSEStream(reader, {
        onBlockStarted: (data) => {
          // 对齐 Sim：节点开始执行时着色为 running
          const state = useExecutionStore.getState()
          const newMap = new Map(state.lastRunPath)
          newMap.set(data.blockId, 'running' as BlockRunStatus)
          // 实时追加运行步骤（进度条 + 日志面板）
          const currentRun = state.workflowRun
          const runningStep = {
            nodeId: data.blockId,
            title: data.blockName,
            type: data.blockType,
            status: 'running',
            output: '',
            durationMs: 0,
            inputs: {},
            outputs: {},
            error: '',
            tokens: 0,
            inputTokens: 0,
            outputTokens: 0,
            startedAt: new Date().toISOString(),
          }
          if (currentRun) {
            useExecutionStore.setState({
              lastRunPath: newMap,
              workflowRun: { ...currentRun, steps: [...currentRun.steps, runningStep] } as any,
            })
          } else {
            useExecutionStore.setState({
              lastRunPath: newMap,
              workflowRun: {
                id: data.executionId || liveExecutionId,
                workflowId,
                status: 'running',
                input: input,
                output: '',
                tokens: 0,
                durationMs: 0,
                createdAt: new Date().toISOString(),
                steps: [runningStep],
              } as any,
            })
          }
        },
        onBlockCompleted: (data) => {
          // 对齐 Sim：节点执行成功时着色为 success
          const state = useExecutionStore.getState()
          const newMap = new Map(state.lastRunPath)
          newMap.set(data.blockId, 'success')
          // 实时更新运行步骤状态
          const currentRun = state.workflowRun
          if (currentRun) {
            const updatedSteps = currentRun.steps.map((s) =>
              s.nodeId === data.blockId
                ? { ...s, status: 'succeeded', output: String(data.output || ''), durationMs: data.durationMs || 0 }
                : s,
            )
            useExecutionStore.setState({
              lastRunPath: newMap,
              workflowRun: { ...currentRun, steps: updatedSteps } as any,
            })
          } else {
            useExecutionStore.setState({ lastRunPath: newMap })
          }
        },
        onBlockError: (data) => {
          // 对齐 Sim：节点执行失败时着色为 error
          const state = useExecutionStore.getState()
          const newMap = new Map(state.lastRunPath)
          newMap.set(data.blockId, 'error')
          // 实时更新运行步骤状态
          const currentRun = state.workflowRun
          if (currentRun) {
            const updatedSteps = currentRun.steps.map((s) =>
              s.nodeId === data.blockId
                ? { ...s, status: 'failed', error: data.error || '', durationMs: data.durationMs || 0 }
                : s,
            )
            useExecutionStore.setState({
              lastRunPath: newMap,
              workflowRun: { ...currentRun, steps: updatedSteps } as any,
            })
          } else {
            useExecutionStore.setState({ lastRunPath: newMap })
          }
        },
        onExecutionCompleted: (data) => {
          const store = useExecutionStore.getState()
          store.setIsRunningWorkflow(false)
          store.setIsRunningNode(false)
          // 用最终 steps 更新 workflowRun
          if (data.steps) {
            const run = {
              id: data.executionId,
              workflowId: data.workflowId,
              status: data.success ? 'completed' : 'failed',
              input: input,
              output: typeof data.output === 'string' ? data.output : JSON.stringify(data.output || ''),
              tokens: data.tokens || 0,
              durationMs: data.duration,
              createdAt: data.createdAt || new Date().toISOString(),
              steps: data.steps.map((s) => ({
                nodeId: s.nodeId,
                title: s.title,
                type: s.type,
                status: s.status,
                output: s.output,
                durationMs: s.durationMs,
                inputs: s.inputs || {},
                outputs: s.outputs || {},
                error: s.error || '',
                tokens: s.tokens || 0,
                inputTokens: s.inputTokens || 0,
                outputTokens: s.outputTokens || 0,
                startedAt: s.startedAt || '',
              })),
            }
            store.setWorkflowRun(run as any)
          }
          callbacks.onExecutionCompleted?.(data)
        },
        onExecutionError: (data) => {
          const store = useExecutionStore.getState()
          store.setIsRunningWorkflow(false)
          store.setIsRunningNode(false)
          store.setWorkflowError(data.error)
          callbacks.onExecutionError?.(data)
        },
      })
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return
      const store = useExecutionStore.getState()
      store.setIsRunningWorkflow(false)
      store.setIsRunningNode(false)
      store.setWorkflowError(error instanceof Error ? error.message : 'SSE 流式执行失败')
    }
  }, [])

  const cancel = useCallback(() => {
    abortControllerRef.current?.abort()
    const store = useExecutionStore.getState()
    store.setIsRunningWorkflow(false)
    store.setIsRunningNode(false)
  }, [])

  return { execute, cancel }
}
