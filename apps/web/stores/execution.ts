/**
 * Execution Store（运行状态管理）。
 * 从 page.tsx 迁移出来，管理工作流执行状态、运行记录、日志 Tab 等。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { WorkflowDefinition, WorkflowRun, WorkflowRunDetail } from '@/lib/workflows'
import { fetchWorkflowRuns, fetchWorkflowRunDetail } from '@/lib/workflows'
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
  workflowInput: string

  // Actions — State setters
  setWorkflow: (workflow: WorkflowDefinition | null) => void
  setWorkflowRuns: (runs: WorkflowRun[]) => void
  setSelectedRunId: (id: string | null) => void
  setWorkflowRun: (run: WorkflowRun | null) => void
  setIsRunningWorkflow: (v: boolean) => void
  setIsRunningNode: (v: boolean) => void
  setWorkflowError: (error: string) => void
  setTerminalTab: (tab: TerminalTab) => void
  setWorkflowInput: (input: string) => void
  clearError: () => void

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
      workflowInput: '客户来源=官网表单；意向阈值=高；通知人=销售主管',
      workflows: [],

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
            set((state) => ({
              selectedRunId: state.selectedRunId && runs.some((r) => r.id === state.selectedRunId)
                ? state.selectedRunId
                : runs[0].id,
              workflowRun: state.workflowRun && runs.some((r) => r.id === state.workflowRun!.id)
                ? state.workflowRun
                : runs[0],
            }))
          } else {
            set({ selectedRunId: null, workflowRun: null })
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
          set((state) => ({
            selectedRunId: runId,
            workflowRun: run,
            workflowRuns: state.workflowRuns.map((item) => (item.id === run.id ? run : item)),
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
          const res = await fetch('/api/v1/workflows/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ workflowId: workflow.id, input: workflowInput }),
          })
          const data = (await res.json()) as { run?: WorkflowRun } & ApiErrorPayload
          if (!res.ok || !data.run) throw new Error(getApiErrorMessage(data, '运行工作流失败'))
          set((state) => ({
            workflowRun: data.run!,
            selectedRunId: data.run!.id,
            workflowRuns: [data.run!, ...state.workflowRuns.filter((r) => r.id !== data.run!.id)],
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
        beforeRun?.()
        set({
          terminalTab: 'logs',
          workflowError: '',
          isRunningNode: true,
        })
        try {
          await saveWorkflowState()
          const res = await fetch('/api/v1/workflows/run', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ workflowId: workflow.id, input: workflowInput, nodeId: selectedNodeId }),
          })
          const data = (await res.json()) as { run?: WorkflowRun } & ApiErrorPayload
          if (!res.ok || !data.run) {
            throw new Error(getApiErrorMessage(data, `${mode === 'debug' ? '调试' : '执行'}节点失败`))
          }
          set((state) => ({
            workflowRun: data.run!,
            selectedRunId: data.run!.id,
            workflowRuns: [data.run!, ...state.workflowRuns.filter((r) => r.id !== data.run!.id)],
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
