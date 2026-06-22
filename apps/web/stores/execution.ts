/**
 * Execution Store（运行状态管理）。
 * 对齐 Sim 的执行状态管理：
 * - lastRunPath / lastRunEdges：执行完成后记录每个节点/连线的结果，刷新后仍保持着色
 * - loadWorkflowRunDetail：加载历史运行记录时也恢复节点着色
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { WorkflowDefinition, WorkflowRun, WorkflowRunDetail } from '@/lib/workflows'
import { fetchWorkflowRuns, fetchWorkflowRunDetail } from '@/lib/workflows'
import { getBlock } from '@/blocks/registry'
import { apiPost } from '@/lib/api'
import { useToastStore } from './toast'

// ── API 错误消息映射 ──
type ApiErrorPayload = { error?: string; detail?: string; message?: string }

function getApiErrorMessage(data: ApiErrorPayload | null | undefined, fallback: string) {
  const raw = data?.error || data?.detail || data?.message || fallback
  if (/sourceHandle/i.test(raw)) {
    return '工作流连线配置不完整：条件分支或循环节点的出口没有指定分支。请检查相关节点的下游连线，分别连接到"是/否"或"继续/完成"等出口后再运行。'
  }
  if (/unexpected|failed to fetch|networkerror/i.test(raw)) {
    return '工作流运行失败：服务响应异常或网络连接中断，请稍后重试；如果仍失败，请检查后端服务和节点配置。'
  }
  return raw
}

function getCaughtErrorMessage(error: unknown, fallback: string) {
  if (error instanceof DOMException && error.name === 'AbortError') return '请求超时，请稍后重试。'
  if (error instanceof Error) return getApiErrorMessage({ error: error.message }, fallback)
  return fallback
}

// ── 对齐 Sim：从运行步骤构建节点/连线执行结果 Map ──
type BlockRunStatus = 'running' | 'success' | 'error'
type EdgeRunStatus = 'success' | 'error'
type WorkflowInputValues = Record<string, string>

function serializeWorkflowInput(values: WorkflowInputValues) {
  return Object.entries(values)
    .map(([key, value]) => `${key}=${(value || '').trim()}`)
    .join('；')
}

function nodeAcceptsInput(workflow: WorkflowDefinition, nodeId: string) {
  const node = workflow.nodes.find((item) => item.id === nodeId)
  if (!node) return true
  const block = getBlock(node.type)
  return block ? block.inputs.length > 0 : true
}

function buildRunPath(
  steps: WorkflowRun['steps'],
): { blockPath: Map<string, BlockRunStatus>; edgePath: Map<string, EdgeRunStatus> } {
  const blockPath = new Map<string, BlockRunStatus>()
  const edgePath = new Map<string, EdgeRunStatus>()
  for (const step of steps) {
    if (step.status === 'succeeded') {
      blockPath.set(step.nodeId, 'success')
    } else if (step.status === 'failed' || step.status === 'skipped') {
      blockPath.set(step.nodeId, 'error')
    }
  }
  return { blockPath, edgePath }
}

type TerminalTab = 'logs' | 'output' | 'input'

interface ExecutionState {
  // State
  workflow: WorkflowDefinition | null
  workflowRuns: WorkflowRun[]
  selectedRunId: string | null
  workflowRun: WorkflowRun | null
  isRunningWorkflow: boolean
  isRunningNode: boolean
  workflowError: string
  terminalTab: TerminalTab
  workflowInput: WorkflowInputValues

  // ── 对齐 Sim：上次运行结果，刷新后仍保持节点着色 ──
  lastRunPath: Map<string, BlockRunStatus>
  lastRunEdges: Map<string, EdgeRunStatus>

  // Actions — State setters
  setWorkflow: (workflow: WorkflowDefinition | null) => void
  setWorkflowRuns: (runs: WorkflowRun[]) => void
  setSelectedRunId: (id: string | null) => void
  setWorkflowRun: (run: WorkflowRun | null) => void
  setIsRunningWorkflow: (v: boolean) => void
  setIsRunningNode: (v: boolean) => void
  setWorkflowError: (error: string) => void
  setTerminalTab: (tab: TerminalTab) => void
  setWorkflowInput: (input: WorkflowInputValues) => void
  clearError: () => void
  clearRunPath: () => void

  // Actions — Workflow list (local, synced to page.tsx)
  workflows: WorkflowDefinition[]
  setWorkflows: (workflows: WorkflowDefinition[] | ((prev: WorkflowDefinition[]) => WorkflowDefinition[])) => void

  // Actions — API calls
  loadWorkflowRuns: (workflowId: string) => Promise<void>
  loadWorkflowRunDetail: (runId: string) => Promise<void>
  runWorkflow: (saveWorkflowState: () => Promise<void>) => Promise<void>
  runSelectedNode: (selectedNodeId: string, saveWorkflowState: () => Promise<void>, mode?: 'run' | 'debug', beforeRun?: () => void) => Promise<void>
}

export const useExecutionStore = create<ExecutionState>()(
  devtools(
    (set, get) => ({
      // ── Initial state ──
      workflow: null,
      workflowRuns: [],
      selectedRunId: null,
      workflowRun: null,
      isRunningWorkflow: false,
      isRunningNode: false,
      workflowError: '',
      terminalTab: 'logs',
      workflowInput: {},
      workflows: [],
      lastRunPath: new Map(),
      lastRunEdges: new Map(),

      // ── Setters ──
      setWorkflow: (workflow) => set({ workflow }),
      setWorkflowRuns: (workflowRuns) => set({ workflowRuns }),
      setSelectedRunId: (selectedRunId) => set({ selectedRunId }),
      setWorkflowRun: (workflowRun) => set({ workflowRun }),
      setIsRunningWorkflow: (isRunningWorkflow) => set({ isRunningWorkflow }),
      setIsRunningNode: (isRunningNode) => set({ isRunningNode }),
      setWorkflowError: (workflowError) => set({ workflowError }),
      setTerminalTab: (terminalTab) => set({ terminalTab }),
      setWorkflowInput: (workflowInput) => set({ workflowInput }),
      clearError: () => set({ workflowError: '' }),
      clearRunPath: () => set({ lastRunPath: new Map(), lastRunEdges: new Map() }),
      setWorkflows: (workflows) => {
        if (typeof workflows === 'function') {
          set((state) => ({ workflows: workflows(state.workflows) }))
        } else {
          set({ workflows })
        }
      },

      // ── Load runs for a workflow ──
      loadWorkflowRuns: async (workflowId) => {
        try {
          const runs = await fetchWorkflowRuns(workflowId)
          set({ workflowRuns: runs })
          if (runs.length) {
            const latest = runs[0]
            set((state) => {
              const newSelectedId = state.selectedRunId && runs.some((r) => r.id === state.selectedRunId)
                ? state.selectedRunId
                : latest.id
              const newRun = state.workflowRun && runs.some((r) => r.id === state.workflowRun!.id)
                ? state.workflowRun
                : latest
              // 对齐 Sim：加载最近一次执行的 lastRunPath
              const { blockPath, edgePath } = buildRunPath(newRun.steps || [])
              return {
                selectedRunId: newSelectedId,
                workflowRun: newRun,
                lastRunPath: blockPath,
                lastRunEdges: edgePath,
              }
            })
          } else {
            set({ selectedRunId: null, workflowRun: null, lastRunPath: new Map(), lastRunEdges: new Map() })
          }
        } catch (e) {
          set({ workflowError: e instanceof Error ? e.message : '获取运行记录失败' })
        }
      },

      // ── Load a single run's detail ──
      loadWorkflowRunDetail: async (runId) => {
        try {
          const detail: WorkflowRunDetail = await fetchWorkflowRunDetail(runId)
          const run: WorkflowRun = { ...detail.run, steps: detail.steps }
          // 对齐 Sim：加载历史运行记录时恢复节点着色
          const { blockPath, edgePath } = buildRunPath(detail.steps)
          set((state) => ({
            selectedRunId: runId,
            workflowRun: run,
            workflowRuns: state.workflowRuns.map((item) => (item.id === run.id ? run : item)),
            lastRunPath: blockPath,
            lastRunEdges: edgePath,
          }))
        } catch (e) {
          set({ workflowError: e instanceof Error ? e.message : '获取运行详情失败' })
        }
      },

      // ── Run the entire workflow ──
      runWorkflow: async (saveWorkflowState) => {
        const { workflow, workflowInput } = get()
        if (!workflow) return
        set({ terminalTab: 'logs', workflowError: '', isRunningWorkflow: true })
        try {
          await saveWorkflowState()
          const data = await apiPost<{ run?: WorkflowRun } & ApiErrorPayload>('/workflows/run', {
            workflowId: workflow.id, input: serializeWorkflowInput(workflowInput),
          })
          if (!data.run) throw new Error(getApiErrorMessage(data, '运行工作流失败'))
          // 对齐 Sim：执行完成后构建 lastRunPath
          const { blockPath, edgePath } = buildRunPath(data.run.steps || [])
          set((state) => ({
            workflowRun: data.run!,
            selectedRunId: data.run!.id,
            workflowRuns: [data.run!, ...state.workflowRuns.filter((r) => r.id !== data.run!.id)],
            lastRunPath: blockPath,
            lastRunEdges: edgePath,
          }))
          void get().loadWorkflowRuns(workflow.id)
        } catch (e) {
          set({ workflowError: getCaughtErrorMessage(e, '运行工作流失败') })
        } finally {
          set({ isRunningWorkflow: false })
        }
      },

      // ── Run / debug a single node ──
      runSelectedNode: async (selectedNodeId, saveWorkflowState, mode = 'run', beforeRun) => {
        const { workflow, workflowInput } = get()
        if (!workflow || !selectedNodeId) return
        const acceptsInput = nodeAcceptsInput(workflow, selectedNodeId)
        beforeRun?.()
        set({ terminalTab: 'logs', workflowError: '', isRunningNode: true })
        try {
          await saveWorkflowState()
          const data = await apiPost<{ run?: WorkflowRun } & ApiErrorPayload>('/workflows/run', {
            workflowId: workflow.id,
            input: acceptsInput ? serializeWorkflowInput(workflowInput) : '',
            nodeId: selectedNodeId,
          })
          if (!data.run) {
            throw new Error(getApiErrorMessage(data, `${mode === 'debug' ? '调试' : '执行'}节点失败`))
          }
          // 对齐 Sim：执行完成后构建 lastRunPath
          const { blockPath, edgePath } = buildRunPath(data.run.steps || [])
          set((state) => ({
            workflowRun: data.run!,
            selectedRunId: data.run!.id,
            workflowRuns: [data.run!, ...state.workflowRuns.filter((r) => r.id !== data.run!.id)],
            lastRunPath: blockPath,
            lastRunEdges: edgePath,
          }))
          void get().loadWorkflowRuns(workflow.id)
          if (mode === 'debug') set({ terminalTab: 'output' })
        } catch (e) {
          set({ workflowError: getCaughtErrorMessage(e, `${mode === 'debug' ? '调试' : '执行'}节点失败`) })
        } finally {
          set({ isRunningNode: false })
        }
      },
    }),
    { name: 'execution-store' }
  )
)
