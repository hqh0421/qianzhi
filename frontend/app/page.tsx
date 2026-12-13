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
  Settings,
  Table2,
  Trash2,
  Workflow as WorkflowIcon,
  Wrench,
} from 'lucide-react'
import { logout } from '@/lib/auth-session'
import { isFrozenBlockType } from '@/blocks/registry'
import { useAuth } from '@/components/auth/auth-boundary'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff, WorkflowSettings, WorkflowStarterVariable } from '@/lib/workflows'
import { cancelWorkflowPreview as cancelWorkflowPreviewRequest, confirmWorkflowPreview as confirmWorkflowPreviewRequest, resolveWorkflowRunApproval, toWorkflowSavePayload } from '@/lib/workflows'
import { getErrorMessage } from '@/lib/errors'
import { replayWorkflowCanvas } from '@/lib/workflow-canvas-stream'
import { displayConversationTitle } from '@/features/conversations/model/sidebar-conversation'
import { getBlock, hydrateBlockSchemas } from '@/blocks/registry'
import { useCanvasStore } from '@/stores/canvas'
import { useWorkflowStream } from '@/hooks/use-workflow-stream'
import { useGenerateStream } from '@/hooks/use-generate-stream'
import { type AgentResourceRef, type AgentSurface } from '@/hooks/use-agent-chat'
import { useAgentChatStream } from '@/hooks/use-agent-chat-stream'
import { useWorkflowStore } from '@/stores/workflow'
import { useExecutionStore } from '@/stores/execution'
import { useWorkflowExecutionPageStoreAdapter } from '@/features/workflows/store/use-workflow-execution-page-store-adapter'
import { useWorkflowHistoryAvailability } from '@/features/workflows/store/use-workflow-history-store-adapter'
import { useAutoSave, notifySaveStatus } from '@/components/workflow/auto-save'
import { getLayoutByElk, applyElkLayout } from '@/components/workflow/utils/elk-layout'
import { getWorkflowToolbarCanvasInstance } from '@/features/workflows/store/use-workflow-toolbar-store-adapter'
import { ToastContainer } from '@/components/ui/toast-container'
import { useToastStore } from '@/stores/toast'
import { useConversationStore } from '@/stores/conversation'
import { useCurrentConversationId } from '@/features/conversations/store/use-conversation-context-store-adapter'
import type { AgentApprovalResolution } from '@/features/conversations/model/agent-approval'
import type { UploadedFile } from '@/hooks/use-file-upload'
import type {
  WorkflowPublicationSummary,
  WorkflowPublishValues,
} from '@/features/workflows/components/workflow-publish-dialog'
import {
  defaultPublishSurfaceValues,
  extractWorkflowPreviewId,
  getCanvasStarterVariables,
  getConversationStorageKey,
  getNodeRunVariables,
  getStarterVariables,
  hasWorkflowContentChanged,
  initialWorkflowPrompt,
  mergeDefined,
  normalizeStarterVariables,
  preserveConversationRuntimeDetails,
  toCanvasSnapshot,
  serializeStarterVariableInputs,
  syncWorkflowInputs,
  toConversationStoreMessages,
} from '@/features/workspace/model/workspace-page'
import {
  createWorkspaceConversation,
  deleteConversationMessageTail,
  fetchConversationMessages,
  undoRewoundArtifacts,
  type RewoundArtifacts,
} from '@/features/conversations/api/conversations'
import {
  activateWorkflowPublicationRevision,
  deleteWorkflowPublication,
  getWorkflowPublication,
  getWorkflow,
  getWorkflowNodeSchemas,
  previewWorkflowPublication,
  publishWorkflow,
  saveWorkflowState as saveWorkflowStateRequest,
  setWorkflowPublicationEnabled,
} from '@/features/workflows/api/workflows'
import { listAuthenticatedWorkspaces } from '@/features/workspaces/api/workspaces'
import { RunProgressBar } from '@/features/workflows/components/run-progress-bar'
import { SidebarDeleteDialog } from '@/features/workspace/components/sidebar-delete-dialog'
import { WorkspaceSidebarShell } from '@/features/workspace/components/workspace-sidebar-shell'
import { WorkflowStudioShell } from '@/features/workflows/components/workflow-studio-shell'
import { WorkspaceContentShell } from '@/features/workspace/components/workspace-content-shell'
import { ChatWorkspace } from '@/features/conversations/components/chat-workspace'
import { WorkspaceShell } from '@/features/workspace/components/workspace-shell'
import { useWorkspaceShellStoreAdapter } from '@/features/workspace/store/use-workspace-shell-store-adapter'
import { useWorkspaceLayoutState } from '@/features/workspace/hooks/use-workspace-layout-state'
import { useSidebarCollapseState } from '@/features/workspace/hooks/use-sidebar-collapse-state'
import { useWorkspaceModuleController } from '@/features/workspace/hooks/use-workspace-module-controller'
import { useConversationListController } from '@/features/conversations/hooks/use-conversation-list-controller'
import { useWorkflowListController } from '@/features/workflows/hooks/use-workflow-list-controller'
import { useSidebarDeleteController } from '@/features/workspace/hooks/use-sidebar-delete-controller'
import { conversationPath, pushWorkspaceRecordPath, routeRecordId } from '@/lib/workspace-route'
import './page.css'
// 对话区样式（模块 20 FR-1 抽离）；必须在 page.css 之后引入，保持“后文生效”的层叠语义
import './chat.css'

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
  () => import('@/features/workflows/components/workflow-run-dialog').then(module => module.WorkflowRunDialog),
  { ssr: false },
)
const WorkflowPublishDialog = dynamic(
  () => import('@/features/workflows/components/workflow-publish-dialog').then(module => module.WorkflowPublishDialog),
  { ssr: false },
)
const CanvasToolbar = dynamic(
  () => import('@/features/workflows/components/canvas-toolbar').then(module => module.CanvasToolbar),
  { ssr: false },
)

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

async function runOptionalPreGenerationSave(save: () => Promise<void>) {
  try {
    await save()
  } catch {
    notifySaveStatus('idle')
  }
}

export default function HomePage() {
  const { user: currentUser } = useAuth()
  const [currentWorkspaceName, setCurrentWorkspaceName] = useState('千智企业工作台')
  useEffect(() => {
    listAuthenticatedWorkspaces().then((workspaces) => {
      const selectedId = localStorage.getItem('qianzhi_workspace_id')
      const selectedWorkspace = workspaces.find(workspace => workspace.id === selectedId) ?? workspaces[0]
      if (selectedWorkspace) setCurrentWorkspaceName(selectedWorkspace.name)
    }).catch(() => {
      // AuthBoundary and the shared API client own session refresh and login redirects.
    })
  }, [])
  const {
    isSidebarCollapsed,
    resizeRightPanel,
    resizeTerminal,
    rightPanelWidth,
    rightTab,
    setIsSidebarCollapsed,
    setRightTab,
    terminalHeight,
  } = useWorkspaceLayoutState()
  const { isFullscreen } = useWorkspaceShellStoreAdapter()

  const {
    isConversationHistoryCollapsed,
    isWorkflowListCollapsed,
    restoreSidebarCollapseState,
    toggleConversationHistory,
    toggleWorkflowList,
  } = useSidebarCollapseState()
  const { activeModule, hydrated, setActiveModule } = useWorkspaceModuleController({
    restoreSidebarCollapseState,
  })
  const {
    cancelRename: cancelConversationRename,
    conversations: sidebarConversations,
    deleteConversationById: deleteSidebarConversation,
    error: sidebarConversationsError,
    loadConversations: loadSidebarConversations,
    loading: sidebarConversationsLoading,
    menuId: sidebarConversationMenuId,
    renamingId: renamingConversationId,
    renamingTitle: renamingConversationTitle,
    selectConversation: selectSidebarConversation,
    setMenuId: setSidebarConversationMenuId,
    setRenamingTitle: setRenamingConversationTitle,
    startRename: startConversationRename,
    submitRename: submitConversationRename,
    toggleMenu: toggleConversationMenu,
    togglePinned: toggleConversationPinned,
    upsertConversation: upsertSidebarConversation,
  } = useConversationListController({ activeModule, setActiveModule })
  const currentConversationId = useCurrentConversationId()

  useEffect(() => {
    const linkedConversationId = routeRecordId(window.location.pathname, 'conversations')
    const requestedConversationId = linkedConversationId
      || new URLSearchParams(window.location.search).get('conversationId')
    if (!requestedConversationId || requestedConversationId === currentConversationId) return
    const requestedConversation = sidebarConversations.find((item) => item.id === requestedConversationId)
    if (requestedConversation) selectSidebarConversation(requestedConversation)
    else if (linkedConversationId) selectSidebarConversation({ id: linkedConversationId }, { reportReadError: true })
  }, [currentConversationId, selectSidebarConversation, sidebarConversations])

  useEffect(() => {
    const reloadForHistoryNavigation = () => window.location.reload()
    window.addEventListener('popstate', reloadForHistoryNavigation)
    return () => window.removeEventListener('popstate', reloadForHistoryNavigation)
  }, [])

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
  } = useWorkflowExecutionPageStoreAdapter()

  const {
    cancelRename: cancelWorkflowRename,
    closeMenu: closeWorkflowMenu,
    copyWorkflow,
    createWorkflow: createNewWorkflow,
    deleteWorkflowById: deleteWorkflow,
    menuId: openWorkflowMenuId,
    renamingId: renamingWorkflowId,
    renamingName: renamingWorkflowName,
    selectWorkflow: selectSidebarWorkflow,
    setRenamingName: setRenamingWorkflowName,
    startRename: startWorkflowRename,
    submitRename: commitWorkflowRename,
    toggleMenu: toggleWorkflowMenu,
    togglePinned: updateWorkflowPinned,
  } = useWorkflowListController({
    setActiveModule,
    setWorkflow,
    setWorkflowName,
    setWorkflows,
    workflow,
    workflows,
  })
  const {
    cancelDelete: cancelSidebarDelete,
    confirmDelete: confirmSidebarDelete,
    deleting: isDeletingSidebarItem,
    requestDelete: requestSidebarDelete,
    target: sidebarDeleteTarget,
  } = useSidebarDeleteController({
    deleteConversation: deleteSidebarConversation,
    deleteWorkflow,
  })

  // ── SSE 流式执行 ──
  const { execute: executeStream, cancel: cancelWorkflowRun } = useWorkflowStream()
  const { generate: generateStream, cancel: cancelGenerateStream } = useGenerateStream()
  const { send: agentChatSend, cancel: cancelAgentChat } = useAgentChatStream()

  // ── Local state (kept in page.tsx) ──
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
    () => getNodeRunVariables(
      selectedBlockConfig,
      ((selectedCanvasNode?.data as { subBlockValues?: Record<string, unknown> } | undefined)?.subBlockValues || {}),
      runStarterVariables,
    ),
    [selectedBlockConfig, selectedCanvasNode, runStarterVariables],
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
  const { canRedo, canUndo } = useWorkflowHistoryAvailability()

  // ── canvas 同步时间戳：加载/生成/切换工作流后 3 秒内跳过 auto-save ──
  const lastSyncTimeRef = useRef(0)
  const skipConversationLoadRef = useRef(false)
  const canvasStreamingRef = useRef(false)
  const canvasReplayAbortRef = useRef<AbortController | null>(null)

  // ── 生成完成后自动全图布局（复用 ELK 引擎） ──
  const autoLayoutAfterGeneration = useCallback(async () => {
    try {
      const { nodes, edges, setNodes } = useWorkflowStore.getState()
      if (!nodes.length) return
      const layout = await getLayoutByElk(nodes, edges)
      const updated = applyElkLayout(nodes, layout)
      setNodes(updated)
      requestAnimationFrame(() => {
        getWorkflowToolbarCanvasInstance()?.fitView({ padding: 0.2, duration: 300 })
      })
    } catch (e) {
      console.error('Auto layout after generation failed:', e)
    }
  }, [])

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

  // Keep the canvas projection aligned with the backend schema that is also
  // supplied to the workflow Copilot. UI-only presentation stays client-side.
  useEffect(() => {
    void getWorkflowNodeSchemas<Parameters<typeof hydrateBlockSchemas>[0]>()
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
  async function handleWorkflowCheckpointRestored(workflowId: string) {
    const restored = await getWorkflow(workflowId)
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
            const completedSteps = [
              ...useConversationStore.getState().getContextSnapshot(workflowContextKey).generationSteps,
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
                generationSteps: completedSteps,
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
                await autoLayoutAfterGeneration()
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
              .then(async (ok) => {
                if (ok) await autoLayoutAfterGeneration()
              })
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
      await autoLayoutAfterGeneration()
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

  async function refreshPersistedConversationMessages(conversationId: string) {
    try {
      const history = await fetchConversationMessages(conversationId, 100)
      const current = useConversationStore.getState()
      if (current.conversationId !== conversationId || current.isGenerating) return
      current.replaceMessages(
        preserveConversationRuntimeDetails(toConversationStoreMessages(history), current.messages),
        current.contextKey,
      )
    } catch {
      // 流式结果已在本地完成，持久化 ID 同步失败不覆盖当前可见消息。
    }
  }

  async function rewindChatToMessage(messageId: string) {
    const conversation = useConversationStore.getState()
    if (conversation.isGenerating) return null
    const target = conversation.messages.find((message) => message.id === messageId && message.role === 'user')
    if (!target) return null

    // 模块 02 FR-3：确认前预判回退影响——从本地消息统计被删条数与产物分类计数
    const targetIndex = conversation.messages.findIndex((message) => message.id === messageId)
    const tailMessages = conversation.messages.slice(targetIndex)
    const tailToolCalls = tailMessages.flatMap((message) => message.toolCalls || [])
    const toolNameCounts = new Map<string, number>()
    for (const call of tailToolCalls) {
      const name = String((call as { name?: string }).name || '')
      if (name) toolNameCounts.set(name, (toolNameCounts.get(name) || 0) + 1)
    }
    const undoableFiles = ['file_write'].filter((name) => toolNameCounts.has(name))
    const revertibleWorkflows = ['edit_workflow'].filter((name) => toolNameCounts.has(name))
    const irreversible = ['run_workflow', 'run_browser_task'].filter((name) => toolNameCounts.has(name))
    const impactLines = [
      `删除其后 ${tailMessages.length} 条消息，执行内核上下文同步回退。`,
      undoableFiles.length ? `产生文件可撤销（file_write ${undoableFiles.length} 类调用）。` : '',
      revertibleWorkflows.length ? `工作流变更可恢复（${revertibleWorkflows.length} 类调用）。` : '',
      irreversible.length ? `⚠️ 不可逆：外部动作 ${irreversible.join('、')} 已执行，无法随回退撤销。` : '',
    ].filter(Boolean)

    // FR-3：确认前能预判影响；不可逆项显著标识
    if (!window.confirm(`将从这条消息重新开始。\n${impactLines.join('\n')}\n\n继续回退并编辑？`)) return null

    try {
      let artifacts: RewoundArtifacts | undefined
      if (conversation.conversationId && !messageId.startsWith('msg-')) {
        const tail = await deleteConversationMessageTail(conversation.conversationId, messageId)
        artifacts = tail?.artifacts
      }
      const content = useConversationStore.getState().editUserMessage(messageId)
      useConversationStore.getState().clearGenerationSteps()
      useToastStore.getState().addToast('info', '已从编辑位置重新发送。')
      void loadSidebarConversations()

      // FR-2：可自动撤销产物（file_write 新建文件 / 工作流 checkpoint 回滚）提供一键撤销
      const fileIds = (artifacts?.files || []).map((file) => file.fileId)
      const workflowIds = (artifacts?.workflows || []).map((workflow) => workflow.workflowId)
      if (conversation.conversationId && (fileIds.length || workflowIds.length)) {
        const summaryParts = [
          fileIds.length ? `${fileIds.length} 个文件` : '',
          workflowIds.length ? `${workflowIds.length} 个工作流变更` : '',
        ].filter(Boolean)
        if (window.confirm(`本轮产物：${summaryParts.join('、')}。是否随回退一并撤销？`)) {
          try {
            await undoRewoundArtifacts(conversation.conversationId, { fileIds, workflowIds })
            useToastStore.getState().addToast('success', '产物已撤销。')
          } catch (error) {
            useToastStore.getState().addToast('error', getErrorMessage(error, '产物撤销失败，可在文件库/工作流中手工处理'))
          }
        } else {
          useToastStore.getState().addToast('info', '产物已保留（含不可逆项），已在审计中留痕。')
        }
      }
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
    pushWorkspaceRecordPath('/chat/new')
    // 不主动创建空会话，等第一条消息发送时由后端懒创建
  }

  const [agentApprovalMode, setAgentApprovalMode] = useState<'full_access' | 'ask_every_time' | 'risk_only'>('risk_only')

  async function handleChatSend(
    prompt: string,
    attachments?: UploadedFile[],
    resourceRefs?: AgentResourceRef[],
    surface: AgentSurface = 'workspace_agent',
    approval?: AgentApprovalResolution,
  ) {
    const approvedToolCallKeys = approval?.approvedToolCallKeys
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
        const created = await createWorkspaceConversation({
          surface,
          title: displayConversationTitle(prompt).slice(0, 80),
        })
        streamConversationId = created.conversation.id
        chatContextKey = conversation.promoteChatContext(streamConversationId, chatContextKey)
        upsertSidebarConversation(created.conversation)
        window.history.replaceState({}, '', conversationPath(streamConversationId))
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
      approvalId: approval?.approvalId,
      approvalDecision: approval?.decision,
      approvalFeedback: approval?.feedback,
    }, {
      onChunk: (text) => {
        streamedText += text
        conversation.updateLastAssistantMessage(streamedText, undefined, chatContextKey)
      },
      onDemote: (chars) => {
        // 工具轮的叙述性文本从回复正文迁移到思考过程区（后端 chunk:demote 裁决，
        // chars = 该轮流进正文的字符数）；收尾轮不打扰，保持逐字上屏。
        const cutAt = Math.max(0, streamedText.length - chars)
        const moved = streamedText.slice(cutAt)
        if (!moved) return
        streamedText = streamedText.slice(0, cutAt)
        conversation.updateLastAssistantMessage(streamedText, undefined, chatContextKey)
        conversation.appendGenerationActivity(
          {
            // 唯一 stepId 防止多轮叙述被活动合并逻辑覆盖
            title: '思考过程',
            detail: moved,
            kind: 'analysis',
            stepId: `demote-${Date.now()}`,
            timestamp: Date.now(),
          },
          chatContextKey,
        )
      },
      onDone: (meta) => {
        // 思考原文草稿折叠为一条活动（收起态在已完成面板里，不打扰正文）
        const reasoningDraft = useConversationStore.getState().getContextSnapshot(chatContextKey).reasoningDraft
        if (reasoningDraft.trim()) {
          conversation.appendGenerationActivity(
            {
              title: '思考过程',
              detail: reasoningDraft.trim(),
              kind: 'analysis',
              stepId: `reasoning-${Date.now()}`,
              timestamp: Date.now(),
            },
            chatContextKey,
          )
        }
        conversation.clearReasoningDraft(chatContextKey)
        // 工具台账时长（FR-6 协议值）折叠进消息 metadata，完成后台账行仍可显示耗时
        const toolDurations = useConversationStore.getState().getContextSnapshot(chatContextKey).toolDurations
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
        if (!meta?.recovered) {
          conversation.updateLastAssistantMessage(streamedText || '回复为空', {
            toolCalls: meta?.toolCalls as any,
            workflowDiff: meta?.workflowDiff as any,
            metadata: {
              citations: meta?.citations || [],
              generationSteps: completedSteps,
              generationActivities: completedActivities,
              toolDurations,
              approvalRequests: meta?.approvalRequests || [],
              selectedSkill: meta?.selectedSkill || null,
              loadedSkills: meta?.loadedSkills || [],
              skillExecutions: meta?.skillExecutions || [],
            },
          }, chatContextKey)
        }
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
          }).then(async (ok) => {
            if (ok) await autoLayoutAfterGeneration()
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
    const structuredInputs = serializeStarterVariableInputs(variables, values)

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
        inputs: structuredInputs,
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
      inputs: nodeAcceptsInput ? structuredInputs : {},
      nodeId: selectedNodeId,
      workflowSnapshot: workflowSnapshot as unknown as Record<string, unknown>,
      pinnedStepOutputs: Object.fromEntries(Object.entries(pinnedOutputs).filter(([, value]) => value.trim())),
    })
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
      const data = await saveWorkflowStateRequest(nextWorkflow.id, toWorkflowSavePayload(nextWorkflow))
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
      const preview = await previewWorkflowPublication(workflow.id)
      const publication = preview.currentToolKey
        ? await getWorkflowPublication<WorkflowPublicationSummary>(workflow.id)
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
      const published = await publishWorkflow(
        pendingWorkflowPublication.workflowId,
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
      const publication = await setWorkflowPublicationEnabled<WorkflowPublicationSummary>(
        current.workflowId,
        !current.publication.enabled,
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
      const publication = await activateWorkflowPublicationRevision<WorkflowPublicationSummary>(
        current.workflowId,
        revisionId,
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
      await deleteWorkflowPublication(current.workflowId)
      setPendingWorkflowPublication(null)
      useToastStore.getState().addToast('success', '已解除工作流工具发布')
    } catch (error) {
      throw new Error(getErrorMessage(error, '解除发布失败'))
    } finally {
      setIsManagingWorkflowPublication(false)
    }
  }

  // ── Render ──
  const selectedStep = workflowRun?.steps.find((step) => step.nodeId === selectedNodeId) ?? null

  return (
    <WorkspaceShell
      content={(
        <WorkspaceContentShell
          activeModule={activeModule}
          chatContent={(
            <ChatWorkspace
              chatViewProps={{
                onSend: handleChatSend,
                onCancel: () => {
                  const conversation = useConversationStore.getState()
                  const chatContextKey = conversation.contextKey
                  cancelAgentChat(chatContextKey)
                  conversation.setGenerating(false, chatContextKey)
                  conversation.clearGenerationSteps(chatContextKey)
                },
                workflows,
                onSelectWorkflow: (wf) => {
                  selectSidebarWorkflow(wf)
                },
                approvalMode: agentApprovalMode,
                onApprovalModeChange: setAgentApprovalMode,
                onRewind: rewindChatToMessage,
              }}
            />
          )}
          deleteDialog={(
            <SidebarDeleteDialog
              deleting={isDeletingSidebarItem}
              onCancel={cancelSidebarDelete}
              onConfirm={() => void confirmSidebarDelete()}
              target={sidebarDeleteTarget}
            />
          )}
          logsContent={<LogsModule workflowRun={workflowRun} workflowRuns={workflowRuns} />}
          publishDialog={(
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
          )}
          runDialog={(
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
          )}
          toastContainer={<ToastContainer />}
          workflowContent={(
            <WorkflowStudioShell
              canvasToolbar={(
                <CanvasToolbar
                  onSave={saveWorkflowState}
                  onPublish={publishWorkflowAsTool}
                  workflowId={workflow?.id}
                />
              )}
              isFullscreen={isFullscreen}
              onResizeRightPanel={resizeRightPanel}
              onResizeTerminal={resizeTerminal}
              rightPanel={(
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
              )}
              rightPanelWidth={rightPanelWidth}
              runProgressBar={isRunningWorkflow ? (
                <RunProgressBar
                  steps={workflowRun?.steps ?? []}
                  totalNodes={workflow?.nodes.length ?? 0}
                />
              ) : null}
              terminalHeight={terminalHeight}
              terminalPanel={(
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
              )}
              workflowCanvas={(
                <>
                  {workflow?.id && canvasNodes.some((node) => {
                    const blockType = (node.data as { blockType?: string }).blockType || node.type
                    return blockType ? isFrozenBlockType(blockType) : false
                  }) ? (
                    <div className="legacyNodeBanner">
                      本流程包含已冻结的细粒度节点（legacy）：可继续按原样运行、参数可编辑；不可新增同类节点。新的编排请使用计划 / 能力块（详见节点库冻结登记）。
                    </div>
                  ) : null}
                  <WorkflowCanvas onNodeSelect={() => setRightTab('config')} />
                </>
              )}
            />
          )}
        />
      )}
      hydrated={hydrated}
      isFullscreen={isFullscreen}
      isSidebarCollapsed={isSidebarCollapsed}
      sidebar={!isFullscreen ? (
        <WorkspaceSidebarShell
          accountFooterProps={{ currentUser, onLogout: async () => { await logout(); window.location.replace('/login') } }}
          conversationGroupProps={{
            collapsed: isConversationHistoryCollapsed,
            conversations: sidebarConversations,
            currentConversationId,
            error: sidebarConversationsError,
            loading: sidebarConversationsLoading,
            menuId: sidebarConversationMenuId,
            onCancelRename: cancelConversationRename,
            onDelete: (conversation) => {
              setSidebarConversationMenuId(null)
              requestSidebarDelete({ kind: 'conversation', id: conversation.id, name: displayConversationTitle(conversation.title) })
            },
            onNewChat: newChat,
            onRenamingTitleChange: setRenamingConversationTitle,
            onRetry: () => void loadSidebarConversations(),
            onSelect: selectSidebarConversation,
            onStartRename: startConversationRename,
            onSubmitRename: submitConversationRename,
            onToggleCollapsed: toggleConversationHistory,
            onToggleMenu: toggleConversationMenu,
            onTogglePinned: toggleConversationPinned,
            renamingId: renamingConversationId,
            renamingTitle: renamingConversationTitle,
          }}
          primaryNavProps={{ activeModule, onNewChat: newChat }}
          resourceLinksProps={{ activeModule, onOpenLogs: () => { setActiveModule('logs'); pushWorkspaceRecordPath('/logs') } }}
          workflowGroupProps={{
            activeWorkflowId: workflow?.id ?? null,
            collapsed: isWorkflowListCollapsed,
            menuId: openWorkflowMenuId,
            onCancelRename: cancelWorkflowRename,
            onCopy: (workflowItem) => { closeWorkflowMenu(); copyWorkflow(workflowItem.id) },
            onCreate: createNewWorkflow,
            onDelete: (workflowItem) => {
              closeWorkflowMenu()
              requestSidebarDelete({ kind: 'workflow', id: workflowItem.id, name: workflowItem.name })
            },
            onRenamingNameChange: setRenamingWorkflowName,
            onSelect: selectSidebarWorkflow,
            onStartRename: startWorkflowRename,
            onSubmitRename: commitWorkflowRename,
            onToggleCollapsed: toggleWorkflowList,
            onToggleMenu: toggleWorkflowMenu,
            onTogglePinned: (workflowItem) => void updateWorkflowPinned(workflowItem),
            renamingId: renamingWorkflowId,
            renamingName: renamingWorkflowName,
            workflows,
          }}
          workspacePickerProps={{
            isSidebarCollapsed,
            onToggleSidebar: () => setIsSidebarCollapsed((value) => !value),
          }}
        />
      ) : null}
    />
  )
}
