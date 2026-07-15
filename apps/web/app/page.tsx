'use client'

import Link from 'next/link'
import dynamic from 'next/dynamic'
import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import type { Edge, Node } from 'reactflow'
import {
  Bot,
  ChevronDown,
  Database,
  Files,
  HelpCircle,
  Home,
  Logs,
  LogOut,
  MessageSquare,
  MoreHorizontal,
  PanelLeft,
  Plus,
  Search,
  Settings,
  Table2,
  Trash2,
  Wrench
} from 'lucide-react'
import { useCanvasStore } from '@/stores/canvas'
import type { Agent, AgentId, AgentRun } from '@/lib/agents'
import { agents } from '@/lib/agents'
import { apiGet, apiPut, apiDelete, apiPost } from '@/lib/api'
import { logout } from '@/lib/auth-session'
import { useAuth } from '@/components/auth/auth-boundary'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff, WorkflowSettings, WorkflowStarterVariable } from '@/lib/workflows'
import { cancelWorkflowPreview as cancelWorkflowPreviewRequest, confirmWorkflowPreview as confirmWorkflowPreviewRequest, createConversation, fetchConversationMessages, getOrCreateDefaultConversation } from '@/lib/workflows'
import { replayWorkflowCanvas } from '@/lib/workflow-canvas-stream'
import { getBlock } from '@/blocks/registry'
import { useWorkflowStream } from '@/hooks/use-workflow-stream'
import { useGenerateStream } from '@/hooks/use-generate-stream'
import { type AgentResourceRef, type AgentSurface } from '@/hooks/use-agent-chat'
import { useAgentChatStream } from '@/hooks/use-agent-chat-stream'
import { useWorkflowStore } from '@/stores/workflow'
import { useUndoRedoStore } from '@/stores/undo-redo'
import { useExecutionStore } from '@/stores/execution'
import { ChatView } from '@/components/workspace/chat-view'
import { useAutoSave, notifySaveStatus } from '@/components/workflow/auto-save'
import { ToastContainer } from '@/components/ui/toast-container'
import { useToastStore } from '@/stores/toast'
import { useConversationStore } from '@/stores/conversation'
import type { UploadedFile } from '@/hooks/use-file-upload'
import { formatTime } from '@/lib/datetime'
import './page.css'

const TerminalPanel = dynamic(
  () => import('@/components/workspace/terminal-panel').then(module => module.TerminalPanel),
  { ssr: false },
)
const AgentsModule = dynamic(
  () => import('@/components/workspace/agents-module').then(module => module.AgentsModule),
  { ssr: false },
)
const LogsModule = dynamic(
  () => import('@/components/workspace/logs-module').then(module => module.LogsModule),
  { ssr: false },
)
const WorkflowCanvas = dynamic(
  () => import('@/components/workflow/workflow-canvas').then(module => module.WorkflowCanvas),
  { ssr: false },
)
const FloatingBlockPalette = dynamic(
  () => import('@/components/workflow/floating-block-palette').then(module => module.FloatingBlockPalette),
  { ssr: false },
)
const WorkflowRightPanel = dynamic(
  () => import('@/components/workflow/workflow-right-panel').then(module => module.WorkflowRightPanel),
  { ssr: false },
)
const CanvasToolbar = dynamic(
  () => import('@/components/workflow/canvas-toolbar').then(module => module.CanvasToolbar),
  { ssr: false },
)

type WorkspaceModule = 'workflow' | 'agents' | 'logs' | 'chat'

const initialAgentInput = {
  goal: agents[0].example,
  context: '',
  tone: agents[0].fields.toneOptions[0]
}

type PendingWorkflowPreview = {
  previewId: string
  baseHash?: string
  prompt: string
  conversationId?: string
  workflow: WorkflowDefinition
  workflowDiff?: WorkflowDiff
  toolCalls?: WorkflowCopilotToolCall[]
  content: string
}

function mergeDefined<T extends Record<string, unknown>>(target: T, source?: Partial<T>): T {
  if (!source) return target
  const next = { ...target }
  for (const [key, value] of Object.entries(source)) {
    if (value !== undefined && value !== null) {
      ;(next as Record<string, unknown>)[key] = value
    }
  }
  return next
}

function extractWorkflowPreviewId(meta: {
  workflowPreviewId?: string
  workflowPreview?: Record<string, unknown>
}): string | undefined {
  if (meta.workflowPreviewId) return meta.workflowPreviewId
  const previewId = meta.workflowPreview?.id
  return typeof previewId === 'string' && previewId ? previewId : undefined
}

const initialWorkflowPrompt = ''

type StarterVariableConfig = {
  id?: string
  label?: string
  required?: boolean
  defaultValue?: string
  type?: string
  options?: string[]
}

function getStarterVariables(workflow: WorkflowDefinition | null): WorkflowStarterVariable[] {
  if (!workflow) return []
  const starterNode = workflow.nodes.find((node) => node.type === 'start' || node.type === 'webhook')
  if (!starterNode) return []
  const variables = Array.isArray(starterNode.config?.variables) ? (starterNode.config.variables as StarterVariableConfig[]) : []
  return variables
    .filter((item): item is WorkflowStarterVariable => !!item?.id && !!item?.label && !!item?.type)
    .map((item) => ({
      id: item.id!,
      label: item.label!,
      type: item.type!,
      required: item.required !== false,
      defaultValue: item.defaultValue || '',
      options: item.options || [],
    }))
}

function getWorkflowInputError(workflow: WorkflowDefinition | null, input: Record<string, string>) {
  const requiredVariables = getStarterVariables(workflow).filter((item) => item.required)
  if (!requiredVariables.length) return ''
  const missing = requiredVariables.filter((item) => !(input[item.id] || '').trim() && !(item.defaultValue || '').trim())
  if (!missing.length) return ''
  return `缺少必填输入：${missing.map((item) => item.label || item.id).join('、')}。请先在开始节点对应的输入表单中填写后再执行。`
}

function serializeWorkflowInputs(workflow: WorkflowDefinition | null, input: Record<string, string>) {
  const starterVariables = getStarterVariables(workflow)
  if (!starterVariables.length) return ''
  return starterVariables
    .map((item) => `${item.id}=${(input[item.id] || item.defaultValue || '').trim()}`)
    .join('；')
}

function syncWorkflowInputs(workflow: WorkflowDefinition | null, current: Record<string, string>) {
  const starterVariables = getStarterVariables(workflow)
  if (!starterVariables.length) return {}
  const next: Record<string, string> = {}
  for (const item of starterVariables) {
    // 如果是文件类型且 defaultValue 有值，优先使用 defaultValue（支持重新上传）
    if (item.type === 'file' && item.defaultValue) {
      next[item.id] = item.defaultValue
    } else {
      next[item.id] = current[item.id] ?? item.defaultValue ?? ''
    }
  }
  return next
}

function getErrorMessage(error: unknown, fallback: string) {
  if (error instanceof Error && error.message) return error.message
  if (error && typeof error === 'object') {
    const message = (error as { message?: unknown }).message
    if (typeof message === 'string' && message) return message
  }
  return fallback
}

async function runOptionalPreGenerationSave(save: () => Promise<void>) {
  try {
    await save()
  } catch {
    notifySaveStatus('idle')
  }
}

function toConversationStoreMessages(messages: Awaited<ReturnType<typeof fetchConversationMessages>>) {
  return messages
    .filter((message) => message.role === 'user' || message.role === 'assistant' || message.role === 'system')
    .map((message) => ({
      id: message.id,
      role: message.role,
      content: message.content || '',
      timestamp: message.createdAt ? new Date(message.createdAt).getTime() : Date.now(),
      toolCalls: message.toolCalls || [],
      workflowDiff: message.workflowDiff || {},
      metadata: message.metadata || {},
    }))
}

function getConversationStorageKey(workflowId: string) {
  return `qianzhi_conversationId:${workflowId}`
}

function normalizeBlockType(type: string) {
  return type === 'input' ? 'start' : type
}

function toCanvasSnapshot(workflow: WorkflowDefinition, lastRunPath?: Map<string, string>) {
  const nodes: Node[] = workflow.nodes.map((node) => {
    const blockType = normalizeBlockType(node.type)
    const block = getBlock(blockType)
    const lastStatus = lastRunPath?.get(node.id)
    let stepStatus: 'succeeded' | 'failed' | 'running' | null = null
    if (lastRunPath) {
      if (lastStatus === 'running') stepStatus = 'running'
      else if (lastStatus === 'success') stepStatus = 'succeeded'
      else if (lastStatus === 'error') stepStatus = 'failed'
    }
    return {
      id: node.id,
      type: 'workflow-block',
      position: node.position,
      data: {
        blockType,
        name: node.title,
        color: block?.color ?? '#6366f1',
        icon: block?.icon ?? 'brain',
        subBlockValues: node.config,
        enabled: true,
        stepStatus,
      },
    }
  })

  const edges: Edge[] = workflow.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    sourceHandle: edge.sourceHandle || undefined,
    targetHandle: edge.targetHandle || undefined,
    type: 'default',
  }))

  return { nodes, edges }
}

function RunProgressBar({ steps, totalNodes }: { steps: Array<{ nodeId: string; title: string; status: string }>; totalNodes: number }) {
  if (!totalNodes) return null
  const done = steps.filter((s) => s.status === 'succeeded' || s.status === 'failed' || s.status === 'skipped').length
  const current = steps.find((s) => s.status === 'running')
  const pct = Math.round((done / totalNodes) * 100)
  return (
    <div className="runProgressBar">
      <div className="runProgressTrack">
        <div className="runProgressFill" style={{ width: `${pct}%` }} />
      </div>
      <span className="runProgressText">
        {current ? `正在执行：${current.title}` : `已完成 ${done}/${totalNodes} 个节点`}
        <span className="runProgressPct">{pct}%</span>
      </span>
    </div>
  )
}

export default function HomePage() {
  const { user: currentUser } = useAuth()
  const [currentWorkspaceName, setCurrentWorkspaceName] = useState('千智企业工作台')
  // ── Module navigation ──
  const [activeModule, setActiveModule] = useState<WorkspaceModule>('chat')
  const [hydrated, setHydrated] = useState(false)
  useEffect(() => {
    apiGet<Array<{ id: string; name: string }>>('/auth/workspaces').then((workspaces) => {
      const selectedId = localStorage.getItem('qianzhi_workspace_id')
      const selectedWorkspace = workspaces.find(workspace => workspace.id === selectedId) ?? workspaces[0]
      if (selectedWorkspace) setCurrentWorkspaceName(selectedWorkspace.name)
    }).catch(() => {
      // AuthBoundary and the shared API client own session refresh and login redirects.
    })
  }, [])
  const [rightTab, setRightTab] = useState<'copilot' | 'config'>('copilot')
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false)
  const [showFloatingPalette, setShowFloatingPalette] = useState(false)
  const isFullscreen = useCanvasStore((s) => s.isFullscreen)

  // ── Sidebar conversation history ──
  const [sidebarConversations, setSidebarConversations] = useState<Array<{ id: string; title: string; surface: string; createdAt: string; updatedAt: string }>>([])
  const [sidebarConversationsLoading, setSidebarConversationsLoading] = useState(false)
  const currentConversationId = useConversationStore((s) => s.conversationId)

  // ── Workflow canvas store ──
  const setCanvasNodes = useWorkflowStore((state) => state.setNodes)
  const setCanvasEdges = useWorkflowStore((state) => state.setEdges)
  const loadFromSnapshot = useWorkflowStore((state) => state.loadFromSnapshot)
  const setWorkflowName = useWorkflowStore((state) => state.setWorkflowName)
  const autoSave = useAutoSave()
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId)
  const canvasNodes = useWorkflowStore((state) => state.nodes)
  const canvasEdges = useWorkflowStore((state) => state.edges)
  const selectedCanvasNode = selectedNodeId ? canvasNodes.find((node) => node.id === selectedNodeId) : null
  const selectedBlockType = selectedCanvasNode
    ? ((selectedCanvasNode.data as { blockType?: string }).blockType || selectedCanvasNode.type)
    : null
  const selectedBlockConfig = selectedBlockType ? getBlock(toBlockType(selectedBlockType)) ?? null : null

  // ── Execution store (moved from page.tsx) ──
  const {
    workflow, setWorkflow,
    workflowRuns, setWorkflowRuns,
    selectedRunId, setSelectedRunId,
    workflowRun, setWorkflowRun,
    isRunningWorkflow,
    isRunningNode,
    workflowError, setWorkflowError,
    workflowInput, setWorkflowInput,
    workflows, setWorkflows,
    lastRunPath,
    loadWorkflowRuns,
    loadWorkflowRunDetail,
    runWorkflow: execRunWorkflow,
    runSelectedNode: execRunSelectedNode,
  } = useExecutionStore()

  // ── SSE 流式执行 ──
  const { execute: executeStream } = useWorkflowStream()
  const { generate: generateStream, cancel: cancelGenerateStream } = useGenerateStream()
  const { send: agentChatSend, cancel: cancelAgentChat } = useAgentChatStream()

  // ── Local state (kept in page.tsx) ──
  const [openWorkflowMenuId, setOpenWorkflowMenuId] = useState<string | null>(null)
  const [workflowPrompt, setWorkflowPrompt] = useState(initialWorkflowPrompt)
  const [isGeneratingWorkflow, setIsGeneratingWorkflow] = useState(false)
  const [pendingWorkflowPreview, setPendingWorkflowPreview] = useState<PendingWorkflowPreview | null>(null)
  const [isApplyingWorkflowPreview, setIsApplyingWorkflowPreview] = useState(false)

  // ── Agent state ──
  const [selectedAgentId, setSelectedAgentId] = useState<AgentId>(agents[0].id)
  const [goal, setGoal] = useState(initialAgentInput.goal)
  const [context, setContext] = useState(initialAgentInput.context)
  const [tone, setTone] = useState(initialAgentInput.tone)
  const [agentRuns, setAgentRuns] = useState<AgentRun[]>([])
  const [isRunningAgent, setIsRunningAgent] = useState(false)
  const [agentError, setAgentError] = useState('')

  // ── Undo/Redo ──
  const undoStack = useUndoRedoStore((s) => s.undoStack)
  const redoStack = useUndoRedoStore((s) => s.redoStack)
  const canUndo = undoStack.length > 0
  const canRedo = redoStack.length > 0

  // ── canvas 同步时间戳：加载/生成/切换工作流后 3 秒内跳过 auto-save ──
  const lastSyncTimeRef = useRef(0)
  const skipConversationLoadRef = useRef(false)
  const canvasStreamingRef = useRef(false)
  const canvasReplayAbortRef = useRef<AbortController | null>(null)

  async function applyWorkflowWithCanvasReplay(nextWorkflow: WorkflowDefinition, diff?: WorkflowDiff) {
    canvasReplayAbortRef.current?.abort()
    const controller = new AbortController()
    canvasReplayAbortRef.current = controller
    canvasStreamingRef.current = true
    lastSyncTimeRef.current = Date.now()
    setWorkflowName(nextWorkflow.name)
    setActiveModule('workflow')

    try {
      await replayWorkflowCanvas(nextWorkflow, diff, {
        signal: controller.signal,
        delayMs: 170,
      })
      if (controller.signal.aborted) return
      skipConversationLoadRef.current = true
      setWorkflow(nextWorkflow)
      setWorkflows((current) => [nextWorkflow, ...current.filter((item) => item.id !== nextWorkflow.id)])
      lastSyncTimeRef.current = Date.now()
    } finally {
      if (canvasReplayAbortRef.current === controller) {
        canvasReplayAbortRef.current = null
        canvasStreamingRef.current = false
      }
    }
  }

  // ── 节点复制粘贴剪贴板 ──
  const clipboardRef = useRef<Array<{ blockType: string; name: string; subBlockValues: Record<string, unknown> }>>([])

  const selectedAgent = useMemo(
    () => agents.find((a) => a.id === selectedAgentId) ?? agents[0],
    [selectedAgentId]
  )

  useEffect(() => { void loadWorkflows() }, [])

  // hydration 完成后从 localStorage 恢复状态（避免 SSR hydration 不匹配）
  useEffect(() => {
    const saved = localStorage.getItem('qianzhi_activeModule')
    if (saved === 'workflow' || saved === 'agents' || saved === 'logs' || saved === 'chat') {
      setActiveModule(saved)
    } else if (saved === 'integrations') {
      localStorage.setItem('qianzhi_activeModule', 'chat')
    }
    setHydrated(true)
  }, [])

  // 持久化当前模块和工作流 ID 到 localStorage
  useEffect(() => {
    if (!hydrated) return
    localStorage.setItem('qianzhi_activeModule', activeModule)
  }, [activeModule, hydrated])

  // 切换到对话模块时加载侧边栏对话历史
  useEffect(() => {
    if (activeModule === 'chat') void loadSidebarConversations()
  }, [activeModule])

  useEffect(() => {
    if (activeModule === 'chat') {
      useConversationStore.getState().setWorkflowContext(null)
    } else if (activeModule === 'workflow' && workflow?.id) {
      useConversationStore.getState().setWorkflowContext(workflow.id)
    }
  }, [activeModule, workflow?.id])

  useEffect(() => {
    if (pendingWorkflowPreview && pendingWorkflowPreview.workflow.id !== workflow?.id) {
      setPendingWorkflowPreview(null)
    }
  }, [pendingWorkflowPreview, workflow?.id])

  useEffect(() => {
    if (workflow?.id) {
      localStorage.setItem('qianzhi_workflowId', workflow.id)
    }
  }, [workflow?.id])

  useEffect(() => {
    let cancelled = false

    async function loadConversationContext() {
      if (activeModule !== 'workflow') return
      // 刚发送完消息触发了 workflow 变化，跳过本次加载避免重复
      // skipConversationLoadRef 在 React 18 StrictMode 双重触发下会被第一次消费掉，
      // 因此额外检查 isGenerating：正在对话时不覆盖内存中的消息
      if (skipConversationLoadRef.current) {
        skipConversationLoadRef.current = false
        return
      }
      if (useConversationStore.getState().isGenerating) return
      const conversation = useConversationStore.getState()
      if (!workflow?.id) {
        conversation.setWorkflowContext(null, null)
        conversation.replaceMessages([])
        return
      }

      conversation.setWorkflowContext(workflow.id, null)
      const storageKey = getConversationStorageKey(workflow.id)

      // 尝试从缓存的 conversationId 加载历史消息
      const savedConversationId = localStorage.getItem(storageKey)
      if (savedConversationId) {
        try {
          const history = await fetchConversationMessages(savedConversationId, 50)
          if (cancelled) return
          const nextConversation = useConversationStore.getState()
          nextConversation.setWorkflowContext(workflow.id, savedConversationId)
          nextConversation.replaceMessages(toConversationStoreMessages(history))
          return
        } catch (cachedErr) {
          // 缓存的 conversationId 已失效，清除后走 fallback
          const msg = getErrorMessage(cachedErr, '缓存会话加载失败')
          console.warn('[loadConversationContext] 缓存会话加载失败，清除并重建:', msg)
          localStorage.removeItem(storageKey)
        }
      }

      // 没有缓存或缓存失效：创建/获取默认会话
      try {
        const record = await getOrCreateDefaultConversation(workflow.id)
        if (cancelled) return
        const history = await fetchConversationMessages(record.id, 50)
        if (cancelled) return
        const nextConversation = useConversationStore.getState()
        nextConversation.setWorkflowContext(workflow.id, record.id)
        nextConversation.replaceMessages(toConversationStoreMessages(history))
        localStorage.setItem(storageKey, record.id)
      } catch (err) {
        if (cancelled) return
        const msg = getErrorMessage(err, '会话加载失败')
        console.error('[loadConversationContext] 会话加载失败:', msg)
        const nextConversation = useConversationStore.getState()
        nextConversation.setWorkflowContext(workflow.id, null)
        nextConversation.replaceMessages([])
      }
    }

    void loadConversationContext()
    return () => {
      cancelled = true
    }
  }, [activeModule, workflow?.id])

  useEffect(() => {
    if (!workflow?.id) {
      setWorkflowRuns([])
      setSelectedRunId(null)
      return
    }
    void loadWorkflowRuns(workflow.id)
  }, [workflow?.id])

  useEffect(() => {
    setWorkflowInput(syncWorkflowInputs(workflow, workflowInput))
  }, [workflow?.id, workflow?.updatedAt])

  useEffect(() => {
    if (canvasStreamingRef.current) return
    if (!workflow) {
      setCanvasNodes([])
      setCanvasEdges([])
      return
    }

    const { nodes, edges } = toCanvasSnapshot(workflow, lastRunPath)

    // 比较新旧节点，仅在内容真正变化时才调用 loadFromSnapshot（避免 auto-save 触发清空 undo 栈）
    const currentNodes = useWorkflowStore.getState().nodes
    const currentEdges = useWorkflowStore.getState().edges
    const nodesChanged =
      nodes.length !== currentNodes.length ||
      nodes.some((n, i) => {
        const current = currentNodes[i]
        if (!current) return true
        return (
          n.id !== current.id ||
          n.position.x !== current.position.x ||
          n.position.y !== current.position.y ||
          JSON.stringify(n.data) !== JSON.stringify(current.data)
        )
      })
    const edgesChanged =
      edges.length !== currentEdges.length ||
      edges.some((e, i) => {
        const current = currentEdges[i]
        return (
          !current ||
          e.id !== current.id ||
          e.source !== current.source ||
          e.target !== current.target ||
          (e.sourceHandle || '') !== (current.sourceHandle || '') ||
          (e.targetHandle || '') !== (current.targetHandle || '')
        )
      })

    // 记录同步时间，auto-save 在 3 秒内跳过
    lastSyncTimeRef.current = Date.now()
    setWorkflowName(workflow.name)

    if (process.env.NODE_ENV === 'development') {
      console.log('[page] useEffect workflow sync:', { nodesCount: nodes.length, edgesCount: edges.length, nodesChanged, edgesChanged, workflowName: workflow?.name })
    }
    if (nodesChanged || edgesChanged) {
      loadFromSnapshot(nodes, edges)
    }
  }, [loadFromSnapshot, setWorkflowName, workflow, lastRunPath])

  useEffect(() => {
    // A preview is based on the persisted workflow snapshot at generation start.
    // Do not let a delayed auto-save overwrite that snapshot while the model is
    // generating or while the user is deciding whether to apply the preview.
    if (!workflow || !autoSave || isGeneratingWorkflow || pendingWorkflowPreview) return
    // 跳过：加载/生成/切换工作流后 3 秒内不回写 DB（ReactFlow 内部 onChange 也会触发此 effect）
    if (Date.now() - lastSyncTimeRef.current < 3000) return
    const timer = window.setTimeout(() => {
      void saveWorkflowState()
    }, 1500)
    return () => window.clearTimeout(timer)
  }, [autoSave, canvasEdges, canvasNodes, isGeneratingWorkflow, pendingWorkflowPreview, workflow?.id])

  // ── Keyboard shortcuts: Cmd+Z undo, Cmd+Shift+Z redo, Cmd+C copy, Cmd+V paste ──
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      const mod = e.metaKey || e.ctrlKey
      if (mod && e.key === 'z' && !e.shiftKey) {
        e.preventDefault()
        useWorkflowStore.getState().undo()
      }
      if (mod && e.key === 'z' && e.shiftKey) {
        e.preventDefault()
        useWorkflowStore.getState().redo()
      }
      if (mod && e.key === 'y') {
        e.preventDefault()
        useWorkflowStore.getState().redo()
      }
      if (mod && e.key === 's') {
        e.preventDefault()
        if (isGeneratingWorkflow || pendingWorkflowPreview) {
          useToastStore.getState().addToast('info', '正在生成或等待确认预览，暂不保存画布以避免覆盖预览基线。')
          return
        }
        void saveWorkflowState()
      }
      // ── Cmd+C: 复制选中节点 ──
      if (mod && e.key === 'c' && !window.getSelection()?.toString()) {
        const { nodes, selectedNodeId } = useWorkflowStore.getState()
        const selected = selectedNodeId ? nodes.filter((n) => n.id === selectedNodeId) : nodes.filter((n) => (n as any).selected)
        if (selected.length) {
          clipboardRef.current = selected.map((n) => {
            const data = n.data as { blockType: string; name: string; subBlockValues: Record<string, unknown> }
            return { blockType: data.blockType, name: data.name, subBlockValues: { ...data.subBlockValues } }
          })
        }
      }
      // ── Cmd+V: 粘贴节点 ──
      if (mod && e.key === 'v' && clipboardRef.current.length) {
        e.preventDefault()
        const { addBlock, nodes } = useWorkflowStore.getState()
        const offsetX = 40
        const offsetY = 40
        for (const item of clipboardRef.current) {
          // 粘贴到画布中心偏移位置
          const avgX = nodes.length ? nodes.reduce((s, n) => s + n.position.x, 0) / nodes.length : 200
          const avgY = nodes.length ? nodes.reduce((s, n) => s + n.position.y, 0) / nodes.length : 200
          addBlock(item.blockType, { x: avgX + offsetX, y: avgY + offsetY })
        }
      }
      // ── Esc: 退出全屏 ──
      if (e.key === 'Escape') {
        const canvasState = useCanvasStore.getState()
        if (canvasState.isFullscreen) {
          canvasState.setFullscreen(false)
        }
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isGeneratingWorkflow, pendingWorkflowPreview])

  // ── Workflow actions ──
  async function loadWorkflows() {
    const data = await apiGet<{ workflows?: WorkflowDefinition[] }>('/workflows')
    const loaded = data.workflows || []
    if (!loaded.length) {
      const blank = createBlankWorkflow()
      setWorkflows([blank])
      setWorkflow(blank)
      return
    }
    setWorkflows(loaded)

    // 恢复之前选中的工作流
    const savedWorkflowId = localStorage.getItem('qianzhi_workflowId')
    if (savedWorkflowId) {
      const savedWorkflow = loaded.find((w) => w.id === savedWorkflowId)
      if (savedWorkflow) {
        setWorkflow(savedWorkflow)
        return
      }
    }
    setWorkflow(workflow || loaded[0])
  }

  async function generateWorkflow(event?: FormEvent<HTMLFormElement>, attachments?: UploadedFile[]) {
    event?.preventDefault()
    if (!workflowPrompt.trim() || isGeneratingWorkflow) return
    const prompt = workflowPrompt.trim()
    const conversation = useConversationStore.getState()
    const currentWorkflow = workflow
    const currentConversationId = conversation.workflowId === currentWorkflow?.id ? conversation.conversationId : null
    conversation.setWorkflowContext(currentWorkflow?.id || null, currentConversationId)
    conversation.addUserMessage(prompt)
    conversation.setGenerating(true)
    setIsGeneratingWorkflow(true)
    setWorkflowError('')
    setWorkflowRun(null)
    setWorkflowPrompt('')
    let isStreamingPath = false
    try {
      const controller = new AbortController()
      const timeout = setTimeout(() => controller.abort(), 120000)
      if (currentWorkflow && currentWorkflow.nodes.length > 0) {
        const manualReviewRequired = currentWorkflow.settings?.manualReviewRequired !== false
        await runOptionalPreGenerationSave(() => saveWorkflowState({ throwOnError: true, silent: true }))
        isStreamingPath = true
        clearTimeout(timeout)
        let streamedText = ''
        let assistantStarted = false
        let editMeta: {
          conversationId?: string
          workflowDiff?: WorkflowDiff
          toolCalls?: WorkflowCopilotToolCall[]
          workflowPreviewId?: string
          workflowPreview?: Record<string, unknown>
          status?: string
          workflow?: WorkflowDefinition
        } = {}
        // 与主页面 Agent 对话保持一致：步骤和活动完全由服务端 SSE 驱动。
        // 客户端预先伪造 analyzing=running 会在流断开时制造永久卡住的假象。
        conversation.clearGenerationSteps()
        const ensureAssistantMessage = () => {
          if (assistantStarted) return
          conversation.addAssistantMessage('')
          assistantStarted = true
        }
        await generateStream(prompt, {
          onWorkflow: (updatedWorkflow, _generationTime, meta) => {
            editMeta = mergeDefined(editMeta, { ...meta, workflow: updatedWorkflow })
          },
          onChunk: (text) => {
            ensureAssistantMessage()
            streamedText += text
            conversation.updateLastAssistantMessage(streamedText)
          },
          onDone: (_totalTime, meta) => {
            editMeta = mergeDefined(editMeta, meta)
            const completedActivities = [...useConversationStore.getState().generationActivities]
            if (editMeta.conversationId) {
              conversation.setWorkflowContext(currentWorkflow.id, editMeta.conversationId)
              localStorage.setItem(getConversationStorageKey(currentWorkflow.id), editMeta.conversationId)
            }
            const assistantMeta = {
              toolCalls: editMeta.toolCalls,
              workflowDiff: editMeta.workflowDiff,
              metadata: {
                mode: manualReviewRequired ? 'preview' : 'edit',
                status: editMeta.status || 'succeeded',
                generationActivities: completedActivities,
              },
            }
            // 先清除生成状态（隐藏 LiveGenerationMessage），再更新消息（添加 toolCalls）
            // 避免 ToolTimeline 和 LiveGenerationMessage 同时渲染导致工具调用显示两次
            conversation.setGenerating(false)
            conversation.clearGenerationSteps()
            setIsGeneratingWorkflow(false)
            const previewId = extractWorkflowPreviewId(editMeta)
            if (editMeta.workflow && previewId) {
              setPendingWorkflowPreview({
                previewId,
                baseHash: typeof editMeta.workflowPreview?.baseHash === 'string'
                  ? editMeta.workflowPreview.baseHash
                  : undefined,
                prompt,
                conversationId: editMeta.conversationId,
                workflow: editMeta.workflow,
                workflowDiff: editMeta.workflowDiff,
                toolCalls: editMeta.toolCalls,
                content: streamedText || '已生成变更预览，请确认后应用。',
              })
            } else if (editMeta.workflow) {
              void applyWorkflowWithCanvasReplay(editMeta.workflow, editMeta.workflowDiff)
              const fallbackMessage = '后端已直接应用本次变更，未返回预览确认凭证；画布已同步最新结果。'
              setWorkflowError(fallbackMessage)
              useToastStore.getState().addToast('info', fallbackMessage)
            }
            if (!assistantStarted) {
              conversation.addAssistantMessage(manualReviewRequired ? '已生成变更预览，请确认后应用。' : '已完成本轮修改。', assistantMeta)
            } else {
              conversation.updateLastAssistantMessage(streamedText || (manualReviewRequired ? '已生成变更预览，请确认后应用。' : '已完成本轮修改。'), assistantMeta)
            }
          },
          onError: (err) => {
            setWorkflowError(err)
            conversation.addAssistantMessage(`抱歉，${err}`)
            conversation.setGenerating(false)
            conversation.clearGenerationSteps()
            setIsGeneratingWorkflow(false)
          },
        }, {
          mode: 'edit',
          workflowId: currentWorkflow.id,
          requestBody: {
            prompt,
            workflowId: currentWorkflow.id,
            conversationId: currentConversationId || undefined,
            apply: !manualReviewRequired,
            dryRun: manualReviewRequired,
            maxSteps: 5,
          },
        })
        void loadWorkflowRuns(currentWorkflow.id)
        return
      } else {
        // SSE 流式生成：工作流立即上画布，对话文本逐块推送
        isStreamingPath = true
        clearTimeout(timeout)
        if (currentWorkflow) {
          await runOptionalPreGenerationSave(() => saveWorkflowState({ throwOnError: true, silent: true }))
        }
        let streamedText = ''
        let assistantStarted = false
        await generateStream(prompt, {
          onWorkflow: (wf) => {
            if (assistantStarted) return
            assistantStarted = true
            // 先添加空的 assistant 消息，后续 chunk 逐块更新
            conversation.addAssistantMessage('')
            void applyWorkflowWithCanvasReplay(wf)
          },
          onChunk: (text) => {
            streamedText += text
            conversation.updateLastAssistantMessage(streamedText)
          },
          onDone: () => {
            setIsGeneratingWorkflow(false)
            conversation.setGenerating(false)
            conversation.clearGenerationSteps()
          },
          onError: (err) => {
            setIsGeneratingWorkflow(false)
            conversation.setGenerating(false)
            conversation.clearGenerationSteps()
            conversation.addAssistantMessage(`抱歉，${err}`)
          },
        }, { workflowId: currentWorkflow?.id || null })
        return
      }
    } catch (e) {
      const errMsg = e instanceof DOMException && e.name === 'AbortError' ? '生成超时，请稍后重试' : (e instanceof Error ? e.message : '生成工作流失败')
      setWorkflowError(errMsg)
      conversation.setGenerating(false)
      conversation.clearGenerationSteps()
      conversation.addAssistantMessage(`抱歉，${errMsg}`)
    } finally {
      if (!isStreamingPath) {
        setIsGeneratingWorkflow(false)
        conversation.setGenerating(false)
        conversation.clearGenerationSteps()
      }
    }
  }

  function cancelWorkflowGeneration() {
    cancelGenerateStream()
    canvasReplayAbortRef.current?.abort()
    canvasReplayAbortRef.current = null
    canvasStreamingRef.current = false
    setIsGeneratingWorkflow(false)
    const conversation = useConversationStore.getState()
    conversation.setGenerating(false)
    conversation.clearGenerationSteps()
    setWorkflowError('已中止本次回答')
  }

  async function confirmWorkflowPreview() {
    const preview = pendingWorkflowPreview
    if (!preview) return
    setIsApplyingWorkflowPreview(true)
    setWorkflowError('')
    notifySaveStatus('saving')
    try {
      if (!preview.previewId) {
        throw new Error('预览确认凭证缺失，请重新生成本次变更预览')
      }
      const data = await confirmWorkflowPreviewRequest(
        preview.workflow.id,
        preview.previewId,
        preview.conversationId,
        {
          workflow: preview.workflow,
          workflowDiff: preview.workflowDiff,
          toolCalls: preview.toolCalls,
          baseHash: preview.baseHash,
        },
      )
      const savedWorkflow = data.workflow
      notifySaveStatus('saved')
      await applyWorkflowWithCanvasReplay(savedWorkflow, data.workflowDiff || preview.workflowDiff)
      setPendingWorkflowPreview(null)
      useConversationStore.getState().addAssistantMessage('已确认并应用本次预览变更。', {
        toolCalls: data.toolCalls || preview.toolCalls,
        workflowDiff: data.workflowDiff || preview.workflowDiff,
        metadata: { mode: 'preview_confirmed', status: 'succeeded' },
      })
      void loadWorkflowRuns(savedWorkflow.id)
    } catch (error) {
      notifySaveStatus('error')
      const message = getErrorMessage(error, '应用预览失败，请稍后重试')
      setWorkflowError(message)
      useToastStore.getState().addToast('error', message)
    } finally {
      setIsApplyingWorkflowPreview(false)
    }
  }

  function cancelWorkflowPreview() {
    const preview = pendingWorkflowPreview
    setPendingWorkflowPreview(null)
    if (preview?.previewId) {
      void cancelWorkflowPreviewRequest(preview.workflow.id, preview.previewId, preview.conversationId)
    }
    useConversationStore.getState().addAssistantMessage('已取消本次变更预览，画布未修改。', {
      metadata: { mode: 'preview_cancelled' },
    })
  }

  async function setManualReviewRequired(required: boolean) {
    if (!workflow) return
    const settings: WorkflowSettings = { ...workflow.settings, manualReviewRequired: required }
    await saveWorkflowState({ settings })
  }

  async function newConversation() {
    if (!workflow?.id) {
      useConversationStore.getState().clear()
      setPendingWorkflowPreview(null)
      setWorkflowPrompt('')
      return
    }
    try {
      const conversation = await createConversation(workflow.id, `新对话 ${formatTime(new Date())}`)
      const store = useConversationStore.getState()
      store.setWorkflowContext(workflow.id, conversation.id)
      store.replaceMessages([])
      store.clearGenerationSteps()
      store.setGenerating(false)
      localStorage.setItem(getConversationStorageKey(workflow.id), conversation.id)
      setPendingWorkflowPreview(null)
      setWorkflowPrompt('')
      setWorkflowError('')
    } catch (error) {
      setWorkflowError(error instanceof Error ? error.message : '创建新对话失败')
    }
  }

  // ── Sidebar conversation history ──
  async function loadSidebarConversations() {
    setSidebarConversationsLoading(true)
    try {
      const data = await apiGet<{ conversations: Array<{ id: string; title: string; surface: string; createdAt: string; updatedAt: string }> }>(
        '/conversations/conversations?surface=workspace_agent&limit=30',
      )
      setSidebarConversations(data.conversations || [])
    } catch {
      setSidebarConversations([])
    } finally {
      setSidebarConversationsLoading(false)
    }
  }

  async function deleteSidebarConversation(convId: string) {
    try {
      await apiDelete(`/conversations/conversations/${convId}`)
      setSidebarConversations((prev) => prev.filter((c) => c.id !== convId))
      // 如果删除的是当前对话，清空聊天
      const current = useConversationStore.getState()
      if (current.conversationId === convId) {
        current.clear()
      }
    } catch { /* 删除失败不阻断 */ }
  }

  function selectSidebarConversation(conv: { id: string; surface: string }) {
    useConversationStore.getState().setWorkflowContext(null, conv.id)
    setActiveModule('chat')
    void (async () => {
      try {
        const data = await apiGet<{ messages: Array<{ id: string; role: string; content: string; toolCalls?: unknown[]; workflowDiff?: unknown; metadata?: Record<string, unknown>; createdAt?: string }> }>(
          `/conversations/conversations/${conv.id}/messages`,
        )
        useConversationStore.getState().replaceMessages(
          (data.messages || [])
            .filter((m) => m.role === 'user' || m.role === 'assistant')
            .map((m) => ({
              id: m.id,
              role: m.role as 'user' | 'assistant',
              content: m.content || '',
              timestamp: m.createdAt ? new Date(m.createdAt).getTime() : Date.now(),
              toolCalls: (m.toolCalls as any[]) || [],
              workflowDiff: (m.workflowDiff as any) || undefined,
              metadata: m.metadata || {},
            })),
        )
      } catch {
        useConversationStore.getState().replaceMessages([])
      }
    })()
  }

  async function newChat() {
    setActiveModule('chat')
    const store = useConversationStore.getState()
    store.setWorkflowContext(null)
    store.clear()
    try {
      const data = await apiPost<{ conversation: { id: string } }>('/conversations/conversations', {
        surface: 'workspace_agent',
        title: `新对话 ${formatTime(new Date())}`,
      })
      if (data.conversation?.id) {
        store.setWorkflowContext(null, data.conversation.id)
        void loadSidebarConversations()
      }
    } catch {
      store.setWorkflowContext(null, null)
    }
  }

  async function handleChatSend(prompt: string, attachments?: UploadedFile[], resourceRefs?: AgentResourceRef[], surface: AgentSurface = 'workspace_agent') {
    const conversation = useConversationStore.getState()
    conversation.addUserMessage(prompt)
    conversation.setGenerating(true)
    setWorkflowError('')
    setWorkflowPrompt('')
    conversation.addAssistantMessage('')
    let streamedText = ''

    agentChatSend({
      surface,
      prompt,
      conversationId: conversation.conversationId,
      attachments: attachments?.map((f) => ({ id: f.id, url: f.url, name: f.name, size: f.size, contentType: f.contentType })),
      resourceRefs,
    }, {
      onChunk: (text) => {
        streamedText += text
        conversation.updateLastAssistantMessage(streamedText)
      },
      onDone: (meta) => {
        const completedActivities = [...useConversationStore.getState().generationActivities]
        if (meta?.conversationId) {
          conversation.setWorkflowContext(null, meta.conversationId)
          void loadSidebarConversations()
        }
        conversation.updateLastAssistantMessage(streamedText || '回复为空', {
          toolCalls: meta?.toolCalls as any,
          workflowDiff: meta?.workflowDiff as any,
          metadata: {
            citations: meta?.citations || [],
            generationActivities: completedActivities,
          },
        })
        if (meta?.workflow) {
          const wf = meta.workflow as unknown as WorkflowDefinition
          void applyWorkflowWithCanvasReplay(wf, meta.workflowDiff as WorkflowDiff | undefined)
        }
        conversation.setGenerating(false)
        conversation.clearGenerationSteps()
      },
      onError: (err) => {
        conversation.addAssistantMessage(`抱歉，${err}`)
        conversation.setGenerating(false)
        conversation.clearGenerationSteps()
      },
    })
  }

  // ── Wrapper: 运行工作流（SSE 流式） ──
  async function runWorkflow() {
    if (!workflow) return
    const inputError = getWorkflowInputError(workflow, workflowInput)
    if (inputError) {
      setWorkflowError(inputError)
      return
    }
    await saveWorkflowState()
    executeStream({
      workflowId: workflow.id,
      input: serializeWorkflowInputs(workflow, workflowInput),
    })
  }

  // ── Wrapper: 调试/执行节点（SSE 流式） ──
  async function runSelectedNode(mode: 'run' | 'debug' = 'run') {
    if (!selectedNodeId || !workflow) return
    setRightTab('config')
    const nodeAcceptsInput = selectedBlockConfig ? selectedBlockConfig.inputs.length > 0 : true
    const inputError = nodeAcceptsInput ? getWorkflowInputError(workflow, workflowInput) : ''
    if (inputError) {
      setWorkflowError(inputError)
      return
    }
    await saveWorkflowState()
    executeStream({
      workflowId: workflow.id,
      input: nodeAcceptsInput ? serializeWorkflowInputs(workflow, workflowInput) : '',
      nodeId: selectedNodeId,
    })
  }

  function createBlankWorkflow(name = '空白工作流'): WorkflowDefinition {
    const now = new Date().toISOString()
    return {
      id: `wf_${Date.now()}`,
      name,
      description: '手动创建的空白画布。',
      prompt: '',
      nodes: [
        {
          id: 'start',
          type: 'start',
          title: '开始',
          description: '工作流入口，定义用户输入变量。',
          config: {
            variables: [{ id: 'query', type: 'paragraph', label: '用户输入', required: true }],
          },
          position: { x: 60, y: 160 },
          enabled: true,
          outputs: {},
          data: { category: 'trigger' },
        },
        {
          id: 'end',
          type: 'end',
          title: '结束',
          description: '工作流出口，定义最终输出。',
          config: {
            outputs: [{ variable: 'result', value: '{{start.query}}' }],
          },
          position: { x: 540, y: 160 },
          enabled: true,
          outputs: {},
          data: { category: 'output' },
        },
      ],
      edges: [{ id: 'e_start_end', source: 'start', target: 'end' }],
      createdAt: now,
      updatedAt: now,
    }
  }

  function toBlockType(type: string) {
    if (getBlock(type)) return type
    if (type === 'trigger' || type === 'schedule' || type === 'input') return 'start'
    if (type === 'http') return 'api'
    if (type === 'email') return 'gmail'
    if (type === 'output' || type === 'answer' || type === 'response') return 'end'
    if (type === 'transform') return 'template'
    return 'llm'
  }

  function createNewWorkflow() {
    const next = createBlankWorkflow(`空白工作流 ${workflows.length + 1}`)
    setWorkflows((c) => [next, ...c])
    setWorkflow(next)
    setActiveModule('workflow')
  }

  async function saveWorkflowState(options?: { throwOnError?: boolean; silent?: boolean; settings?: WorkflowSettings }) {
    if (!workflow) return
    const edgesForSave =
      canvasEdges.length === 0 && workflow.edges.length > 0
        ? workflow.edges
        : canvasEdges
    const nextWorkflow: WorkflowDefinition = {
      ...workflow,
      nodes: canvasNodes.map((node) => {
        const data = node.data as {
          blockType?: string
          name?: string
          subBlockValues?: Record<string, unknown>
          enabled?: boolean
        }
        const blockType = data.blockType || 'llm'
        const block = getBlock(blockType)
        return {
          id: node.id,
          type: blockType as WorkflowDefinition['nodes'][number]['type'],
          title: data.name || block?.name || blockType,
          description: block?.description || '',
          config: data.subBlockValues || {},
          enabled: data.enabled !== false,
          position: node.position,
        } as WorkflowDefinition['nodes'][number]
      }),
      edges: edgesForSave.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        sourceHandle: edge.sourceHandle,
        targetHandle: edge.targetHandle,
      })),
      settings: options?.settings ?? workflow.settings ?? { manualReviewRequired: true },
      updatedAt: new Date().toISOString(),
    }

    notifySaveStatus('saving')
    try {
      const data = await apiPut<{ workflow?: WorkflowDefinition }>(`/workflows/${nextWorkflow.id}/state`, nextWorkflow)
      const savedWorkflow = data.workflow || nextWorkflow
      setWorkflow(savedWorkflow)
      setWorkflows((items) => items.map((item) => item.id === savedWorkflow.id ? savedWorkflow : item))
      notifySaveStatus('saved')
    } catch (e) {
      notifySaveStatus('error')
      const msg = getErrorMessage(e, '保存失败，请检查网络连接')
      if (!options?.silent) {
        useToastStore.getState().addToast('error', msg)
      }
      if (options?.throwOnError) {
        throw e instanceof Error ? e : new Error(msg)
      }
    }
  }

  function renameWorkflow(id: string) {
    const cur = workflows.find((i) => i.id === id); if (!cur) return
    const name = window.prompt('重命名工作流', cur.name)?.trim(); if (!name) return
    const next = { ...cur, name, updatedAt: new Date().toISOString() }
    setWorkflows((i) => i.map((w) => w.id === id ? next : w))
    if (workflow?.id === id) setWorkflow(next)
  }

  function copyWorkflow(id: string) {
    const cur = workflows.find((i) => i.id === id); if (!cur) return
    const now = new Date().toISOString()
    const copied = { ...cur, id: `wf_${Date.now()}`, name: `${cur.name} 副本`, createdAt: now, updatedAt: now }
    setWorkflows((i) => [copied, ...i]); setWorkflow(copied); setActiveModule('workflow')
  }

  async function deleteWorkflow(id: string) {
    const next = workflows.filter((i) => i.id !== id)
    const fb = next[0] ?? createBlankWorkflow()
    setWorkflows(next.length ? next : [fb])
    if (workflow?.id === id) setWorkflow(fb)
    try {
      await apiDelete(`/workflows/${id}`)
    } catch { /* 删除失败不阻断 UI */ }
  }

  // ── Agent actions ──
  function selectAgent(agent: Agent) {
    setSelectedAgentId(agent.id); setGoal(agent.example); setContext('')
    setTone(agent.fields.toneOptions[0]); setAgentError('')
  }

  async function runAgent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setIsRunningAgent(true); setAgentError('')
    try {
      const data = await apiPost<{ run?: AgentRun; error?: string }>(
        `/agents/${selectedAgent.id}/run`,
        { input: { goal, context, tone } },
      )
      if (!data.run) throw new Error(data.error || '运行失败')
      setAgentRuns((c) => [data.run!, ...c].slice(0, 8))
    } catch (e) { setAgentError(e instanceof Error ? e.message : '运行失败') }
    finally { setIsRunningAgent(false) }
  }

  // ── Render ──
  const selectedStep = workflowRun?.steps.find((step) => step.nodeId === selectedNodeId) ?? null

  // hydration 期间不渲染任何内容，避免闪烁
  if (!hydrated) return <main className="simShell" />

  return (
    <main className={`simShell${isSidebarCollapsed ? ' sidebarCollapsed' : ''}${isFullscreen ? ' canvasFullscreen' : ''}`}>
      {/* ── 左侧导航 ── */}
      {!isFullscreen && <aside className="simSidebar">
        <div className="workspacePicker">
          <Link className="workspaceIdentity" href="/settings/workspace" title="切换工作区">
            <img className="workspaceBrandMini" src="/brand/qianzhi-qiyuan-mark.png" alt="" />
            <span>{currentWorkspaceName}</span>
            <ChevronDown size={15} />
          </Link>
          <button className="sidebarCollapseButton" onClick={() => setIsSidebarCollapsed((value) => !value)} title={isSidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'} type="button">
            <PanelLeft className="collapseIcon" size={17} />
          </button>
        </div>

        <nav className="sidebarNav">
          <button className={activeModule === 'chat' ? 'active' : ''} onClick={newChat} title="新对话" type="button"><MessageSquare size={17} /><span>新对话</span></button>
          <button className={activeModule === 'workflow' ? 'active' : ''} onClick={() => setActiveModule('workflow')} title="工作流" type="button"><Home size={17} /><span>工作流</span></button>
          <button className={activeModule === 'agents' ? 'active' : ''} onClick={() => setActiveModule('agents')} title="智能体" type="button"><Bot size={17} /><span>智能体</span></button>
          <button title="全局搜索" type="button"><Search size={17} /><span>全局搜索</span></button>
        </nav>

        <div className="sidebarGroup sidebarConversationsGroup">
          <div className="groupHeader">
            <span>对话记录</span>
            <button onClick={newChat} title="新对话" type="button"><Plus size={15} /></button>
          </div>
          {sidebarConversationsLoading && sidebarConversations.length === 0 && (
            <p>加载中...</p>
          )}
          {!sidebarConversationsLoading && sidebarConversations.length === 0 && (
            <p>暂无对话记录</p>
          )}
          {sidebarConversations.map((conv) => (
            <div className={`sidebarConversationItem ${currentConversationId === conv.id ? 'active' : ''}`} key={conv.id}>
              <button className="sidebarConversationBtn" onClick={() => selectSidebarConversation(conv)} title={conv.title} type="button">
                <MessageSquare size={14} className="sidebarConversationIcon" />
                <span className="sidebarConversationTitle">{conv.title || '未命名对话'}</span>
              </button>
              <button className="sidebarConversationDelete" onClick={(e) => { e.stopPropagation(); deleteSidebarConversation(conv.id) }} title="删除" type="button">
                <Trash2 size={13} />
              </button>
            </div>
          ))}
        </div>

        <div className="sidebarGroup">
          <span>资源</span>
          <button title="数据表" type="button"><Table2 size={17} /><span>数据表</span></button>
          <Link href="/files" title="文件库"><Files size={17} /><span>文件库</span></Link>
          <Link href="/knowledge" title="知识库"><Database size={17} /><span>知识库</span></Link>
          <Link href="/integrations" title="集成插件"><Wrench size={17} /><span>集成插件</span></Link>
          <button className={activeModule === 'logs' ? 'active' : ''} onClick={() => setActiveModule('logs')} title="运行日志" type="button"><Logs size={17} /><span>运行日志</span></button>
        </div>

        <div className="sidebarGroup workflowsGroup">
          <div className="groupHeader">
            <span>工作流列表</span>
            <div>
              <button title="更多" type="button"><MoreHorizontal size={15} /></button>
              <button onClick={createNewWorkflow} title="新建" type="button"><Plus size={15} /></button>
            </div>
          </div>
          {workflows.length ? workflows.slice(0, 8).map((item) => (
            <div className={workflow?.id === item.id ? 'active workflowListRow' : 'workflowListRow'} key={item.id}>
              <button className="workflowItem" onClick={() => { setWorkflow(item); setActiveModule('workflow') }} type="button">{item.name}</button>
              <button className="workflowMenuButton" onClick={(e) => { e.stopPropagation(); setOpenWorkflowMenuId((c) => c === item.id ? null : item.id) }} type="button"><MoreHorizontal size={15} /></button>
              {openWorkflowMenuId === item.id ? (
                <div className="workflowMenu">
                  <button onClick={() => renameWorkflow(item.id)} type="button">重命名</button>
                  <button onClick={() => copyWorkflow(item.id)} type="button">复制</button>
                  <button onClick={() => deleteWorkflow(item.id)} type="button">删除</button>
                </div>
              ) : null}
            </div>
          )) : <div className="active workflowListRow"><button className="workflowItem" onClick={createNewWorkflow} type="button">新建空白画布</button></div>}
        </div>

        <div className="sidebarFooter">
          {currentUser && (
            <Link className="sidebarAccount" href="/account/security" title={`${currentUser.name} · 账户安全`}>
              <div className="sidebarAccountAvatar">{currentUser.name.slice(0, 1).toUpperCase()}</div>
              <span className="sidebarAccountMeta"><strong>{currentUser.name}</strong><small>{currentUser.email}</small></span>
            </Link>
          )}
          <button title="帮助中心" type="button"><HelpCircle size={17} /><span>帮助中心</span></button>
          <Link href="/settings/models" title="模型配置"><Settings size={17} /><span>模型配置</span></Link>
          <button title="退出登录" type="button" onClick={async () => { await logout(); window.location.replace('/login') }}><LogOut size={17} /><span>退出登录</span></button>
        </div>
      </aside>}

      {/* ── 内容区 ── */}
      {activeModule === 'workflow' && (
        <div className="workflowStudio">
          <div className="canvasPane">
            <div className="workflowMainGrid blockLibraryCollapsed">
              <section className="reactFlowCanvasPane">
                <CanvasToolbar
                  onSave={saveWorkflowState}
                  onAddNode={() => setShowFloatingPalette((v) => !v)}
                  workflowId={workflow?.id}
                />
                {isRunningWorkflow && (
                  <RunProgressBar
                    steps={workflowRun?.steps ?? []}
                    totalNodes={workflow?.nodes.length ?? 0}
                  />
                )}
                <WorkflowCanvas onNodeSelect={() => setRightTab('config')} />
                <FloatingBlockPalette
                  open={showFloatingPalette}
                  onClose={() => setShowFloatingPalette(false)}
                />
              </section>
            </div>
            <TerminalPanel
              workflowRun={workflowRun}
              workflowError={workflowError}
              workflowRuns={workflowRuns}
              onClearLogs={() => { setWorkflowRun(null); setSelectedRunId(null); setWorkflowRuns([]) }}
            />
          </div>
          {!isFullscreen && (
            <WorkflowRightPanel
              rightTab={rightTab}
              setRightTab={setRightTab}
              selectedNodeId={selectedNodeId}
              isRunningNode={isRunningNode}
              isRunningWorkflow={isRunningWorkflow}
              workflow={workflow}
              workflowPrompt={workflowPrompt}
              workflowError={workflowError}
              isGeneratingWorkflow={isGeneratingWorkflow}
              pendingWorkflowPreview={pendingWorkflowPreview}
              isApplyingWorkflowPreview={isApplyingWorkflowPreview}
              manualReviewRequired={workflow?.settings?.manualReviewRequired !== false}
              workflowRun={workflowRun}
              selectedStep={selectedStep}
              onRunSelectedNode={runSelectedNode}
              onRunWorkflow={runWorkflow}
              onGenerateWorkflow={generateWorkflow}
              onConfirmWorkflowPreview={confirmWorkflowPreview}
              onCancelWorkflowPreview={cancelWorkflowPreview}
              onManualReviewRequiredChange={setManualReviewRequired}
              onCancelGeneration={cancelWorkflowGeneration}
              onWorkflowPromptChange={setWorkflowPrompt}
              onNewConversation={newConversation}
              workflows={workflows}
            />
          )}
        </div>
      )}

      {activeModule === 'chat' && (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
          <ChatView
            onSend={handleChatSend}
            isGenerating={isGeneratingWorkflow}
            onCancel={() => {
              cancelAgentChat()
              setIsGeneratingWorkflow(false)
              const conversation = useConversationStore.getState()
              conversation.setGenerating(false)
              conversation.clearGenerationSteps()
            }}
            workflows={workflows}
            onSelectWorkflow={(wf) => {
              setWorkflow(wf)
              setActiveModule('workflow')
            }}
          />
        </div>
      )}

      {activeModule === 'agents' && (
        <AgentsModule
          selectedAgent={selectedAgent} tone={tone} goal={goal} context={context}
          agentRuns={agentRuns} agentError={agentError} isRunningAgent={isRunningAgent}
          onSelectAgent={selectAgent} onToneChange={setTone} onGoalChange={setGoal}
          onContextChange={setContext} onRunAgent={runAgent}
        />
      )}

      {activeModule === 'logs' && <LogsModule workflowRun={workflowRun} workflowRuns={workflowRuns} agentRuns={agentRuns} />}
      <ToastContainer />
    </main>
  )
}
