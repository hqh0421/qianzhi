'use client'

import Link from 'next/link'
import dynamic from 'next/dynamic'
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Edge, Node } from 'reactflow'
import {
  Copy,
  Database,
  Files,
  HelpCircle,
  Home,
  Logs,
  LogOut,
  MessageSquare,
  MoreHorizontal,
  PanelLeft,
  Pencil,
  Pin,
  PinOff,
  Plus,
  RefreshCw,
  Settings,
  Table2,
  Trash2,
  Workflow as WorkflowIcon,
  Wrench,
  X,
} from 'lucide-react'
import { useCanvasStore } from '@/stores/canvas'
import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'
import { logout } from '@/lib/auth-session'
import { useAuth } from '@/components/auth/auth-boundary'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff, WorkflowSettings, WorkflowStarterVariable } from '@/lib/workflows'
import { cancelWorkflowPreview as cancelWorkflowPreviewRequest, confirmWorkflowPreview as confirmWorkflowPreviewRequest, fetchConversationMessages, resolveWorkflowRunApproval } from '@/lib/workflows'
import { replayWorkflowCanvas } from '@/lib/workflow-canvas-stream'
import { getBlock, hydrateBlockSchemas } from '@/blocks/registry'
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
import type {
  WorkflowPublicationSummary,
  WorkflowPublishValues,
} from '@/components/workflow/workflow-publish-dialog'
import './page.css'

const TerminalPanel = dynamic(
  () => import('@/components/workspace/terminal-panel').then(module => module.TerminalPanel),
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
const WorkflowRightPanel = dynamic(
  () => import('@/components/workflow/workflow-right-panel').then(module => module.WorkflowRightPanel),
  { ssr: false },
)
const WorkflowRunDialog = dynamic(
  () => import('@/components/workflow/workflow-run-dialog').then(module => module.WorkflowRunDialog),
  { ssr: false },
)
const WorkflowPublishDialog = dynamic(
  () => import('@/components/workflow/workflow-publish-dialog').then(module => module.WorkflowPublishDialog),
  { ssr: false },
)
const CanvasToolbar = dynamic(
  () => import('@/components/workflow/canvas-toolbar').then(module => module.CanvasToolbar),
  { ssr: false },
)

type WorkspaceModule = 'workflow' | 'logs' | 'chat'

type SidebarConversation = {
  id: string
  title: string
  surface: string
  pinned: boolean
  pinnedAt?: string | null
  createdAt: string
  updatedAt: string
}

type SidebarDeleteTarget =
  | { kind: 'conversation'; id: string; name: string }
  | { kind: 'workflow'; id: string; name: string }

function displayConversationTitle(title: string) {
  const normalized = (title || '')
    .replace(/^\s*(?:#{1,6}\s*|\d+[.)、]\s*|[-+]\s*)/, '')
    .replace(/[*_`~]+/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  return normalized || '未命名对话'
}

function sortPinnedItems<T extends { pinned?: boolean; pinnedAt?: string | null; updatedAt: string }>(items: T[]) {
  return [...items].sort((left, right) => {
    if (Boolean(left.pinned) !== Boolean(right.pinned)) return left.pinned ? -1 : 1
    const leftTime = new Date(left.pinnedAt || left.updatedAt).getTime()
    const rightTime = new Date(right.pinnedAt || right.updatedAt).getTime()
    return rightTime - leftTime
  })
}

function toWorkflowSavePayload(workflow: WorkflowDefinition) {
  const { pinned: _pinned, pinnedAt: _pinnedAt, ...payload } = workflow
  return payload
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

type PendingWorkflowPublication = {
  workflowId: string
  workflowName: string
  sourceWorkflowHash: string
  warnings: string[]
  values: WorkflowPublishValues
  publication: WorkflowPublicationSummary | null
}

function defaultPublishSurfaceValues(publication: WorkflowPublicationSummary | null): Pick<
  WorkflowPublishValues,
  'toolEnabled' | 'assistantEnabled' | 'apiEnabled' | 'assistantWelcomeMessage'
> {
  if (publication) {
    return {
      toolEnabled: publication.toolEnabled,
      assistantEnabled: publication.assistantEnabled,
      apiEnabled: publication.apiEnabled,
      assistantWelcomeMessage: publication.assistantWelcomeMessage || '',
    }
  }
  return {
    toolEnabled: true,
    assistantEnabled: false,
    apiEnabled: false,
    assistantWelcomeMessage: '',
  }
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

function hasWorkflowContentChanged(current: WorkflowDefinition, next: WorkflowDefinition): boolean {
  return current.name !== next.name
    || current.description !== next.description
    || current.prompt !== next.prompt
    || JSON.stringify(current.nodes) !== JSON.stringify(next.nodes)
    || JSON.stringify(current.edges) !== JSON.stringify(next.edges)
    || JSON.stringify(current.settings ?? {}) !== JSON.stringify(next.settings ?? {})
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

function normalizeStarterVariables(value: unknown): WorkflowStarterVariable[] {
  const variables = Array.isArray(value) ? value as StarterVariableConfig[] : []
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

function getStarterVariables(workflow: WorkflowDefinition | null): WorkflowStarterVariable[] {
  if (!workflow) return []
  const starterNode = workflow.nodes.find((node) => node.type === 'start' || node.type === 'webhook')
  if (!starterNode) return []
  return normalizeStarterVariables(starterNode.config?.variables)
}

function getCanvasStarterVariables(nodes: Node[]): WorkflowStarterVariable[] {
  const starterNode = nodes.find((node) => {
    const data = node.data as { blockType?: string }
    return data.blockType === 'start' || data.blockType === 'webhook' || node.type === 'start'
  })
  const data = starterNode?.data as { subBlockValues?: Record<string, unknown> } | undefined
  return normalizeStarterVariables(data?.subBlockValues?.variables)
}

function serializeStarterVariableInputs(variables: WorkflowStarterVariable[], input: Record<string, string>) {
  return variables
    .map((item) => `${item.id}=${(input[item.id] || '').trim()}`)
    .join('；')
}

function getNodeRunVariables(block: ReturnType<typeof getBlock> | null): WorkflowStarterVariable[] {
  if (!block) return []
  return (block.runtimeInputs ?? block.inputs).map((input) => ({
    id: input.id,
    type: 'text',
    label: input.title,
    required: true,
  }))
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
      next[item.id] = item.defaultValue || current[item.id] || ''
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

function toCanvasSnapshot(workflow: WorkflowDefinition) {
  const nodes: Node[] = workflow.nodes.map((node) => {
    const blockType = normalizeBlockType(node.type)
    const block = getBlock(blockType)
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
        stepStatus: null,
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
  const [rightPanelWidth, setRightPanelWidth] = useState(420)
  const [terminalHeight, setTerminalHeight] = useState(258)
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false)
  const isFullscreen = useCanvasStore((s) => s.isFullscreen)

  // ── Sidebar conversation history ──
  const [sidebarConversations, setSidebarConversations] = useState<SidebarConversation[]>([])
  const [sidebarConversationsLoading, setSidebarConversationsLoading] = useState(false)
const [sidebarConversationsError, setSidebarConversationsError] = useState<string | null>(null)
  const [sidebarConversationMenuId, setSidebarConversationMenuId] = useState<string | null>(null)
  const [renamingConversationId, setRenamingConversationId] = useState<string | null>(null)
  const [renamingConversationTitle, setRenamingConversationTitle] = useState('')
  const [sidebarDeleteTarget, setSidebarDeleteTarget] = useState<SidebarDeleteTarget | null>(null)
  const [isDeletingSidebarItem, setIsDeletingSidebarItem] = useState(false)
  const [isConversationHistoryCollapsed, setIsConversationHistoryCollapsed] = useState(false)
  const [isWorkflowListCollapsed, setIsWorkflowListCollapsed] = useState(false)
  const currentConversationId = useConversationStore((s) => s.conversationId)

  // ── Workflow canvas store ──
  const setCanvasNodes = useWorkflowStore((state) => state.setNodes)
  const setCanvasEdges = useWorkflowStore((state) => state.setEdges)
  const loadFromSnapshot = useWorkflowStore((state) => state.loadFromSnapshot)
  const applyRunPath = useWorkflowStore((state) => state.applyRunPath)
  const setWorkflowName = useWorkflowStore((state) => state.setWorkflowName)
  const autoSave = useAutoSave()
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId)
  const selectNode = useWorkflowStore((state) => state.selectNode)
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
  } = useExecutionStore()

  // ── SSE 流式执行 ──
  const { execute: executeStream, cancel: cancelWorkflowRun } = useWorkflowStream()
  const { generate: generateStream, cancel: cancelGenerateStream } = useGenerateStream()
  const { send: agentChatSend, cancel: cancelAgentChat } = useAgentChatStream()

  // ── Local state (kept in page.tsx) ──
  const [openWorkflowMenuId, setOpenWorkflowMenuId] = useState<string | null>(null)
  const [renamingWorkflowId, setRenamingWorkflowId] = useState<string | null>(null)
  const [renamingWorkflowName, setRenamingWorkflowName] = useState('')
  const [workflowPrompt, setWorkflowPrompt] = useState(initialWorkflowPrompt)
  const [isGeneratingWorkflow, setIsGeneratingWorkflow] = useState(false)
  const [pendingWorkflowPreview, setPendingWorkflowPreview] = useState<PendingWorkflowPreview | null>(null)
  const [isApplyingWorkflowPreview, setIsApplyingWorkflowPreview] = useState(false)
  const [runDialogMode, setRunDialogMode] = useState<'workflow' | 'node-run' | 'node-debug' | null>(null)
  const [, setNodeSchemaVersion] = useState(0)
  const [pendingWorkflowPublication, setPendingWorkflowPublication] = useState<PendingWorkflowPublication | null>(null)
  const [isPublishingWorkflow, setIsPublishingWorkflow] = useState(false)
  const [isManagingWorkflowPublication, setIsManagingWorkflowPublication] = useState(false)
  const resolveApproval = useCallback(async (decision: 'approve' | 'reject') => {
    const currentRun = useExecutionStore.getState().workflowRun
    if (!currentRun?.approvalId) return
    const response = await resolveWorkflowRunApproval(currentRun.id, currentRun.approvalId, decision)
    useExecutionStore.getState().setWorkflowRun(response.run)
    await useExecutionStore.getState().loadWorkflowRuns(currentRun.workflowId)
  }, [])
  const runStarterVariables = useMemo(
    () => getCanvasStarterVariables(canvasNodes).length
      ? getCanvasStarterVariables(canvasNodes)
      : getStarterVariables(workflow),
    [canvasNodes, workflow],
  )
  const selectedNodeRunVariables = useMemo(
    () => getNodeRunVariables(selectedBlockConfig),
    [selectedBlockConfig],
  )
  const selectedNodePinnedOutputs = useMemo(() => {
    if (!selectedNodeId) return []
    const selected = canvasNodes.find((node) => node.id === selectedNodeId)
    const bindings = (selected?.data as { dataBindings?: Array<{ sourceNodeId?: string }> } | undefined)?.dataBindings || []
    return [...new Set(bindings.map((binding) => binding.sourceNodeId).filter(Boolean) as string[])].map((nodeId) => {
      const source = canvasNodes.find((node) => node.id === nodeId)
      const sourceName = String((source?.data as { name?: string } | undefined)?.name || nodeId)
      return { id: nodeId, label: `${sourceName} 的输出` }
    })
  }, [canvasNodes, selectedNodeId])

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
  const conversationRenameCancelledRef = useRef(false)
  const workflowRenameCancelledRef = useRef(false)

  async function applyWorkflowWithCanvasReplay(
    nextWorkflow: WorkflowDefinition,
    diff?: WorkflowDiff,
    options: { activateModule?: boolean; isNewWorkflow?: boolean } = {},
  ) {
    canvasReplayAbortRef.current?.abort()
    const controller = new AbortController()
    canvasReplayAbortRef.current = controller
    canvasStreamingRef.current = true
    lastSyncTimeRef.current = Date.now()
    setWorkflowName(nextWorkflow.name)
    if (options.activateModule !== false) setActiveModule('workflow')

    try {
      await replayWorkflowCanvas(nextWorkflow, diff, {
        signal: controller.signal,
        delayMs: 170,
      })
      if (controller.signal.aborted) return false
      skipConversationLoadRef.current = true

      // 关键修复：根据 isNewWorkflow 标志决定如何更新工作流列表
      if (options.isNewWorkflow) {
        // 全新工作流：总是添加到列表头部，保留所有现有工作流
        setWorkflows((current) => [nextWorkflow, ...current])
      } else {
        // 编辑现有工作流：替换相同ID的工作流
        setWorkflows((current) => [nextWorkflow, ...current.filter((item) => item.id !== nextWorkflow.id)])
      }

      setWorkflow(nextWorkflow)
      lastSyncTimeRef.current = Date.now()
      return true
    } finally {
      if (canvasReplayAbortRef.current === controller) {
        canvasReplayAbortRef.current = null
        canvasStreamingRef.current = false
      }
    }
  }

  // ── 节点复制粘贴剪贴板 ──
  const clipboardRef = useRef<Array<{ blockType: string; name: string; subBlockValues: Record<string, unknown> }>>([])

  useEffect(() => { void loadWorkflows() }, [])

  // Keep the canvas projection aligned with the backend schema that is also
  // supplied to the workflow Copilot. UI-only presentation stays client-side.
  useEffect(() => {
    void apiGet<{ nodes?: Parameters<typeof hydrateBlockSchemas>[0] }>('/workflows/node-schemas')
      .then(({ nodes }) => {
        if (nodes) {
          hydrateBlockSchemas(nodes)
          setNodeSchemaVersion((version) => version + 1)
        }
      })
      .catch(() => {
        // The static registry remains a safe offline fallback during startup.
      })
  }, [])

  const resizeRightPanel = useCallback((event: React.PointerEvent<HTMLDivElement>) => {
    event.preventDefault()
    const startX = event.clientX
    const startWidth = rightPanelWidth
    const studio = event.currentTarget.closest<HTMLElement>('.workflowStudio')
    let nextWidth = startWidth
    const onMove = (moveEvent: PointerEvent) => {
      nextWidth = Math.max(340, Math.min(720, startWidth - (moveEvent.clientX - startX)))
      studio?.style.setProperty('--right-panel-width', `${nextWidth}px`)
    }
    const onUp = () => {
      setRightPanelWidth(nextWidth)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }, [rightPanelWidth])

  const resizeTerminal = useCallback((event: React.PointerEvent<HTMLDivElement>) => {
    event.preventDefault()
    const startY = event.clientY
    const startHeight = terminalHeight
    const canvasPane = event.currentTarget.closest<HTMLElement>('.canvasPane')
    let nextHeight = startHeight
    const onMove = (moveEvent: PointerEvent) => {
      const maxHeight = Math.max(280, Math.min(560, window.innerHeight * .68))
      nextHeight = Math.max(180, Math.min(maxHeight, startHeight - (moveEvent.clientY - startY)))
      canvasPane?.style.setProperty('--terminal-height', `${nextHeight}px`)
    }
    const onUp = () => {
      setTerminalHeight(nextHeight)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
    document.body.style.cursor = 'row-resize'
    document.body.style.userSelect = 'none'
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }, [terminalHeight])

  // hydration 完成后从 localStorage 恢复状态（避免 SSR hydration 不匹配）
  useEffect(() => {
    const saved = localStorage.getItem('qianzhi_activeModule')
    const requestedModule = new URLSearchParams(window.location.search).get('module')
    setIsConversationHistoryCollapsed(
      localStorage.getItem('qianzhi_sidebar_conversations_collapsed') === 'true',
    )
    setIsWorkflowListCollapsed(
      localStorage.getItem('qianzhi_sidebar_workflows_collapsed') === 'true',
    )
    if (requestedModule === 'workflow') {
      setActiveModule('workflow')
    } else if (saved === 'workflow' || saved === 'logs' || saved === 'chat') {
      setActiveModule(saved)
    } else if (saved === 'agents' || saved === 'integrations') {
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
    if (!sidebarConversationMenuId) return
    function closeConversationMenu(event: PointerEvent) {
      if (!(event.target as HTMLElement).closest('[data-conversation-menu]')) {
        setSidebarConversationMenuId(null)
      }
    }
    document.addEventListener('pointerdown', closeConversationMenu)
    return () => document.removeEventListener('pointerdown', closeConversationMenu)
  }, [sidebarConversationMenuId])

  useEffect(() => {
    if (!openWorkflowMenuId) return
    function closeWorkflowMenu(event: PointerEvent) {
      if (!(event.target as HTMLElement).closest('[data-workflow-menu]')) {
        setOpenWorkflowMenuId(null)
      }
    }
    document.addEventListener('pointerdown', closeWorkflowMenu)
    return () => document.removeEventListener('pointerdown', closeWorkflowMenu)
  }, [openWorkflowMenuId])

  useEffect(() => {
    if (!sidebarDeleteTarget || isDeletingSidebarItem) return
    function closeDeleteDialog(event: KeyboardEvent) {
      if (event.key === 'Escape') setSidebarDeleteTarget(null)
    }
    window.addEventListener('keydown', closeDeleteDialog)
    return () => window.removeEventListener('keydown', closeDeleteDialog)
  }, [isDeletingSidebarItem, sidebarDeleteTarget])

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

      // 没有缓存或缓存失效：不主动创建空会话，等第一条消息发送时由后端懒创建
      const nextConversation = useConversationStore.getState()
      nextConversation.setWorkflowContext(workflow.id, null)
      nextConversation.replaceMessages([])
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

    const { nodes, edges } = toCanvasSnapshot(workflow)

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
  }, [loadFromSnapshot, setWorkflowName, workflow])

  useEffect(() => {
    // Run coloring is transient. Apply it to the current canvas in place so an
    // unsaved node cannot be replaced by the last persisted workflow snapshot.
    applyRunPath(lastRunPath)
  }, [applyRunPath, lastRunPath, workflow?.id])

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
    const requestedWorkflowId = new URLSearchParams(window.location.search).get('workflowId')
    const savedWorkflowId = localStorage.getItem('qianzhi_workflowId')
    const targetWorkflowId = requestedWorkflowId || savedWorkflowId
    if (targetWorkflowId) {
      const targetWorkflow = loaded.find((item) => item.id === targetWorkflowId)
      if (targetWorkflow) {
        setWorkflow(targetWorkflow)
        localStorage.setItem('qianzhi_workflowId', targetWorkflow.id)
        return
      }
    }
    setWorkflow(workflow || loaded[0])
  }

  async function handleWorkflowCheckpointRestored(workflowId: string) {
    const restored = await apiGet<WorkflowDefinition & { error?: string }>(`/workflows/${encodeURIComponent(workflowId)}`)
    if (!restored.id) throw new Error(restored.error || '检查点已恢复，但无法重新加载工作流')
    setWorkflows((items) => [restored, ...items.filter((item) => item.id !== workflowId)])
    setWorkflow(restored)
    setWorkflowRun(null)
    setSelectedRunId(null)
    setWorkflowError('')
  }

  async function generateWorkflow(event?: FormEvent<HTMLFormElement>, attachments?: UploadedFile[]) {
    event?.preventDefault()
    if (!workflowPrompt.trim() || isGeneratingWorkflow) return
    const prompt = workflowPrompt.trim()
    const conversation = useConversationStore.getState()
    const currentWorkflow = workflow
    const currentConversationId = conversation.workflowId === currentWorkflow?.id ? conversation.conversationId : null
    conversation.setWorkflowContext(currentWorkflow?.id || null, currentConversationId)
    const workflowContextKey = useConversationStore.getState().contextKey
    conversation.addUserMessage(prompt, workflowContextKey)
    conversation.setGenerating(true, workflowContextKey)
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
        conversation.clearGenerationSteps(workflowContextKey)
        const ensureAssistantMessage = () => {
          if (assistantStarted) return
          conversation.addAssistantMessage('', undefined, workflowContextKey)
          assistantStarted = true
        }
        await generateStream(prompt, {
          onWorkflow: (updatedWorkflow, _generationTime, meta) => {
            editMeta = mergeDefined(editMeta, { ...meta, workflow: updatedWorkflow })
          },
          onChunk: (text) => {
            ensureAssistantMessage()
            streamedText += text
            conversation.updateLastAssistantMessage(streamedText, undefined, workflowContextKey)
          },
          onDone: async (_totalTime, meta) => {
            editMeta = mergeDefined(editMeta, meta)
            const completedActivities = [
              ...useConversationStore.getState().getContextSnapshot(workflowContextKey).generationActivities,
            ]
            if (editMeta.conversationId) {
              conversation.setConversationId(editMeta.conversationId, workflowContextKey)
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
            conversation.setGenerating(false, workflowContextKey)
            conversation.clearGenerationSteps(workflowContextKey)
            setIsGeneratingWorkflow(false)
            const previewId = extractWorkflowPreviewId(editMeta)
            let completionFallback = manualReviewRequired
              ? '已生成变更预览，请确认后应用。'
              : '已完成本轮修改。'
            const workflowChanged = editMeta.workflow
              ? hasWorkflowContentChanged(currentWorkflow, editMeta.workflow)
              : false
            if (editMeta.workflow && !workflowChanged) {
              const noChangeMessage = '本轮未产生可应用的工作流变更，请换一种更具体的描述后重试。'
              completionFallback = noChangeMessage
              setWorkflowError(noChangeMessage)
              useToastStore.getState().addToast('info', noChangeMessage)
            } else if (editMeta.workflow && previewId) {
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
            } else if (editMeta.workflow && manualReviewRequired) {
              const missingPreviewMessage = '后端未返回预览确认凭证，本次变更未应用到画布，请重新生成。'
              completionFallback = missingPreviewMessage
              setWorkflowError(missingPreviewMessage)
              useToastStore.getState().addToast('error', missingPreviewMessage)
            } else if (editMeta.workflow) {
              const canvasApplied = await applyWorkflowWithCanvasReplay(
                editMeta.workflow,
                editMeta.workflowDiff,
                { activateModule: false },
              )
              if (canvasApplied) {
                setWorkflowError('')
                useToastStore.getState().addToast('success', '工作流修改已应用，画布已同步最新结果。')
              } else {
                const interruptedMessage = '工作流修改已应用，但画布同步被中止，请重新打开该工作流刷新画布。'
                completionFallback = interruptedMessage
                setWorkflowError(interruptedMessage)
                useToastStore.getState().addToast('error', interruptedMessage)
              }
            }
            if (!assistantStarted) {
              conversation.addAssistantMessage(
                completionFallback,
                assistantMeta,
                workflowContextKey,
              )
            } else {
              conversation.updateLastAssistantMessage(
                streamedText || completionFallback,
                assistantMeta,
                workflowContextKey,
              )
            }
          },
          onError: (err) => {
            setWorkflowError(err)
            conversation.addAssistantMessage(`抱歉，${err}`, undefined, workflowContextKey)
            conversation.setGenerating(false, workflowContextKey)
            conversation.clearGenerationSteps(workflowContextKey)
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
          contextKey: workflowContextKey,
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
            conversation.addAssistantMessage('', undefined, workflowContextKey)
            void applyWorkflowWithCanvasReplay(wf, undefined, { activateModule: false })
          },
          onChunk: (text) => {
            streamedText += text
            conversation.updateLastAssistantMessage(streamedText, undefined, workflowContextKey)
          },
          onDone: () => {
            setIsGeneratingWorkflow(false)
            conversation.setGenerating(false, workflowContextKey)
            conversation.clearGenerationSteps(workflowContextKey)
          },
          onError: (err) => {
            setIsGeneratingWorkflow(false)
            conversation.setGenerating(false, workflowContextKey)
            conversation.clearGenerationSteps(workflowContextKey)
            conversation.addAssistantMessage(`抱歉，${err}`, undefined, workflowContextKey)
          },
        }, { workflowId: currentWorkflow?.id || null, contextKey: workflowContextKey })
        return
      }
    } catch (e) {
      const errMsg = e instanceof DOMException && e.name === 'AbortError' ? '生成超时，请稍后重试' : (e instanceof Error ? e.message : '生成工作流失败')
      setWorkflowError(errMsg)
      conversation.setGenerating(false, workflowContextKey)
      conversation.clearGenerationSteps(workflowContextKey)
      conversation.addAssistantMessage(`抱歉，${errMsg}`, undefined, workflowContextKey)
    } finally {
      if (!isStreamingPath) {
        setIsGeneratingWorkflow(false)
        conversation.setGenerating(false, workflowContextKey)
        conversation.clearGenerationSteps(workflowContextKey)
      }
    }
  }

  function cancelWorkflowGeneration() {
    const conversation = useConversationStore.getState()
    const workflowContextKey = conversation.contextKey
    cancelGenerateStream(workflowContextKey)
    canvasReplayAbortRef.current?.abort()
    canvasReplayAbortRef.current = null
    canvasStreamingRef.current = false
    setIsGeneratingWorkflow(false)
    conversation.setGenerating(false, workflowContextKey)
    conversation.clearGenerationSteps(workflowContextKey)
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
    // 不主动创建空会话，仅清除前端状态；第一条消息发送时由后端懒创建
    const store = useConversationStore.getState()
    store.setWorkflowContext(workflow.id, null)
    store.replaceMessages([])
    store.clearGenerationSteps()
    store.setGenerating(false)
    localStorage.removeItem(getConversationStorageKey(workflow.id))
    setPendingWorkflowPreview(null)
    setWorkflowPrompt('')
    setWorkflowError('')
  }

  // ── Sidebar conversation history ──
  async function loadSidebarConversations() {
    setSidebarConversationsLoading(true)
    setSidebarConversationsError(null)
    try {
      const data = await apiGet<{ conversations: SidebarConversation[] }>(
        '/conversations/conversations?surface=workspace_agent&limit=100',
      )
      setSidebarConversations(data.conversations || [])
    } catch (error) {
      setSidebarConversationsError(getErrorMessage(error, '加载对话记录失败'))
    } finally {
      setSidebarConversationsLoading(false)
    }
  }

  async function deleteSidebarConversation(convId: string) {
    setSidebarConversationMenuId(null)
    try {
      await apiDelete(`/conversations/conversations/${convId}`)
      setSidebarConversations((prev) => prev.filter((c) => c.id !== convId))
      // 如果删除的是当前对话，清空聊天
      const current = useConversationStore.getState()
      if (current.conversationId === convId) {
        current.clear()
      }
      return true
    } catch (error) {
      useToastStore.getState().addToast('error', getErrorMessage(error, '删除会话失败'))
      return false
    }
  }

  async function updateSidebarConversation(
    conversation: SidebarConversation,
    patch: { title?: string; pinned?: boolean },
  ) {
    try {
      const data = await apiPatch<{ conversation: SidebarConversation }>(
        `/conversations/conversations/${conversation.id}`,
        patch,
      )
      setSidebarConversations((current) => {
        const next = current.map((item) => item.id === conversation.id ? data.conversation : item)
        return sortPinnedItems(next)
      })
      return true
    } catch (error) {
      useToastStore.getState().addToast('error', getErrorMessage(error, '更新会话失败'))
      return false
    }
  }

  function startConversationRename(conversation: SidebarConversation) {
    conversationRenameCancelledRef.current = false
    setRenamingConversationId(conversation.id)
    setRenamingConversationTitle(conversation.title || '')
    setSidebarConversationMenuId(null)
  }

  async function submitConversationRename(conversation: SidebarConversation) {
    if (renamingConversationId !== conversation.id) return
    const cancelled = conversationRenameCancelledRef.current
    conversationRenameCancelledRef.current = false
    const title = renamingConversationTitle.trim()
    setRenamingConversationId(null)
    setRenamingConversationTitle('')
    if (cancelled || !title || title === conversation.title) return
    await updateSidebarConversation(conversation, { title })
  }

  async function renameSidebarConversation(convId: string) {
    const conversation = sidebarConversations.find((item) => item.id === convId)
    if (!conversation) return
    const title = window.prompt('重命名对话', conversation.title || '未命名对话')?.trim()
    setSidebarConversationMenuId(null)
    if (!title || title === conversation.title) return
    try {
      const data = await apiPut<{ conversation: { title: string; updatedAt: string } }>(
        `/conversations/conversations/${convId}`,
        { title },
      )
      setSidebarConversations((items) => items.map((item) => (
        item.id === convId
          ? { ...item, title: data.conversation.title, updatedAt: data.conversation.updatedAt }
          : item
      )))
    } catch {
      useToastStore.getState().addToast('error', '重命名对话失败，请稍后重试')
    }
  }

  function selectSidebarConversation(conv: { id: string; surface: string }) {
    const conversationStore = useConversationStore.getState()
    conversationStore.setWorkflowContext(null, conv.id)
    const targetContextKey = useConversationStore.getState().contextKey
    setActiveModule('chat')
    void (async () => {
      try {
        const data = await apiGet<{ messages: Array<{ id: string; role: string; content: string; toolCalls?: unknown[]; workflowDiff?: unknown; metadata?: Record<string, unknown>; createdAt?: string }> }>(
          `/conversations/conversations/${conv.id}/messages`,
        )
        const latestStore = useConversationStore.getState()
        if (latestStore.getContextSnapshot(targetContextKey).isGenerating) return
        latestStore.replaceMessages(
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
          targetContextKey,
        )
      } catch {
        // 保留本地快照；后台流仍可能在该会话继续写入。
      }
    })()
  }

  async function refreshPersistedConversationMessages(conversationId: string) {
    try {
      const history = await fetchConversationMessages(conversationId, 100)
      const current = useConversationStore.getState()
      if (current.conversationId !== conversationId || current.isGenerating) return
      current.replaceMessages(toConversationStoreMessages(history), current.contextKey)
    } catch {
      // 流式结果已在本地完成，持久化 ID 同步失败不覆盖当前可见消息。
    }
  }

  async function rewindChatToMessage(messageId: string) {
    const conversation = useConversationStore.getState()
    if (conversation.isGenerating) return null
    const target = conversation.messages.find((message) => message.id === messageId && message.role === 'user')
    if (!target) return null

    try {
      if (conversation.conversationId && !messageId.startsWith('msg-')) {
        await apiDelete(
          `/conversations/conversations/${conversation.conversationId}/messages/${messageId}/tail`,
        )
      }
      const content = useConversationStore.getState().editUserMessage(messageId)
      useConversationStore.getState().clearGenerationSteps()
      useToastStore.getState().addToast('info', '已从编辑位置重新发送。')
      void loadSidebarConversations()
      return content
    } catch (error) {
      useToastStore.getState().addToast('error', getErrorMessage(error, '回退会话失败'))
      return null
    }
  }

  async function newChat() {
    setActiveModule('chat')
    const store = useConversationStore.getState()
    store.startNewChatContext()
    // 不主动创建空会话，等第一条消息发送时由后端懒创建
  }

  const [agentApprovalMode, setAgentApprovalMode] = useState<'full_access' | 'ask_every_time' | 'risk_only'>('risk_only')

  async function handleChatSend(
    prompt: string,
    attachments?: UploadedFile[],
    resourceRefs?: AgentResourceRef[],
    surface: AgentSurface = 'workspace_agent',
    approvedToolCallKeys?: string[],
    approvalId?: string,
  ) {
    const conversation = useConversationStore.getState()
    let chatContextKey = conversation.contextKey
    let streamConversationId = conversation.conversationId
    if (!approvedToolCallKeys?.length) conversation.addUserMessage(prompt, chatContextKey)
    conversation.setGenerating(true, chatContextKey)
    setWorkflowError('')
    setWorkflowPrompt('')
    if (!approvedToolCallKeys?.length) conversation.addAssistantMessage('', undefined, chatContextKey)
    let streamedText = ''

    // 检查用户是否在资源引用中选择了工作流（表示想编辑该工作流）
    const referencedWorkflowRef = resourceRefs?.find((ref) => ref.type === 'workflow')
    const referencedWorkflowId = referencedWorkflowRef?.id

    if (!streamConversationId) {
      try {
        const created = await apiPost<{ conversation: SidebarConversation }>(
          '/conversations/conversations',
          {
            surface,
            title: displayConversationTitle(prompt).slice(0, 80),
          },
        )
        streamConversationId = created.conversation.id
        chatContextKey = conversation.promoteChatContext(streamConversationId, chatContextKey)
        setSidebarConversations((current) => sortPinnedItems([
          created.conversation,
          ...current.filter((item) => item.id !== created.conversation.id),
        ]))
      } catch (error) {
        conversation.updateLastAssistantMessage(
          `抱歉，${getErrorMessage(error, '创建会话失败')}`,
          undefined,
          chatContextKey,
        )
        conversation.setGenerating(false, chatContextKey)
        conversation.clearGenerationSteps(chatContextKey)
        return
      }
    }

    await agentChatSend({
      surface,
      prompt,
      contextKey: chatContextKey,
      conversationId: streamConversationId,
      workflowId: referencedWorkflowId,
      attachments: attachments?.map((f) => ({ id: f.id, url: f.url, name: f.name, size: f.size, contentType: f.contentType })),
      resourceRefs,
      approvalMode: agentApprovalMode,
      approvedToolCallKeys,
      approvalId,
    }, {
      onChunk: (text) => {
        streamedText += text
        conversation.updateLastAssistantMessage(streamedText, undefined, chatContextKey)
      },
      onDone: (meta) => {
        const snapshot = useConversationStore.getState().getContextSnapshot(chatContextKey)
        const completedActivities = [
          ...snapshot.generationActivities,
        ]
        const completedSteps = [
          ...snapshot.generationSteps,
        ]
        if (meta?.conversationId) {
          conversation.setConversationId(meta.conversationId, chatContextKey)
          void loadSidebarConversations()
        }
        conversation.updateLastAssistantMessage(streamedText || '回复为空', {
          toolCalls: meta?.toolCalls as any,
          workflowDiff: meta?.workflowDiff as any,
          metadata: {
            citations: meta?.citations || [],
            generationSteps: completedSteps,
            generationActivities: completedActivities,
            approvalRequests: meta?.approvalRequests || [],
            selectedSkill: meta?.selectedSkill || null,
            loadedSkills: meta?.loadedSkills || [],
            skillExecutions: meta?.skillExecutions || [],
          },
        }, chatContextKey)
        if (meta?.workflow) {
          const wf = meta.workflow as unknown as WorkflowDefinition
          // 关键修复：判断是编辑已有工作流还是创建新工作流
          // 1. 如果用户在资源引用中选择了工作流 → 编辑模式
          // 2. 如果用户之前已选中某个工作流且ID匹配 → 编辑模式
          // 3. 否则 → 创建新工作流模式
          const isEditingReferencedWorkflow = referencedWorkflowId && referencedWorkflowId === wf.id
          const isEditingCurrentWorkflow = workflow && workflow.id === wf.id
          const isNewWorkflow = !isEditingReferencedWorkflow && !isEditingCurrentWorkflow

          void applyWorkflowWithCanvasReplay(wf, meta.workflowDiff as WorkflowDiff | undefined, {
            isNewWorkflow,
          })
        }
        conversation.setGenerating(false, chatContextKey)
        conversation.clearGenerationSteps(chatContextKey)
        if (meta?.conversationId) {
          conversation.promoteChatContext(meta.conversationId, chatContextKey)
          void refreshPersistedConversationMessages(meta.conversationId)
        }
      },
      onError: (err) => {
        conversation.addAssistantMessage(`抱歉，${err}`, undefined, chatContextKey)
        conversation.setGenerating(false, chatContextKey)
        conversation.clearGenerationSteps(chatContextKey)
      },
    })
  }

  async function approvePendingToolCalls(approvalId: string, keys: string[]) {
    if (!approvalId || !keys.length) return
    await handleChatSend(
      '继续执行已批准操作',
      undefined,
      undefined,
      'workspace_agent',
      keys,
      approvalId,
    )
  }

  function requestWorkflowRun() {
    if (!workflow || isRunningWorkflow) return
    setWorkflowError('')
    setRunDialogMode('workflow')
  }

  function requestSelectedNodeRun(mode: 'run' | 'debug' = 'run') {
    if (!selectedNodeId || !workflow || isRunningNode) return
    setWorkflowError('')
    setRunDialogMode(mode === 'debug' ? 'node-debug' : 'node-run')
  }

  // ── Wrapper: 从一次性运行窗口启动 SSE，不把输入回写到节点配置 ──
  async function submitRunDialog(values: Record<string, string>, pinnedOutputs: Record<string, string> = {}) {
    if (!workflow || !runDialogMode) return
    const nodeRunVariables = selectedNodeRunVariables
    const nodeAcceptsInput = nodeRunVariables.length > 0
    const variables = runDialogMode === 'workflow' ? runStarterVariables : nodeRunVariables
    const serializedInput = serializeStarterVariableInputs(variables, values)

    setWorkflowInput(values)
    setWorkflowError('')
    // 单节点测试只验证当前节点能力，不要求整个画布已经组成合法工作流。
    // 完整流程运行仍需先保存并由后端执行工作流合法性校验。
    if (runDialogMode === 'workflow') {
      await saveWorkflowState({ throwOnError: true })
    }

    if (runDialogMode === 'workflow') {
      void executeStream({
        workflowId: workflow.id,
        input: serializedInput,
      })
      return
    }

    if (!selectedNodeId) throw new Error('请选择要执行的节点。')
    setRightTab('config')
    // 单节点测试必须使用当前画布快照，而不是最近一次保存到数据库的定义。
    // 这让刚新增或刚修改的节点也能被正确测试，同时不会触发整图保存门禁。
    const workflowSnapshot: WorkflowDefinition = {
      ...workflow,
      nodes: canvasNodes.map((node) => {
        const data = node.data as {
          blockType?: string
          name?: string
          subBlockValues?: Record<string, unknown>
          dataBindings?: WorkflowDefinition['nodes'][number]['dataBindings']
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
          dataBindings: data.dataBindings || [],
          enabled: data.enabled !== false,
          position: node.position,
        } as WorkflowDefinition['nodes'][number]
      }),
      edges: canvasEdges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        sourceHandle: edge.sourceHandle,
        targetHandle: edge.targetHandle,
      })),
      updatedAt: new Date().toISOString(),
    }
    void executeStream({
      workflowId: workflow.id,
      input: nodeAcceptsInput ? serializedInput : '',
      nodeId: selectedNodeId,
      workflowSnapshot: workflowSnapshot as unknown as Record<string, unknown>,
      pinnedStepOutputs: Object.fromEntries(Object.entries(pinnedOutputs).filter(([, value]) => value.trim())),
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
            variables: [],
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
            outputs: [{ variable: 'result', value: '{{start.output}}' }],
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
          dataBindings?: WorkflowDefinition['nodes'][number]['dataBindings']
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
          dataBindings: data.dataBindings || [],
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
      const data = await apiPut<{ workflow?: WorkflowDefinition }>(
        `/workflows/${nextWorkflow.id}/state`,
        toWorkflowSavePayload(nextWorkflow),
      )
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

  async function publishWorkflowAsTool() {
    if (!workflow) return
    try {
      await saveWorkflowState({ throwOnError: true, silent: true })
      const normalizedId = workflow.id.toLowerCase().replace(/[^a-z0-9_]/g, '_').replace(/^_+/, '')
      const toolKey = `wf_${normalizedId || 'workflow'}`.slice(0, 64)
      const preview = await apiPost<{
        sourceWorkflowHash: string
        nextVersion: number
        currentToolKey?: string | null
        currentDisplayName?: string | null
        currentDescription?: string | null
        warnings?: string[]
      }>(
        `/workflows/${workflow.id}/tool-publications/preview`,
        {},
      )
      const publication = preview.currentToolKey
        ? await apiGet<WorkflowPublicationSummary>(`/workflows/${workflow.id}/tool-publications`)
        : null
      setPendingWorkflowPublication({
        workflowId: workflow.id,
        workflowName: workflow.name,
        sourceWorkflowHash: preview.sourceWorkflowHash,
        warnings: preview.warnings || [],
        values: {
          toolKey: preview.currentToolKey || toolKey,
          displayName: preview.currentDisplayName || workflow.name,
          description: preview.currentDescription || workflow.description || `执行工作流：${workflow.name}`,
          version: preview.nextVersion || 1,
          ...defaultPublishSurfaceValues(publication),
        },
        publication,
      })
    } catch (error) {
      useToastStore.getState().addToast('error', getErrorMessage(error, '准备发布工作流工具失败'))
      throw error
    }
  }

  async function confirmWorkflowToolPublication(values: WorkflowPublishValues) {
    if (!pendingWorkflowPublication) return
    setIsPublishingWorkflow(true)
    try {
      const published = await apiPost<{ registryName: string; revisions: Array<{ version: number; active: boolean }> }>(
        `/workflows/${pendingWorkflowPublication.workflowId}/tool-publications`,
        {
          toolKey: values.toolKey,
          displayName: values.displayName,
          description: values.description,
          version: values.version,
          sourceWorkflowHash: pendingWorkflowPublication.sourceWorkflowHash,
          toolEnabled: values.toolEnabled,
          assistantEnabled: values.assistantEnabled,
          apiEnabled: values.apiEnabled,
          assistantWelcomeMessage: values.assistantWelcomeMessage,
        },
      )
      const activeVersion = published.revisions.find((item) => item.active)?.version
      useToastStore.getState().addToast(
        'success',
        `已发布为 ${published.registryName}${activeVersion ? `（v${activeVersion}）` : ''}`,
      )
      setPendingWorkflowPublication(null)
    } catch (error) {
      const message = getErrorMessage(error, '发布工作流工具失败')
      useToastStore.getState().addToast('error', message)
      throw new Error(message)
    } finally {
      setIsPublishingWorkflow(false)
    }
  }

  function replacePendingPublication(publication: WorkflowPublicationSummary) {
    setPendingWorkflowPublication((current) => current ? { ...current, publication } : current)
  }

  async function toggleWorkflowToolEnabled() {
    const current = pendingWorkflowPublication
    if (!current?.publication) return
    setIsManagingWorkflowPublication(true)
    try {
      const publication = await apiPatch<WorkflowPublicationSummary>(
        `/workflows/${current.workflowId}/tool-publications`,
        { enabled: !current.publication.enabled },
      )
      replacePendingPublication(publication)
      useToastStore.getState().addToast(
        'success',
        publication.enabled ? '工作流工具已重新启用' : '工作流工具已停用',
      )
    } catch (error) {
      throw new Error(getErrorMessage(error, '更新工具状态失败'))
    } finally {
      setIsManagingWorkflowPublication(false)
    }
  }

  async function activateWorkflowToolRevision(revisionId: string) {
    const current = pendingWorkflowPublication
    if (!current?.publication) return
    setIsManagingWorkflowPublication(true)
    try {
      const publication = await apiPost<WorkflowPublicationSummary>(
        `/workflows/${current.workflowId}/tool-publications/revisions/${encodeURIComponent(revisionId)}/activate`,
        {},
      )
      replacePendingPublication(publication)
      const activeVersion = publication.revisions.find((item) => item.active)?.version
      useToastStore.getState().addToast('success', `已切换到发布版本 v${activeVersion || '-'}`)
    } catch (error) {
      throw new Error(getErrorMessage(error, '切换发布版本失败'))
    } finally {
      setIsManagingWorkflowPublication(false)
    }
  }

  async function unpublishWorkflowTool() {
    const current = pendingWorkflowPublication
    if (!current?.publication) return
    setIsManagingWorkflowPublication(true)
    try {
      await apiDelete(`/workflows/${current.workflowId}/tool-publications`)
      setPendingWorkflowPublication(null)
      useToastStore.getState().addToast('success', '已解除工作流工具发布')
    } catch (error) {
      throw new Error(getErrorMessage(error, '解除发布失败'))
    } finally {
      setIsManagingWorkflowPublication(false)
    }
  }

  function startWorkflowRename(item: WorkflowDefinition) {
    workflowRenameCancelledRef.current = false
    setRenamingWorkflowId(item.id)
    setRenamingWorkflowName(item.name)
    setOpenWorkflowMenuId(null)
  }

  async function commitWorkflowRename(item: WorkflowDefinition) {
    if (renamingWorkflowId !== item.id) return
    const cancelled = workflowRenameCancelledRef.current
    workflowRenameCancelledRef.current = false
    const name = renamingWorkflowName.trim()
    setRenamingWorkflowId(null)
    setRenamingWorkflowName('')
    if (cancelled || !name || name === item.name) return

    const next = { ...item, name, updatedAt: new Date().toISOString() }
    setWorkflows((items) => items.map((candidate) => candidate.id === item.id ? next : candidate))
    if (workflow?.id === item.id) {
      setWorkflow(next)
      setWorkflowName(name)
    }

    try {
      const data = await apiPatch<{ workflow?: WorkflowDefinition }>(
        `/workflows/${item.id}`,
        { name },
      )
      const savedWorkflow = data.workflow || next
      setWorkflows((items) => items.map((candidate) => candidate.id === item.id ? savedWorkflow : candidate))
      if (useExecutionStore.getState().workflow?.id === item.id) {
        setWorkflow(savedWorkflow)
        setWorkflowName(savedWorkflow.name)
      }
    } catch (error) {
      setWorkflows((items) => items.map((candidate) => candidate.id === item.id ? item : candidate))
      if (useExecutionStore.getState().workflow?.id === item.id) {
        setWorkflow(item)
        setWorkflowName(item.name)
      }
      useToastStore.getState().addToast('error', getErrorMessage(error, '重命名失败，请稍后重试'))
    }
  }

  function copyWorkflow(id: string) {
    const cur = workflows.find((i) => i.id === id); if (!cur) return
    const now = new Date().toISOString()
    const copied = { ...cur, id: `wf_${Date.now()}`, name: `${cur.name} 副本`, createdAt: now, updatedAt: now }
    setWorkflows((i) => [copied, ...i]); setWorkflow(copied); setActiveModule('workflow')
  }

  async function updateWorkflowPinned(item: WorkflowDefinition) {
    setOpenWorkflowMenuId(null)
    try {
      const data = await apiPatch<{ workflow: WorkflowDefinition }>(
        `/workflows/${item.id}`,
        { pinned: !item.pinned },
      )
      setWorkflows((current) => sortPinnedItems(
        current.map((candidate) => candidate.id === item.id ? data.workflow : candidate),
      ))
      if (useExecutionStore.getState().workflow?.id === item.id) {
        setWorkflow(data.workflow)
      }
    } catch (error) {
      useToastStore.getState().addToast('error', getErrorMessage(error, '更新工作流失败'))
    }
  }

  async function deleteWorkflow(id: string) {
    try {
      await apiDelete(`/workflows/${id}`)
      const next = workflows.filter((item) => item.id !== id)
      const fallback = next[0] ?? createBlankWorkflow()
      setWorkflows(next.length ? next : [fallback])
      if (useExecutionStore.getState().workflow?.id === id) setWorkflow(fallback)
      return true
    } catch (error) {
      useToastStore.getState().addToast('error', getErrorMessage(error, '删除工作流失败'))
      return false
    }
  }

  async function confirmSidebarDelete() {
    if (!sidebarDeleteTarget || isDeletingSidebarItem) return
    setIsDeletingSidebarItem(true)
    const deleted = sidebarDeleteTarget.kind === 'conversation'
      ? await deleteSidebarConversation(sidebarDeleteTarget.id)
      : await deleteWorkflow(sidebarDeleteTarget.id)
    setIsDeletingSidebarItem(false)
    if (deleted) setSidebarDeleteTarget(null)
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
            <span>智能工作台</span>
            <img className="homeWorkspaceCaret" src="/home-ui/dropdown.png" alt="" />
          </Link>
          <button className="sidebarCollapseButton" onClick={() => setIsSidebarCollapsed((value) => !value)} title={isSidebarCollapsed ? '展开侧边栏' : '折叠侧边栏'} type="button">
            <img className="homeSidebarCollapse" src="/home-ui/collapse.png" alt="" />
          </button>
        </div>

        <div className="sidebarBody">
        <nav className="sidebarNav">
          <button className={activeModule === 'chat' ? 'active' : ''} onClick={newChat} title="新对话" type="button"><img className="homeSidebarIcon" src="/home-ui/new-chat.png" alt="" /><span>新对话</span></button>
          <Link className="sidebarAgentLink" href="/agents" title="智能体"><img className="homeSidebarIcon" src="/home-ui/agent.png" alt="" /><span>智能体</span></Link>
        </nav>

        <div className={`sidebarGroup sidebarConversationsGroup${isConversationHistoryCollapsed ? ' collapsed' : ''}`}>
          <div className="groupHeader">
            <button
              aria-expanded={!isConversationHistoryCollapsed}
              className="sidebarConversationToggle"
              onClick={() => setIsConversationHistoryCollapsed((current) => {
                const next = !current
                localStorage.setItem('qianzhi_sidebar_conversations_collapsed', String(next))
                return next
              })}
              title={isConversationHistoryCollapsed ? '展开对话记录' : '收起对话记录'}
              type="button"
            >
              <img className={`homeSidebarDisclosure${isConversationHistoryCollapsed ? ' collapsed' : ''}`} src="/home-ui/dropdown.png" alt="" />
              <span>对话记录</span>
            </button>
            <button aria-label="新建对话" className="sidebarGroupMore" onClick={newChat} title="新建对话" type="button"><span aria-hidden="true">+</span></button>
          </div>
          {!isConversationHistoryCollapsed ? (
            <div className="sidebarConversationList">
              {sidebarConversationsLoading && sidebarConversations.length === 0 ? <p>加载中...</p> : null}
              {sidebarConversationsError ? (
                <div className="sidebarConversationError" role="alert">
                  <span>{sidebarConversationsError}</span>
                  <button
                    disabled={sidebarConversationsLoading}
                    onClick={() => void loadSidebarConversations()}
                    title="重新加载对话记录"
                    type="button"
                  >
                    <RefreshCw size={13} />
                  </button>
                </div>
              ) : null}
              {!sidebarConversationsLoading && !sidebarConversationsError && sidebarConversations.length === 0 ? <p>暂无对话记录</p> : null}
              {sidebarConversations.map((conv) => (
                <div
                  className={`sidebarConversationItem ${currentConversationId === conv.id ? 'active' : ''}${sidebarConversationMenuId === conv.id ? ' menuOpen' : ''}`}
                  data-conversation-menu
                  key={conv.id}
                >
                  {renamingConversationId === conv.id ? (
                    <form
                      className="sidebarConversationRename"
                      onSubmit={(event) => {
                        event.preventDefault()
                        void submitConversationRename(conv)
                      }}
                    >
                      {conv.pinned ? <Pin size={13} className="sidebarConversationPin" /> : <img className="homeSidebarListIcon" src="/home-ui/conversation-record.png" alt="" />}
                      <input
                        aria-label="会话名称"
                        autoFocus
                        maxLength={200}
                        onBlur={() => void submitConversationRename(conv)}
                        onChange={(event) => setRenamingConversationTitle(event.target.value)}
                        onKeyDown={(event) => {
                          if (event.key === 'Enter') {
                            event.preventDefault()
                            void submitConversationRename(conv)
                          } else if (event.key === 'Escape') {
                            conversationRenameCancelledRef.current = true
                            event.currentTarget.blur()
                          }
                        }}
                        value={renamingConversationTitle}
                      />
                    </form>
                  ) : (
                    <button className="sidebarConversationBtn" onClick={() => selectSidebarConversation(conv)} title={displayConversationTitle(conv.title)} type="button">
                      {conv.pinned ? <Pin size={13} className="sidebarConversationPin" /> : <img className="homeSidebarListIcon" src="/home-ui/conversation-record.png" alt="" />}
                      <span className="sidebarConversationTitle">{displayConversationTitle(conv.title)}</span>
                    </button>
                  )}
                  {renamingConversationId !== conv.id ? (
                    <button
                      aria-expanded={sidebarConversationMenuId === conv.id}
                      aria-label={`管理会话：${displayConversationTitle(conv.title)}`}
                      className="sidebarConversationMore"
                      onClick={(event) => {
                        event.stopPropagation()
                        setSidebarConversationMenuId((current) => current === conv.id ? null : conv.id)
                      }}
                      title="更多操作"
                      type="button"
                    >
                      <MoreHorizontal size={14} />
                    </button>
                  ) : null}
                  {sidebarConversationMenuId === conv.id ? (
                    <div className="sidebarConversationMenu" role="menu">
                      <button
                        onClick={() => startConversationRename(conv)}
                        role="menuitem"
                        type="button"
                      >
                        <Pencil size={13} />重命名
                      </button>
                      <button
                        onClick={() => {
                          setSidebarConversationMenuId(null)
                          void updateSidebarConversation(conv, { pinned: !conv.pinned })
                        }}
                        role="menuitem"
                        type="button"
                      >
                        {conv.pinned ? <PinOff size={13} /> : <Pin size={13} />}
                        {conv.pinned ? '取消置顶' : '置顶'}
                      </button>
                      <button
                        className="danger"
                        onClick={() => {
                          setSidebarConversationMenuId(null)
                          setSidebarDeleteTarget({
                            kind: 'conversation',
                            id: conv.id,
                            name: displayConversationTitle(conv.title),
                          })
                        }}
                        role="menuitem"
                        type="button"
                      >
                        <Trash2 size={13} />删除
                      </button>
                    </div>
                  ) : null}
                </div>
              ))}
            </div>
          ) : null}
        </div>

        <div className="sidebarGroup sidebarFlowAppsGroup">
          <Link href="/workflow-apps" title="流程应用"><img className="homeSidebarIcon" src="/home-ui/new-chat.png" alt="" /><span>流程应用</span></Link>
        </div>

        <div className="sidebarGroup sidebarResourcesGroup">
          <span>资源</span>
          <Link href="/tables" title="数据表"><img className="homeSidebarIcon" src="/home-ui/table.png" alt="" /><span>数据表</span></Link>
          <Link href="/files" title="文件库"><img className="homeSidebarIcon" src="/home-ui/files.png" alt="" /><span>文件库</span></Link>
          <Link href="/knowledge" title="知识库"><img className="homeSidebarIcon" src="/home-ui/knowledge.png" alt="" /><span>知识库</span></Link>
          <Link href="/integrations" title="集成插件"><img className="homeSidebarIcon" src="/home-ui/integrations.png" alt="" /><span>集成插件</span></Link>
          <button className={activeModule === 'logs' ? 'active' : ''} onClick={() => setActiveModule('logs')} title="运行日志" type="button"><img className="homeSidebarIcon" src="/home-ui/logs.png" alt="" /><span>运行日志</span></button>
          <Link href="/settings/models" title="模型配置"><img className="homeSidebarIcon" src="/home-ui/models.png" alt="" /><span>模型配置</span></Link>
        </div>

        <div className={`sidebarGroup workflowsGroup${isWorkflowListCollapsed ? ' collapsed' : ''}`}>
          <div className="groupHeader">
            <button
              aria-expanded={!isWorkflowListCollapsed}
              className="sidebarWorkflowToggle"
              onClick={() => setIsWorkflowListCollapsed((current) => {
                const next = !current
                localStorage.setItem('qianzhi_sidebar_workflows_collapsed', String(next))
                return next
              })}
              title={isWorkflowListCollapsed ? '展开工作流列表' : '收起工作流列表'}
              type="button"
            >
              <img className={`homeSidebarDisclosure${isWorkflowListCollapsed ? ' collapsed' : ''}`} src="/home-ui/dropdown.png" alt="" />
              <span>工作流列表</span>
            </button>
            <button aria-label="新建工作流" className="sidebarGroupMore" onClick={createNewWorkflow} title="新建工作流" type="button"><span aria-hidden="true">+</span></button>
          </div>
          {!isWorkflowListCollapsed ? (
            <div className="sidebarWorkflowList">
              {workflows.length ? workflows.map((item) => (
                <div
                  className={`${workflow?.id === item.id ? 'active ' : ''}workflowListRow${openWorkflowMenuId === item.id ? ' menuOpen' : ''}`}
                  data-workflow-menu
                  key={item.id}
                >
                  {renamingWorkflowId === item.id ? (
                    <form
                      className="workflowRenameForm"
                      onSubmit={(event) => {
                        event.preventDefault()
                        void commitWorkflowRename(item)
                      }}
                    >
                      {item.pinned ? <Pin className="workflowPin" size={13} /> : <img className="homeSidebarListIcon" src="/home-ui/workflow-apps.png" alt="" />}
                      <input
                        aria-label="工作流名称"
                        autoFocus
                        maxLength={200}
                        onBlur={() => void commitWorkflowRename(item)}
                        onChange={(event) => setRenamingWorkflowName(event.target.value)}
                        onKeyDown={(event) => {
                          if (event.key === 'Enter') {
                            event.preventDefault()
                            void commitWorkflowRename(item)
                          } else if (event.key === 'Escape') {
                            workflowRenameCancelledRef.current = true
                            event.currentTarget.blur()
                          }
                        }}
                        value={renamingWorkflowName}
                      />
                    </form>
                  ) : (
                    <>
                      <button className="workflowItem" onClick={() => { setWorkflow(item); setActiveModule('workflow') }} title={item.name} type="button">
                        {item.pinned ? <Pin className="workflowPin" size={13} /> : <img className="homeSidebarListIcon" src="/home-ui/workflow-apps.png" alt="" />}
                        <span>{item.name}</span>
                      </button>
                      <button
                        aria-expanded={openWorkflowMenuId === item.id}
                        aria-label={`管理工作流：${item.name}`}
                        className="workflowMenuButton"
                        onClick={(event) => {
                          event.stopPropagation()
                          setOpenWorkflowMenuId((current) => current === item.id ? null : item.id)
                        }}
                        title="更多操作"
                        type="button"
                      >
                        <MoreHorizontal size={15} />
                      </button>
                    </>
                  )}
                  {openWorkflowMenuId === item.id ? (
                    <div className="workflowMenu" role="menu">
                      <button onClick={() => startWorkflowRename(item)} role="menuitem" type="button"><Pencil size={13} />重命名</button>
                      <button onClick={() => void updateWorkflowPinned(item)} role="menuitem" type="button">
                        {item.pinned ? <PinOff size={13} /> : <Pin size={13} />}
                        {item.pinned ? '取消置顶' : '置顶'}
                      </button>
                      <button onClick={() => { setOpenWorkflowMenuId(null); copyWorkflow(item.id) }} role="menuitem" type="button"><Copy size={13} />复制</button>
                      <button
                        className="danger"
                        onClick={() => {
                          setOpenWorkflowMenuId(null)
                          setSidebarDeleteTarget({ kind: 'workflow', id: item.id, name: item.name })
                        }}
                        role="menuitem"
                        type="button"
                      >
                        <Trash2 size={13} />删除
                      </button>
                    </div>
                  ) : null}
                </div>
              )) : <div className="active workflowListRow"><button className="workflowItem" onClick={createNewWorkflow} type="button">新建空白画布</button></div>}
            </div>
          ) : null}
        </div>
        </div>

        <div className="sidebarFooter">
          {currentUser && (
            <Link className="sidebarAccount" href="/account/profile" title={`${currentUser.name} · 个人资料与安全`}>
              <div className={`sidebarAccountAvatar${currentUser.avatar ? ' hasAvatar' : ''}`}>{currentUser.avatar ? <img src={currentUser.avatar} alt={`${currentUser.name} 的头像`} /> : (currentUser.name.trim().slice(0, 2) || '?')}</div>
              <span className="sidebarAccountMeta"><strong>{currentUser.name}</strong><small>{currentUser.email}</small></span>
            </Link>
          )}
          <div className="sidebarFooterActions"><button className="sidebarLogoutButton" title="退出登录" type="button" onClick={async () => { await logout(); window.location.replace('/login') }}><img src="/home-ui/logout.png" alt="" /></button><button className="sidebarHelpLink" title="帮助与反馈" type="button"><span className="sidebarHelpIcon" aria-hidden="true">?</span><span>帮助与反馈</span></button></div>
        </div>
      </aside>}

      {/* ── 内容区 ── */}
      {activeModule === 'workflow' && (
        <div className="workflowStudio" style={{ '--right-panel-width': `${rightPanelWidth}px` } as React.CSSProperties}>
          <div className="canvasPane" style={{ '--terminal-height': `${terminalHeight}px` } as React.CSSProperties}>
            <div className="workflowMainGrid blockLibraryCollapsed">
              <section className="reactFlowCanvasPane">
                <CanvasToolbar
                  onSave={saveWorkflowState}
                  onPublish={publishWorkflowAsTool}
                  workflowId={workflow?.id}
                />
                {isRunningWorkflow && (
                  <RunProgressBar
                    steps={workflowRun?.steps ?? []}
                    totalNodes={workflow?.nodes.length ?? 0}
                  />
                )}
                <WorkflowCanvas onNodeSelect={() => setRightTab('config')} />
              </section>
            </div>
            <div aria-label="调整运行日志高度" className="terminalResizeHandle" onPointerDown={resizeTerminal} role="separator" />
            <TerminalPanel
              workflowRun={workflowRun}
              workflowError={workflowError}
              workflowRuns={workflowRuns}
              selectedRunId={selectedRunId}
              onSelectRun={(runId) => void loadWorkflowRunDetail(runId)}
              onRefresh={() => {
                if (workflow?.id) void loadWorkflowRuns(workflow.id)
              }}
              onResolveWorkflowApproval={resolveApproval}
              workflowId={workflow?.id}
              onWorkflowCheckpointRestored={handleWorkflowCheckpointRestored}
              onJumpToApprovalNode={(nodeId) => {
                selectNode(nodeId)
                setRightTab('config')
              }}
            />
          </div>
          {!isFullscreen && (
            <>
            <div aria-label="调整右侧面板宽度" className="rightPanelResizeHandle" onPointerDown={resizeRightPanel} role="separator" />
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
              onRunSelectedNode={requestSelectedNodeRun}
              onRunWorkflow={requestWorkflowRun}
              onStopWorkflow={cancelWorkflowRun}
              onGenerateWorkflow={generateWorkflow}
              onConfirmWorkflowPreview={confirmWorkflowPreview}
              onCancelWorkflowPreview={cancelWorkflowPreview}
              onManualReviewRequiredChange={setManualReviewRequired}
              onCancelGeneration={cancelWorkflowGeneration}
              onWorkflowPromptChange={setWorkflowPrompt}
              onNewConversation={newConversation}
              onResolveWorkflowApproval={resolveApproval}
              workflows={workflows}
            />
            </>
          )}
        </div>
      )}

      <WorkflowRunDialog
        open={runDialogMode !== null}
        title={runDialogMode === 'node-debug'
          ? '调试节点'
          : runDialogMode === 'node-run'
            ? '执行节点'
            : '测试运行'}
        workflowName={workflow?.name || '当前工作流'}
        variables={runDialogMode === 'workflow' ? runStarterVariables : selectedNodeRunVariables}
        pinnedOutputs={runDialogMode === 'workflow' ? [] : selectedNodePinnedOutputs}
        onClose={() => setRunDialogMode(null)}
        onRun={submitRunDialog}
      />

      <WorkflowPublishDialog
        initialValues={pendingWorkflowPublication?.values || null}
        managing={isManagingWorkflowPublication}
        onClose={() => {
          if (!isPublishingWorkflow) setPendingWorkflowPublication(null)
        }}
        onPublish={confirmWorkflowToolPublication}
        onActivateRevision={activateWorkflowToolRevision}
        onToggleEnabled={toggleWorkflowToolEnabled}
        onUnpublish={unpublishWorkflowTool}
        open={pendingWorkflowPublication !== null}
        publication={pendingWorkflowPublication?.publication || null}
        publishing={isPublishingWorkflow}
        warnings={pendingWorkflowPublication?.warnings}
        workflowName={pendingWorkflowPublication?.workflowName || '当前工作流'}
      />

      {activeModule === 'chat' && (
        <div className="chatModule">
          <ChatView
            onSend={handleChatSend}
            onCancel={() => {
              const conversation = useConversationStore.getState()
              const chatContextKey = conversation.contextKey
              cancelAgentChat(chatContextKey)
              conversation.setGenerating(false, chatContextKey)
              conversation.clearGenerationSteps(chatContextKey)
            }}
            workflows={workflows}
            onSelectWorkflow={(wf) => {
              setWorkflow(wf)
              setActiveModule('workflow')
            }}
            approvalMode={agentApprovalMode}
            onApprovalModeChange={setAgentApprovalMode}
            onApprove={approvePendingToolCalls}
            onRewind={rewindChatToMessage}
          />
        </div>
      )}

      {activeModule === 'logs' && <LogsModule workflowRun={workflowRun} workflowRuns={workflowRuns} />}
      {sidebarDeleteTarget ? (
        <div
          className="sidebarDeleteOverlay"
          onMouseDown={() => {
            if (!isDeletingSidebarItem) setSidebarDeleteTarget(null)
          }}
        >
          <section
            aria-modal="true"
            className="sidebarDeleteDialog"
            onMouseDown={(event) => event.stopPropagation()}
            role="alertdialog"
          >
            <button
              className="sidebarDeleteClose"
              disabled={isDeletingSidebarItem}
              onClick={() => setSidebarDeleteTarget(null)}
              title="关闭"
              type="button"
            >
              <X size={16} />
            </button>
            <div className="sidebarDeleteIcon"><Trash2 size={20} /></div>
            <div className="sidebarDeleteBody">
              <h2>删除{sidebarDeleteTarget.kind === 'conversation' ? '对话记录' : '工作流'}？</h2>
              <p>“{sidebarDeleteTarget.name}”将被永久删除，无法恢复。</p>
            </div>
            <footer>
              <button disabled={isDeletingSidebarItem} onClick={() => setSidebarDeleteTarget(null)} type="button">取消</button>
              <button className="danger" disabled={isDeletingSidebarItem} onClick={() => void confirmSidebarDelete()} type="button">
                {isDeletingSidebarItem ? '删除中...' : '删除'}
              </button>
            </footer>
          </section>
        </div>
      ) : null}
      <ToastContainer />
    </main>
  )
}
