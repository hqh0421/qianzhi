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
import { cancelWorkflowRun as cancelWorkflowRunRequest, type WorkflowRun } from '@/lib/workflows'
import { useExecutionStore } from '@/stores/execution'

type BlockRunStatus = 'success' | 'error' | 'skipped'

interface ExecutionStartedData {
  executionId: string
  workflowId: string
  startTime?: string
}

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
  workflowName?: string
  status?: string
  success: boolean
  output: unknown
  duration: number
  model?: string
  tokens?: number
  createdAt?: string
  traceSpans?: WorkflowRun['traceSpans']
  traceSummary?: WorkflowRun['traceSummary']
  approvalId?: string | null
  approvalStatus?: WorkflowRun['approvalStatus']
  approvalRequest?: WorkflowRun['approvalRequest']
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
    executionOrder?: number
  }>
}

interface ExecutionErrorData {
  executionId: string
  workflowId: string
  error: string
  duration: number
}

interface WorkflowStreamCallbacks {
  onExecutionStarted?: (data: ExecutionStartedData) => void
  onBlockStarted?: (data: BlockStartedData) => void
  onBlockCompleted?: (data: BlockCompletedData) => void
  onBlockError?: (data: BlockErrorData) => void
  onExecutionCompleted?: (data: ExecutionCompletedData) => void
  onExecutionError?: (data: ExecutionErrorData) => void
}

interface ExecuteStreamOptions {
  workflowId: string
  inputs: Record<string, unknown>
  nodeId?: string
  workflowSnapshot?: Record<string, unknown>
  pinnedStepOutputs?: Record<string, string>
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
          case 'execution:started':
            await callbacks.onExecutionStarted?.(event.data as ExecutionStartedData)
            break
          case 'block:started':
            await callbacks.onBlockStarted?.(event.data as BlockStartedData)
            break
          case 'block:completed':
            await callbacks.onBlockCompleted?.(event.data as BlockCompletedData)
            break
          case 'block:error':
            await callbacks.onBlockError?.(event.data as BlockErrorData)
            break
          case 'block:skipped':
            await callbacks.onBlockCompleted?.(event.data as BlockCompletedData)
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
    const { workflowId, inputs, nodeId, workflowSnapshot, pinnedStepOutputs, callbacks = {} } = options
    const input = JSON.stringify(inputs)

    // 取消之前的流
    abortControllerRef.current?.abort()
    const abortController = new AbortController()
    abortControllerRef.current = abortController

    const store = useExecutionStore.getState()
    store.setIsRunningWorkflow(!nodeId)
    store.setIsRunningNode(!!nodeId)
    store.setWorkflowError('')
    // 清除上次着色，准备实时着色
    store.clearRunPath()

    // 实时进度追踪 ID，用于 onBlockStarted 时初始化 workflowRun
    const liveExecutionId = `exec_${Date.now()}`
    const pendingRun: WorkflowRun = {
      id: liveExecutionId,
      workflowId,
      workflowName: store.workflow?.name || '',
      status: 'pending',
      input,
      output: '',
      steps: [],
      currentStep: null,
      progress: { total: 0, succeeded: 0, failed: 0, skipped: 0 },
      model: '',
      tokens: 0,
      durationMs: 0,
      createdAt: new Date().toISOString(),
    }
    useExecutionStore.setState((state) => ({
      workflowRun: pendingRun,
      selectedRunId: liveExecutionId,
      workflowRuns: [pendingRun, ...state.workflowRuns.filter((run) => run.id !== liveExecutionId)],
    }))

    try {
      const body: Record<string, unknown> = { workflowId, inputs }
      if (nodeId) body.nodeId = nodeId
      if (nodeId && workflowSnapshot) body.workflowSnapshot = workflowSnapshot
      if (nodeId && pinnedStepOutputs && Object.keys(pinnedStepOutputs).length) body.pinnedStepOutputs = pinnedStepOutputs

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
        onExecutionStarted: (data) => {
          const state = useExecutionStore.getState()
          const currentRun = state.workflowRun || pendingRun
          const startedRun: WorkflowRun = {
            ...currentRun,
            id: data.executionId,
            workflowId: data.workflowId || workflowId,
            status: 'running',
            createdAt: data.startTime || currentRun.createdAt,
          }
          useExecutionStore.setState({
            workflowRun: startedRun,
            selectedRunId: startedRun.id,
            workflowRuns: [
              startedRun,
              ...state.workflowRuns.filter((run) => run.id !== liveExecutionId && run.id !== startedRun.id),
            ],
          })
        },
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
            executionOrder: data.executionOrder,
          }
          if (currentRun) {
            const existingIndex = currentRun.steps.findIndex((step) => (
              step.nodeId === data.blockId && step.executionOrder === data.executionOrder
            ))
            const nextSteps = existingIndex >= 0
              ? currentRun.steps.map((step, index) => index === existingIndex ? runningStep : step)
              : [...currentRun.steps, runningStep]
            useExecutionStore.setState({
              lastRunPath: newMap,
              workflowRun: {
                ...currentRun,
                id: data.executionId || currentRun.id,
                status: 'running',
                currentStep: data.blockId,
                steps: nextSteps,
                progress: {
                  total: Math.max(currentRun.progress?.total || 0, data.executionOrder + 1),
                  succeeded: currentRun.progress?.succeeded || 0,
                  failed: currentRun.progress?.failed || 0,
                  skipped: currentRun.progress?.skipped || 0,
                },
              } as WorkflowRun,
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
                workflowName: store.workflow?.name || '',
                model: '',
                tokens: 0,
                durationMs: 0,
                createdAt: new Date().toISOString(),
                currentStep: data.blockId,
                steps: [runningStep],
              } as WorkflowRun,
            })
          }
        },
        onBlockCompleted: (data) => {
          // 对齐 Sim：节点执行成功时着色为 success
          const state = useExecutionStore.getState()
          const newMap = new Map(state.lastRunPath)
          const isSkipped = (data as BlockCompletedData & { status?: string }).status === 'skipped'
          newMap.set(data.blockId, isSkipped ? 'skipped' : 'success')
          // 实时更新运行步骤状态
          const currentRun = state.workflowRun
          if (currentRun) {
            const updatedSteps = currentRun.steps.map((s) =>
              s.nodeId === data.blockId && s.executionOrder === data.executionOrder
                ? { ...s, status: isSkipped ? 'skipped' as const : 'succeeded' as const, output: String(data.output || ''), durationMs: data.durationMs || 0 }
                : s,
            )
            useExecutionStore.setState({
              lastRunPath: newMap,
              workflowRun: {
                ...currentRun,
                steps: updatedSteps,
                progress: {
                  total: Math.max(currentRun.progress?.total || 0, updatedSteps.length),
                  succeeded: updatedSteps.filter((step) => step.status === 'succeeded').length,
                  failed: updatedSteps.filter((step) => step.status === 'failed').length,
                  skipped: updatedSteps.filter((step) => step.status === 'skipped').length,
                },
              },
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
              s.nodeId === data.blockId && s.executionOrder === data.executionOrder
                ? { ...s, status: 'failed' as const, error: data.error || '', durationMs: data.durationMs || 0 }
                : s,
            )
            useExecutionStore.setState({
              lastRunPath: newMap,
              workflowRun: {
                ...currentRun,
                currentStep: data.blockId,
                steps: updatedSteps,
                progress: {
                  total: Math.max(currentRun.progress?.total || 0, updatedSteps.length),
                  succeeded: updatedSteps.filter((step) => step.status === 'succeeded').length,
                  failed: updatedSteps.filter((step) => step.status === 'failed').length,
                  skipped: updatedSteps.filter((step) => step.status === 'skipped').length,
                },
              },
            })
          } else {
            useExecutionStore.setState({ lastRunPath: newMap })
          }
        },
        onExecutionCompleted: (data) => {
          const store = useExecutionStore.getState()
          store.setIsRunningWorkflow(false)
          store.setIsRunningNode(false)
          const finalSteps = (data.steps || []).map((step, index) => ({
            nodeId: step.nodeId,
            title: step.title,
            type: step.type as WorkflowRun['steps'][number]['type'],
            status: step.status as WorkflowRun['steps'][number]['status'],
            output: step.output,
            durationMs: step.durationMs,
            inputs: step.inputs || {},
            outputs: step.outputs || {},
            error: step.error || '',
            tokens: step.tokens || 0,
            inputTokens: step.inputTokens || 0,
            outputTokens: step.outputTokens || 0,
            startedAt: step.startedAt || '',
            executionOrder: step.executionOrder ?? index,
          }))
          const run: WorkflowRun = {
            id: data.executionId,
            workflowId: data.workflowId,
            workflowName: data.workflowName || store.workflow?.name || '',
            status: data.status === 'waiting_approval'
              ? 'waiting_approval'
              : data.success && data.status !== 'failed' ? 'succeeded' : 'failed',
            input,
            output: typeof data.output === 'string' ? data.output : JSON.stringify(data.output || ''),
            model: data.model || '',
            tokens: data.tokens || 0,
            durationMs: data.duration,
            createdAt: data.createdAt || new Date().toISOString(),
            currentStep: null,
            progress: {
              total: finalSteps.length,
              succeeded: finalSteps.filter((step) => step.status === 'succeeded').length,
              failed: finalSteps.filter((step) => step.status === 'failed').length,
              skipped: finalSteps.filter((step) => step.status === 'skipped').length,
            },
            steps: finalSteps,
            traceSpans: data.traceSpans,
            traceSummary: data.traceSummary,
            approvalId: data.approvalId,
            approvalStatus: data.approvalStatus,
            approvalRequest: data.approvalRequest,
          }
          const blockPath = new Map<string, BlockRunStatus>()
          finalSteps.forEach((step) => {
            blockPath.set(step.nodeId, step.status === 'succeeded' ? 'success' : step.status === 'skipped' ? 'skipped' : 'error')
          })
          useExecutionStore.setState((state) => ({
            workflowRun: run,
            selectedRunId: run.id,
            workflowRuns: [run, ...state.workflowRuns.filter((item) => item.id !== run.id && item.id !== liveExecutionId)],
            lastRunPath: blockPath,
          }))
          void useExecutionStore.getState().loadWorkflowRuns(workflowId)
          callbacks.onExecutionCompleted?.(data)
        },
        onExecutionError: (data) => {
          const store = useExecutionStore.getState()
          store.setIsRunningWorkflow(false)
          store.setIsRunningNode(false)
          store.setWorkflowError(data.error)
          useExecutionStore.setState((state) => {
            const currentRun = state.workflowRun || pendingRun
            const failedSteps = currentRun.steps.map((step) => (
              step.status === 'running'
                ? { ...step, status: 'failed' as const, error: step.error || data.error }
                : step
            ))
            const failedRun: WorkflowRun = {
              ...currentRun,
              id: data.executionId || currentRun.id,
              workflowId: data.workflowId || workflowId,
              status: 'failed',
              durationMs: data.duration,
              currentStep: null,
              steps: failedSteps,
              progress: {
                total: failedSteps.length,
                succeeded: failedSteps.filter((step) => step.status === 'succeeded').length,
                failed: failedSteps.filter((step) => step.status === 'failed').length,
                skipped: failedSteps.filter((step) => step.status === 'skipped').length,
              },
            }
            return {
              workflowRun: failedRun,
              selectedRunId: failedRun.id,
              workflowRuns: [
                failedRun,
                ...state.workflowRuns.filter((item) => item.id !== failedRun.id && item.id !== liveExecutionId),
              ],
            }
          })
          callbacks.onExecutionError?.(data)
        },
      })
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') {
        // A user-initiated stop must leave a visible terminal state. Previously
        // the UI merely closed the stream, leaving the optimistic run stuck in
        // “running”/“pending” until a refresh.
        useExecutionStore.setState((state) => {
          const currentRun = state.workflowRun || pendingRun
          const stoppedSteps = currentRun.steps.map((step) => (
            step.status === 'running'
              ? { ...step, status: 'cancelled' as const, error: '用户已停止运行' }
              : step
          ))
          return {
            workflowRun: {
              ...currentRun,
              status: 'cancelled',
              currentStep: null,
              steps: stoppedSteps,
              progress: {
                total: stoppedSteps.length,
                succeeded: stoppedSteps.filter((step) => step.status === 'succeeded').length,
                failed: stoppedSteps.filter((step) => step.status === 'failed').length,
                skipped: stoppedSteps.filter((step) => step.status === 'skipped').length,
              },
            },
          }
        })
        return
      }
      const store = useExecutionStore.getState()
      store.setIsRunningWorkflow(false)
      store.setIsRunningNode(false)
      const message = error instanceof Error ? error.message : 'SSE 流式执行失败'
      store.setWorkflowError(message)
      useExecutionStore.setState((state) => {
        const currentRun = state.workflowRun || pendingRun
        const failedRun: WorkflowRun = {
          ...currentRun,
          status: 'failed',
          currentStep: null,
          steps: currentRun.steps.map((step) => (
            step.status === 'running' ? { ...step, status: 'failed' as const, error: step.error || message } : step
          )),
        }
        return {
          workflowRun: failedRun,
          workflowRuns: [failedRun, ...state.workflowRuns.filter((item) => item.id !== failedRun.id)],
        }
      })
    }
  }, [])

  const cancel = useCallback(() => {
    const store = useExecutionStore.getState()
    store.setIsRunningWorkflow(false)
    store.setIsRunningNode(false)
    const runId = store.workflowRun?.id
    if (runId?.startsWith('wfr_')) {
      void cancelWorkflowRunRequest(runId)
        .catch(() => undefined)
        .finally(() => abortControllerRef.current?.abort())
      return
    }
    abortControllerRef.current?.abort()
  }, [])

  return { execute, cancel }
}
