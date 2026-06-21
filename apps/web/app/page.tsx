'use client'

import Link from 'next/link'
import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import type { Edge, Node } from 'reactflow'
import {
  Bot,
  Bug,
  ChevronDown,
  Database,
  Files,
  HelpCircle,
  Home,
  Logs,
  MessageSquare,
  MoreHorizontal,
  PanelLeft,
  Play,
  Plus,
  Search,
  Settings,
  Table2,
  Wrench
} from 'lucide-react'
import type { Agent, AgentId, AgentRun } from '@/lib/agents'
import { agents } from '@/lib/agents'
import type { WorkflowDefinition, WorkflowStarterVariable } from '@/lib/workflows'
import { editWorkflowWithCopilot } from '@/lib/workflows'
import { getBlock } from '@/blocks/registry'
import { useWorkflowStream } from '@/hooks/use-workflow-stream'
import { useGenerateStream } from '@/hooks/use-generate-stream'
import { useWorkflowStore } from '@/stores/workflow'
import { useUndoRedoStore } from '@/stores/undo-redo'
import { useExecutionStore } from '@/stores/execution'
import { CopilotPanel } from '@/components/workspace/copilot-panel'
import { ChatView } from '@/components/workspace/chat-view'
import { TerminalPanel } from '@/components/workspace/terminal-panel'
import { AgentsModule } from '@/components/workspace/agents-module'
import { IntegrationsModule } from '@/components/workspace/integrations-module'
import { LogsModule } from '@/components/workspace/logs-module'
import { WorkflowCanvas } from '@/components/workflow/workflow-canvas'
import { BlockPalette } from '@/components/workflow/block-palette'
import { NodePanel } from '@/components/workflow/node-panel'
import { CanvasToolbar, useAutoSave, notifySaveStatus } from '@/components/workflow/canvas-toolbar'
import { ToastContainer } from '@/components/ui/toast-container'
import { useToastStore } from '@/stores/toast'
import { useConversationStore } from '@/stores/conversation'
import './page.css'

type WorkspaceModule = 'workflow' | 'agents' | 'integrations' | 'logs' | 'chat'

const initialAgentInput = {
  goal: agents[0].example,
  context: '',
  tone: agents[0].fields.toneOptions[0]
}

const initialWorkflowPrompt =
  '当有新的高意向客户提交表单时，自动在企业微信群通知销售主管，并创建跟进任务，3 天后未跟进自动提醒。'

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
  const starterNode = workflow.nodes.find((node) => node.type === 'starter' || node.type === 'webhook')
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
    next[item.id] = current[item.id] ?? item.defaultValue ?? ''
  }
  return next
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
  // ── Module navigation ──
  const [activeModule, setActiveModule] = useState<WorkspaceModule>('chat')
  const [hydrated, setHydrated] = useState(false)
  const [rightTab, setRightTab] = useState<'copilot' | 'config'>('copilot')
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false)
  const [isBlockLibraryCollapsed, setIsBlockLibraryCollapsed] = useState(false)

  // ── Workflow canvas store ──
  const setCanvasNodes = useWorkflowStore((state) => state.setNodes)
  const setCanvasEdges = useWorkflowStore((state) => state.setEdges)
  const loadFromSnapshot = useWorkflowStore((state) => state.loadFromSnapshot)
  const setWorkflowName = useWorkflowStore((state) => state.setWorkflowName)
  const autoSave = useAutoSave()
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId)
  const canvasNodes = useWorkflowStore((state) => state.nodes)
  const canvasEdges = useWorkflowStore((state) => state.edges)

  // ── Execution store (moved from page.tsx) ──
  const {
    workflow, setWorkflow,
    workflowRuns, setWorkflowRuns,
    selectedRunId, setSelectedRunId,
    workflowRun, setWorkflowRun,
    isRunningWorkflow,
    isRunningNode,
    workflowError, setWorkflowError,
    terminalTab, setTerminalTab,
    workflowInput, setWorkflowInput,
    workflows, setWorkflows,
    lastRunPath,
    loadWorkflowRuns,
    loadWorkflowRunDetail,
    runWorkflow: execRunWorkflow,
    runSelectedNode: execRunSelectedNode,
  } = useExecutionStore()

  // ── SSE 流式执行（对齐 Sim useExecutionStream） ──
  const { execute: executeStream } = useWorkflowStream()
  const { generate: generateStream } = useGenerateStream()

  // ── Local state (kept in page.tsx) ──
  const [openWorkflowMenuId, setOpenWorkflowMenuId] = useState<string | null>(null)
  const [workflowPrompt, setWorkflowPrompt] = useState(initialWorkflowPrompt)
  const [isGeneratingWorkflow, setIsGeneratingWorkflow] = useState(false)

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

  // ── 节点复制粘贴剪贴板 ──
  const clipboardRef = useRef<Array<{ blockType: string; name: string; subBlockValues: Record<string, unknown> }>>([])

  const selectedAgent = useMemo(
    () => agents.find((a) => a.id === selectedAgentId) ?? agents[0],
    [selectedAgentId]
  )

  useEffect(() => { void loadWorkflows() }, [])

  // hydration 完成后从 localStorage 恢复状态（避免 SSR hydration 不匹配）
  useEffect(() => {
    const saved = localStorage.getItem('qianzhi_activeModule') as WorkspaceModule | null
    if (saved) setActiveModule(saved)
    setHydrated(true)
  }, [])

  // 持久化当前模块和工作流 ID 到 localStorage
  useEffect(() => {
    if (!hydrated) return
    localStorage.setItem('qianzhi_activeModule', activeModule)
  }, [activeModule, hydrated])

  useEffect(() => {
    if (workflow?.id) {
      localStorage.setItem('qianzhi_workflowId', workflow.id)
    }
  }, [workflow?.id])

  useEffect(() => {
    useConversationStore.getState().setWorkflowContext(workflow?.id || null)
  }, [workflow?.id])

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
    if (!workflow) {
      setCanvasNodes([])
      setCanvasEdges([])
      return
    }

    // 如果正在运行，所有节点显示 running
    const isRunning = isRunningWorkflow || isRunningNode

    const nodes: Node[] = workflow.nodes.map((node) => {
      const blockType = toBlockType(node.type)
      const block = getBlock(blockType)
      // 对齐 Sim：SSE 模式下用 lastRunPath 逐节点着色，非 SSE 模式下 isRunning 全局着色
      const lastStatus = lastRunPath.get(node.id)
      let stepStatus: 'succeeded' | 'failed' | 'running' | null = null
      if (lastRunPath.size > 0) {
        // SSE 模式：按 lastRunPath 逐节点着色（running/success/error/null）
        if (lastStatus === 'running') stepStatus = 'running'
        else if (lastStatus === 'success') stepStatus = 'succeeded'
        else if (lastStatus === 'error') stepStatus = 'failed'
      } else if (isRunning) {
        // 非 SSE 模式：所有节点统一显示 running
        stepStatus = 'running'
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
      type: 'default',
    }))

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
        return !current || e.id !== current.id || e.source !== current.source || e.target !== current.target
      })

    // 记录同步时间，auto-save 在 3 秒内跳过
    lastSyncTimeRef.current = Date.now()
    setWorkflowName(workflow.name)

    console.log('[page] useEffect workflow sync:', { nodesCount: nodes.length, edgesCount: edges.length, nodesChanged, edgesChanged, workflowName: workflow?.name })
    if (nodesChanged || edgesChanged) {
      loadFromSnapshot(nodes, edges)
    }
  }, [loadFromSnapshot, setWorkflowName, workflow, isRunningWorkflow, isRunningNode, lastRunPath])

  useEffect(() => {
    if (!workflow || !autoSave) return
    // 跳过：加载/生成/切换工作流后 3 秒内不回写 DB（ReactFlow 内部 onChange 也会触发此 effect）
    if (Date.now() - lastSyncTimeRef.current < 3000) return
    const timer = window.setTimeout(() => {
      void saveWorkflowState()
    }, 1500)
    return () => window.clearTimeout(timer)
  }, [autoSave, canvasEdges, canvasNodes, workflow?.id])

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
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  // ── Workflow actions ──
  async function loadWorkflows() {
    const res = await fetch('/api/v1/workflows', { cache: 'no-store' })
    const data = (await res.json()) as { workflows?: WorkflowDefinition[] }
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

  async function generateWorkflow(event?: FormEvent<HTMLFormElement>) {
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
        await saveWorkflowState()
        const result = await editWorkflowWithCopilot(currentWorkflow.id, prompt, {
          conversationId: currentConversationId,
          apply: true,
          maxSteps: 5,
        })
        clearTimeout(timeout)
        if (result.workflow) {
          setWorkflow(result.workflow)
          setWorkflows((c) => [result.workflow!, ...c.filter((i) => i.id !== result.workflow!.id)])
        }
        conversation.setWorkflowContext(currentWorkflow.id, result.conversationId)
        conversation.addAssistantMessage(result.content, {
          toolCalls: result.toolCalls,
          workflowDiff: result.workflowDiff,
          metadata: { mode: 'edit', status: result.status },
        })
        void loadWorkflowRuns(currentWorkflow.id)
      } else {
        // SSE 流式生成：工作流立即上画布，对话文本逐块推送
        isStreamingPath = true
        clearTimeout(timeout)
        let streamedText = ''
        await generateStream(prompt, {
          onWorkflow: (wf) => {
            // 先添加空的 assistant 消息，后续 chunk 逐块更新
            conversation.addAssistantMessage('')
            setTimeout(() => setActiveModule('workflow'), 300)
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
        })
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

  function newConversation() {
    useConversationStore.getState().clear()
    setWorkflowPrompt('')
  }

  function newChat() {
    useConversationStore.getState().clear()
    setActiveModule('chat')
  }

  async function handleChatSend(prompt: string) {
    const conversation = useConversationStore.getState()
    conversation.addUserMessage(prompt)
    conversation.setGenerating(true)
    setWorkflowError('')
    setWorkflowPrompt('')
    let streamedText = ''
    await generateStream(prompt, {
      onWorkflow: () => {
        conversation.addAssistantMessage('')
        setTimeout(() => setActiveModule('workflow'), 300)
      },
      onChunk: (text) => {
        streamedText += text
        conversation.updateLastAssistantMessage(streamedText)
      },
      onDone: () => {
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
      setTerminalTab('logs')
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
    const inputError = getWorkflowInputError(workflow, workflowInput)
    if (inputError) {
      setTerminalTab('logs')
      setWorkflowError(inputError)
      return
    }
    await saveWorkflowState()
    executeStream({
      workflowId: workflow.id,
      input: serializeWorkflowInputs(workflow, workflowInput),
      nodeId: selectedNodeId,
    })
  }

  function createBlankWorkflow(name = '空白工作流'): WorkflowDefinition {
    const now = new Date().toISOString()
    const id = `wf_${Date.now()}`
    return {
      id,
      name,
      description: '手动创建的空白画布。',
      prompt: '',
      nodes: [
        { id: 'starter', type: 'starter', title: '开始', description: '定义用户输入变量。', config: { variables: [{ id: 'query', type: 'paragraph', label: '用户输入', required: true }] }, position: { x: 60, y: 160 }, enabled: true },
        { id: 'end', type: 'end', title: '结束', description: '汇总结果返回用户。', config: { answer: '' }, position: { x: 540, y: 160 }, enabled: true },
      ],
      edges: [{ id: 'e_starter_end', source: 'starter', target: 'end' }],
      createdAt: now,
      updatedAt: now,
    }
  }

  function toBlockType(type: string) {
    if (getBlock(type)) return type
    if (type === 'trigger' || type === 'schedule' || type === 'input') return 'starter'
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

  async function saveWorkflowState() {
    if (!workflow) return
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
      edges: canvasEdges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        sourceHandle: edge.sourceHandle,
        targetHandle: edge.targetHandle,
      })),
      updatedAt: new Date().toISOString(),
    }

    setWorkflow(nextWorkflow)
    setWorkflows((items) => items.map((item) => item.id === nextWorkflow.id ? nextWorkflow : item))
    notifySaveStatus('saving')
    try {
      const res = await fetch(`/api/v1/workflows/${nextWorkflow.id}/state`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(nextWorkflow),
      })
      if (res.ok) {
        notifySaveStatus('saved')
      } else {
        notifySaveStatus('error')
        useToastStore.getState().addToast('error', `保存失败 (${res.status})`)
      }
    } catch {
      notifySaveStatus('error')
      useToastStore.getState().addToast('error', '保存失败，请检查网络连接')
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
      await fetch(`/api/v1/workflows/${id}`, { method: 'DELETE' })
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
      const res = await fetch(`/api/v1/agents/${selectedAgent.id}/run`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ input: { goal, context, tone } })
      })
      const data = (await res.json()) as { run?: AgentRun; error?: string }
      if (!res.ok || !data.run) throw new Error(data.error || '运行失败')
      setAgentRuns((c) => [data.run!, ...c].slice(0, 8))
    } catch (e) { setAgentError(e instanceof Error ? e.message : '运行失败') }
    finally { setIsRunningAgent(false) }
  }

  // ── Render ──
  const selectedStep = workflowRun?.steps.find((step) => step.nodeId === selectedNodeId) ?? null

  // hydration 期间不渲染任何内容，避免闪烁
  if (!hydrated) return <main className="simShell" />

  return (
    <main className={`simShell${isSidebarCollapsed ? ' sidebarCollapsed' : ''}`}>
      {/* ── 左侧导航 ── */}
      <aside className="simSidebar">
        <div className="workspacePicker">
          <div className="workspaceIcon">千</div>
          <span>千智企业工作台</span>
          <ChevronDown size={15} />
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

        <div className="sidebarGroup"><span>协作</span><button title="对话记录" type="button"><MessageSquare size={17} /><span>对话记录</span></button><p>暂无团队会话</p></div>

        <div className="sidebarGroup">
          <span>资源</span>
          <button title="数据表" type="button"><Table2 size={17} /><span>数据表</span></button>
          <button title="文件库" type="button"><Files size={17} /><span>文件库</span></button>
          <button title="知识库" type="button" onClick={() => window.location.href = '/knowledge'}><Database size={17} /><span>知识库</span></button>
          <button className={activeModule === 'integrations' ? 'active' : ''} onClick={() => setActiveModule('integrations')} title="集成插件" type="button"><Wrench size={17} /><span>集成插件</span></button>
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
          <button title="帮助中心" type="button"><HelpCircle size={17} /><span>帮助中心</span></button>
          <Link href="/settings/models" title="模型配置"><Settings size={17} /><span>模型配置</span></Link>
        </div>
      </aside>

      {/* ── 内容区 ── */}
      {activeModule === 'workflow' && (
        <div className="workflowStudio">
          <div className="canvasPane">
            <div className={`workflowMainGrid${isBlockLibraryCollapsed ? ' blockLibraryCollapsed' : ''}`}>
              <aside className="blockLibraryPane">
                <div className="panelSectionHeader">
                  <div>
                    <strong>节点库</strong>
                    <span>拖到画布或点击添加</span>
                  </div>
                  <button onClick={() => setIsBlockLibraryCollapsed((value) => !value)} title={isBlockLibraryCollapsed ? '展开节点库' : '折叠节点库'} type="button">
                    <PanelLeft size={16} />
                  </button>
                </div>
                <div className="blockLibraryBody">
                  <BlockPalette />
                </div>
              </aside>
              <section className="reactFlowCanvasPane">
                <CanvasToolbar onSave={saveWorkflowState} />
                {isRunningWorkflow && (
                  <RunProgressBar
                    steps={workflowRun?.steps ?? []}
                    totalNodes={workflow?.nodes.length ?? 0}
                  />
                )}
                <WorkflowCanvas onNodeSelect={() => setRightTab('config')} />
              </section>
            </div>
            <TerminalPanel
              terminalTab={terminalTab}
              workflowInput={workflowInput}
              workflowInputFields={getStarterVariables(workflow)}
              workflowRun={workflowRun}
              workflowError={workflowError}
              workflowRuns={workflowRuns}
              selectedRunId={selectedRunId}
              onTerminalTabChange={setTerminalTab}
              onWorkflowInputChange={setWorkflowInput}
              onSelectRun={(runId) => void loadWorkflowRunDetail(runId)}
              onClearLogs={() => { setWorkflowRun(null); setSelectedRunId(null); setWorkflowRuns([]) }}
            />
          </div>
          <aside className="copilotPane">
            <div className="copilotTopActions">
              <button disabled={!selectedNodeId || isRunningNode} onClick={() => runSelectedNode('debug')} type="button">
                <Bug size={15} />
                {isRunningNode ? '调试中' : '调试节点'}
              </button>
              <button disabled={!selectedNodeId || isRunningNode} onClick={() => runSelectedNode('run')} type="button">
                <Play size={15} />
                {isRunningNode ? '执行中' : '执行节点'}
              </button>
              <button className="runButton" disabled={!workflow || isRunningWorkflow} onClick={() => runWorkflow()} type="button">
                <Play size={15} />
                {isRunningWorkflow ? '运行中' : '运行流程'}
              </button>
            </div>
            <div className="rightPanelHeader">
              <button className={rightTab === 'copilot' ? 'active' : ''} onClick={() => setRightTab('copilot')} type="button">助手</button>
              <button className={rightTab === 'config' ? 'active' : ''} onClick={() => setRightTab('config')} type="button">配置</button>
            </div>
            <div className="rightPanelBody">
              {rightTab === 'copilot' ? (
                <CopilotPanel
                  workflow={workflow}
                  workflowPrompt={workflowPrompt}
                  workflowError={workflowError}
                  isGeneratingWorkflow={isGeneratingWorkflow}
                  onGenerateWorkflow={generateWorkflow}
                  onWorkflowPromptChange={setWorkflowPrompt}
                  onNewConversation={newConversation}
                />
              ) : (
                <NodePanel
                  isRunningNode={isRunningNode}
                  lastStepOutput={selectedStep?.error || selectedStep?.output || null}
                  onDebugNode={() => runSelectedNode('debug')}
                  onRunNode={() => runSelectedNode('run')}
                />
              )}
            </div>
          </aside>
        </div>
      )}

      {activeModule === 'chat' && (
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
          <ChatView onSend={handleChatSend} isGenerating={isGeneratingWorkflow} />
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

      {activeModule === 'integrations' && <IntegrationsModule />}
      {activeModule === 'logs' && <LogsModule workflowRun={workflowRun} workflowRuns={workflowRuns} agentRuns={agentRuns} />}
      <ToastContainer />
    </main>
  )
}
