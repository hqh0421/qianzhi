'use client'

import Link from 'next/link'
import { FormEvent, PointerEvent, WheelEvent, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  Bot,
  Boxes,
  CheckCircle2,
  ChevronDown,
  Database,
  Files,
  HelpCircle,
  Hand,
  Home,
  ListChecks,
  Logs,
  Maximize2,
  MessageSquare,
  Mic,
  Minus,
  MoreHorizontal,
  MousePointer2,
  PanelLeft,
  Play,
  Plus,
  Redo2,
  Search,
  Send,
  Settings,
  Sparkles,
  Table2,
  Trash2,
  Undo2,
  Upload,
  Workflow,
  Wrench,
  Zap
} from 'lucide-react'
import type { Agent, AgentId, AgentRun } from '@/lib/agents'
import { agents } from '@/lib/agents'
import { getWorkflowPlugin, workflowPlugins } from '@/lib/plugins'
import type { WorkflowDefinition, WorkflowRun } from '@/lib/workflows'
import './page.css'

type WorkspaceModule = 'workflow' | 'agents' | 'integrations' | 'logs'
type RightPanelTab = 'copilot' | 'toolbar' | 'editor'
type TerminalTab = 'logs' | 'output' | 'input'
type CanvasMode = 'move' | 'select'

type CanvasViewport = {
  x: number
  y: number
  scale: number
}

type SelectionBox = {
  x: number
  y: number
  width: number
  height: number
}

const initialAgentInput = {
  goal: agents[0].example,
  context: '',
  tone: agents[0].fields.toneOptions[0]
}

const initialWorkflowPrompt =
  '创建一个销售线索跟进工作流：每天上午 9 点读取新增线索，判断客户意向等级，高意向客户生成跟进话术并提醒销售，低意向客户写入培育列表。'

const workflowSuggestions = ['接入企业微信通知', '增加知识库检索节点', '改成工作日 9 点运行', '把结果写入客户表']

const tabLabels: Record<RightPanelTab, string> = {
  copilot: '千智助手',
  toolbar: '节点库',
  editor: '配置'
}

const terminalLabels: Record<TerminalTab, string> = {
  logs: '运行日志',
  output: '输出结果',
  input: '输入参数'
}

const statusLabels = {
  succeeded: '成功',
  idle: '待运行'
}

export default function HomePage() {
  const [activeModule, setActiveModule] = useState<WorkspaceModule>('workflow')
  const [rightTab, setRightTab] = useState<RightPanelTab>('copilot')
  const [terminalTab, setTerminalTab] = useState<TerminalTab>('logs')
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([])
  const [workflow, setWorkflow] = useState<WorkflowDefinition | null>(null)
  const [workflowPrompt, setWorkflowPrompt] = useState(initialWorkflowPrompt)
  const [workflowInput, setWorkflowInput] = useState('客户来源=官网表单；意向阈值=高；通知人=销售主管')
  const [workflowRun, setWorkflowRun] = useState<WorkflowRun | null>(null)
  const [isGeneratingWorkflow, setIsGeneratingWorkflow] = useState(false)
  const [isRunningWorkflow, setIsRunningWorkflow] = useState(false)
  const [workflowError, setWorkflowError] = useState('')

  const [selectedAgentId, setSelectedAgentId] = useState<AgentId>(agents[0].id)
  const [goal, setGoal] = useState(initialAgentInput.goal)
  const [context, setContext] = useState(initialAgentInput.context)
  const [tone, setTone] = useState(initialAgentInput.tone)
  const [agentRuns, setAgentRuns] = useState<AgentRun[]>([])
  const [isRunningAgent, setIsRunningAgent] = useState(false)
  const [agentError, setAgentError] = useState('')

  const selectedAgent = useMemo(
    () => agents.find((agent) => agent.id === selectedAgentId) ?? agents[0],
    [selectedAgentId]
  )

  useEffect(() => {
    void loadWorkflows()
  }, [])

  async function loadWorkflows() {
    const response = await fetch('/api/v1/workflows', { cache: 'no-store' })
    const data = (await response.json()) as { workflows?: WorkflowDefinition[] }
    const loaded = data.workflows || []
    setWorkflows(loaded)
    setWorkflow((current) => current || loaded[0] || null)
  }

  async function generateWorkflow(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault()
    setIsGeneratingWorkflow(true)
    setWorkflowError('')
    setWorkflowRun(null)
    setRightTab('copilot')

    try {
      const response = await fetch('/api/v1/workflows/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: workflowPrompt })
      })
      const data = (await response.json()) as { workflow?: WorkflowDefinition; error?: string }

      if (!response.ok || !data.workflow) {
        throw new Error(data.error || '生成工作流失败')
      }

      setWorkflow(data.workflow)
      setWorkflows((current) => [data.workflow!, ...current.filter((item) => item.id !== data.workflow!.id)])
    } catch (error) {
      setWorkflowError(error instanceof Error ? error.message : '生成工作流失败')
    } finally {
      setIsGeneratingWorkflow(false)
    }
  }

  async function runWorkflow() {
    if (!workflow) return
    setIsRunningWorkflow(true)
    setWorkflowError('')
    setTerminalTab('logs')

    try {
      const response = await fetch('/api/v1/workflows/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ workflowId: workflow.id, input: workflowInput })
      })
      const data = (await response.json()) as { run?: WorkflowRun; error?: string }

      if (!response.ok || !data.run) {
        throw new Error(data.error || '运行工作流失败')
      }

      setWorkflowRun(data.run)
    } catch (error) {
      setWorkflowError(error instanceof Error ? error.message : '运行工作流失败')
    } finally {
      setIsRunningWorkflow(false)
    }
  }

  function selectAgent(agent: Agent) {
    setSelectedAgentId(agent.id)
    setGoal(agent.example)
    setContext('')
    setTone(agent.fields.toneOptions[0])
    setAgentError('')
  }

  async function runAgent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setIsRunningAgent(true)
    setAgentError('')

    try {
      const response = await fetch(`/api/v1/agents/${selectedAgent.id}/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ input: { goal, context, tone } })
      })
      const data = (await response.json()) as { run?: AgentRun; error?: string }

      if (!response.ok || !data.run) {
        throw new Error(data.error || '运行失败')
      }

      setAgentRuns((current) => [data.run!, ...current].slice(0, 8))
    } catch (error) {
      setAgentError(error instanceof Error ? error.message : '运行失败')
    } finally {
      setIsRunningAgent(false)
    }
  }

  return (
    <main className="simShell">
      <aside className="simSidebar">
        <div className="workspacePicker">
          <div className="workspaceIcon">千</div>
          <span>千智企业工作台</span>
          <ChevronDown size={15} />
          <PanelLeft className="collapseIcon" size={17} />
        </div>

        <nav className="sidebarNav">
          <button className={activeModule === 'workflow' ? 'active' : ''} onClick={() => setActiveModule('workflow')} type="button">
            <Home size={17} />
            工作流
          </button>
          <button className={activeModule === 'agents' ? 'active' : ''} onClick={() => setActiveModule('agents')} type="button">
            <Bot size={17} />
            智能体
          </button>
          <button type="button">
            <Search size={17} />
            全局搜索
          </button>
        </nav>

        <div className="sidebarGroup">
          <span>协作</span>
          <button type="button">
            <MessageSquare size={17} />
            对话记录
          </button>
          <p>暂无团队会话</p>
        </div>

        <div className="sidebarGroup">
          <span>资源</span>
          <button type="button">
            <Table2 size={17} />
            数据表
          </button>
          <button type="button">
            <Files size={17} />
            文件库
          </button>
          <button type="button">
            <Database size={17} />
            知识库
          </button>
          <button className={activeModule === 'integrations' ? 'active' : ''} onClick={() => setActiveModule('integrations')} type="button">
            <Wrench size={17} />
            集成插件
          </button>
          <button className={activeModule === 'logs' ? 'active' : ''} onClick={() => setActiveModule('logs')} type="button">
            <Logs size={17} />
            运行日志
          </button>
        </div>

        <div className="sidebarGroup workflowsGroup">
          <div className="groupHeader">
            <span>工作流列表</span>
            <div>
              <MoreHorizontal size={15} />
              <Plus size={15} />
            </div>
          </div>
          {workflows.length ? (
            workflows.slice(0, 8).map((item) => (
              <button
                className={workflow?.id === item.id ? 'active workflowItem' : 'workflowItem'}
                key={item.id}
                onClick={() => {
                  setWorkflow(item)
                  setActiveModule('workflow')
                }}
                type="button"
              >
                {item.name}
              </button>
            ))
          ) : (
            <button className="active workflowItem" type="button">
              默认工作流
            </button>
          )}
        </div>

        <div className="sidebarFooter">
          <button type="button">
            <HelpCircle size={17} />
            帮助中心
          </button>
          <Link href="/settings/models">
            <Settings size={17} />
            模型配置
          </Link>
        </div>
      </aside>

      {activeModule === 'workflow' ? (
        <WorkflowStudio
          workflow={workflow}
          workflowInput={workflowInput}
          workflowPrompt={workflowPrompt}
          workflowRun={workflowRun}
          workflowError={workflowError}
          rightTab={rightTab}
          terminalTab={terminalTab}
          isGeneratingWorkflow={isGeneratingWorkflow}
          isRunningWorkflow={isRunningWorkflow}
          onGenerateWorkflow={generateWorkflow}
          onRunWorkflow={runWorkflow}
          onRightTabChange={setRightTab}
          onTerminalTabChange={setTerminalTab}
          onWorkflowInputChange={setWorkflowInput}
          onWorkflowPromptChange={setWorkflowPrompt}
        />
      ) : null}

      {activeModule === 'agents' ? (
        <AgentsModule
          agentError={agentError}
          agentRuns={agentRuns}
          context={context}
          goal={goal}
          isRunningAgent={isRunningAgent}
          onContextChange={setContext}
          onGoalChange={setGoal}
          onRunAgent={runAgent}
          onSelectAgent={selectAgent}
          onToneChange={setTone}
          selectedAgent={selectedAgent}
          tone={tone}
        />
      ) : null}

      {activeModule === 'integrations' ? <IntegrationsModule /> : null}
      {activeModule === 'logs' ? <LogsModule workflowRun={workflowRun} agentRuns={agentRuns} /> : null}
    </main>
  )
}

function WorkflowStudio({
  workflow,
  workflowInput,
  workflowPrompt,
  workflowRun,
  workflowError,
  rightTab,
  terminalTab,
  isGeneratingWorkflow,
  isRunningWorkflow,
  onGenerateWorkflow,
  onRunWorkflow,
  onRightTabChange,
  onTerminalTabChange,
  onWorkflowInputChange,
  onWorkflowPromptChange
}: {
  workflow: WorkflowDefinition | null
  workflowInput: string
  workflowPrompt: string
  workflowRun: WorkflowRun | null
  workflowError: string
  rightTab: RightPanelTab
  terminalTab: TerminalTab
  isGeneratingWorkflow: boolean
  isRunningWorkflow: boolean
  onGenerateWorkflow: (event?: FormEvent<HTMLFormElement>) => void
  onRunWorkflow: () => void
  onRightTabChange: (tab: RightPanelTab) => void
  onTerminalTabChange: (tab: TerminalTab) => void
  onWorkflowInputChange: (value: string) => void
  onWorkflowPromptChange: (value: string) => void
}) {
  const canvasRef = useRef<HTMLDivElement | null>(null)
  const interactionRef = useRef<{
    pointerId: number
    startClientX: number
    startClientY: number
    startViewport: CanvasViewport
    startWorldX: number
    startWorldY: number
    type: 'pan' | 'select'
  } | null>(null)
  const [canvasMode, setCanvasMode] = useState<CanvasMode>('move')
  const [viewport, setViewport] = useState<CanvasViewport>({ x: 240, y: 150, scale: 1 })
  const [undoStack, setUndoStack] = useState<CanvasViewport[]>([])
  const [redoStack, setRedoStack] = useState<CanvasViewport[]>([])
  const [selectionBox, setSelectionBox] = useState<SelectionBox | null>(null)
  const [selectedNodeIds, setSelectedNodeIds] = useState<string[]>([])
  const [isCanvasFullscreen, setIsCanvasFullscreen] = useState(false)

  function commitViewport(nextViewport: CanvasViewport) {
    setUndoStack((current) => [...current.slice(-19), viewport])
    setRedoStack([])
    setViewport(nextViewport)
  }

  function clientToWorld(clientX: number, clientY: number) {
    const rect = canvasRef.current?.getBoundingClientRect()
    if (!rect) return { x: 0, y: 0 }
    return {
      x: (clientX - rect.left - viewport.x) / viewport.scale,
      y: (clientY - rect.top - viewport.y) / viewport.scale
    }
  }

  function zoomCanvas(nextScale: number, focalClientX?: number, focalClientY?: number) {
    const scale = Math.min(1.8, Math.max(0.45, Number(nextScale.toFixed(2))))
    const rect = canvasRef.current?.getBoundingClientRect()
    const focalX = focalClientX ?? (rect ? rect.left + rect.width / 2 : 0)
    const focalY = focalClientY ?? (rect ? rect.top + rect.height / 2 : 0)
    const worldPoint = clientToWorld(focalX, focalY)
    const nextViewport = {
      x: focalX - (rect?.left ?? 0) - worldPoint.x * scale,
      y: focalY - (rect?.top ?? 0) - worldPoint.y * scale,
      scale
    }
    commitViewport(nextViewport)
  }

  function handleCanvasWheel(event: WheelEvent<HTMLDivElement>) {
    if (!event.ctrlKey) return
    event.preventDefault()
    const direction = event.deltaY > 0 ? -1 : 1
    zoomCanvas(viewport.scale + direction * 0.1, event.clientX, event.clientY)
  }

  function handleCanvasPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0 || (event.target as HTMLElement).closest('.simNode')) return
    const worldPoint = clientToWorld(event.clientX, event.clientY)
    interactionRef.current = {
      pointerId: event.pointerId,
      startClientX: event.clientX,
      startClientY: event.clientY,
      startViewport: viewport,
      startWorldX: worldPoint.x,
      startWorldY: worldPoint.y,
      type: canvasMode === 'move' ? 'pan' : 'select'
    }
    event.currentTarget.setPointerCapture(event.pointerId)

    if (canvasMode === 'select') {
      setSelectionBox({ x: worldPoint.x, y: worldPoint.y, width: 0, height: 0 })
      setSelectedNodeIds([])
    }
  }

  function handleCanvasPointerMove(event: PointerEvent<HTMLDivElement>) {
    const interaction = interactionRef.current
    if (!interaction || interaction.pointerId !== event.pointerId) return

    if (interaction.type === 'pan') {
      setViewport({
        x: interaction.startViewport.x + event.clientX - interaction.startClientX,
        y: interaction.startViewport.y + event.clientY - interaction.startClientY,
        scale: interaction.startViewport.scale
      })
      return
    }

    const worldPoint = clientToWorld(event.clientX, event.clientY)
    setSelectionBox({
      x: Math.min(interaction.startWorldX, worldPoint.x),
      y: Math.min(interaction.startWorldY, worldPoint.y),
      width: Math.abs(worldPoint.x - interaction.startWorldX),
      height: Math.abs(worldPoint.y - interaction.startWorldY)
    })
  }

  function handleCanvasPointerUp(event: PointerEvent<HTMLDivElement>) {
    const interaction = interactionRef.current
    if (!interaction || interaction.pointerId !== event.pointerId) return

    if (interaction.type === 'pan') {
      const nextViewport = {
        x: interaction.startViewport.x + event.clientX - interaction.startClientX,
        y: interaction.startViewport.y + event.clientY - interaction.startClientY,
        scale: interaction.startViewport.scale
      }
      if (
        nextViewport.x !== interaction.startViewport.x ||
        nextViewport.y !== interaction.startViewport.y
      ) {
        commitViewport(nextViewport)
      }
    }

    if (interaction.type === 'select' && selectionBox && workflow) {
      const selected = workflow.nodes
        .filter((node) => {
          const nodeBox = {
            x: node.position.x,
            y: node.position.y,
            width: 150,
            height: 92
          }
          return (
            nodeBox.x < selectionBox.x + selectionBox.width &&
            nodeBox.x + nodeBox.width > selectionBox.x &&
            nodeBox.y < selectionBox.y + selectionBox.height &&
            nodeBox.y + nodeBox.height > selectionBox.y
          )
        })
        .map((node) => node.id)
      setSelectedNodeIds(selected)
      setSelectionBox(null)
    }

    interactionRef.current = null
    event.currentTarget.releasePointerCapture(event.pointerId)
  }

  function undoCanvas() {
    setUndoStack((current) => {
      const previous = current.at(-1)
      if (!previous) return current
      setRedoStack((redo) => [...redo, viewport])
      setViewport(previous)
      return current.slice(0, -1)
    })
  }

  function redoCanvas() {
    setRedoStack((current) => {
      const next = current.at(-1)
      if (!next) return current
      setUndoStack((undo) => [...undo, viewport])
      setViewport(next)
      return current.slice(0, -1)
    })
  }

  function resetCanvasView() {
    commitViewport({ x: 240, y: 150, scale: 1 })
    setSelectedNodeIds([])
    setSelectionBox(null)
  }

  return (
    <section className="workflowStudio">
      <div className="canvasPane">
        <div className={isCanvasFullscreen ? 'workflowCanvasArea fullscreenCanvas' : 'workflowCanvasArea'}>
          <div className="canvasHeader">
            <div>
              <span>流程编排</span>
              <strong>{workflow?.name || '未命名工作流'}</strong>
            </div>
            <div>
              <button type="button">
                <Sparkles size={15} />
                智能生成
              </button>
              <button type="button">
                <CheckCircle2 size={15} />
                已保存
              </button>
            </div>
          </div>

          {workflow ? (
            <div
              className={`canvasViewport mode-${canvasMode}`}
              onPointerDown={handleCanvasPointerDown}
              onPointerMove={handleCanvasPointerMove}
              onPointerUp={handleCanvasPointerUp}
              onWheel={handleCanvasWheel}
              ref={canvasRef}
            >
              <div
                className="absoluteCanvas"
                style={{
                  width: 1100,
                  height: 420,
                  transform: `translate(${viewport.x}px, ${viewport.y}px) scale(${viewport.scale})`
                }}
              >
              <svg className="edgeLayer" viewBox="0 0 1100 420">
                {workflow.edges.map((edge) => {
                  const source = workflow.nodes.find((node) => node.id === edge.source)
                  const target = workflow.nodes.find((node) => node.id === edge.target)
                  if (!source || !target) return null
                  const sx = source.position.x + 150
                  const sy = source.position.y + 38
                  const tx = target.position.x
                  const ty = target.position.y + 38
                  return (
                    <path
                      d={`M ${sx} ${sy} C ${sx + 70} ${sy}, ${tx - 70} ${ty}, ${tx} ${ty}`}
                      key={edge.id}
                      className="edgePath"
                    />
                  )
                })}
              </svg>
              {selectionBox ? (
                <div
                  className="selectionBox"
                  style={{
                    left: selectionBox.x,
                    top: selectionBox.y,
                    width: selectionBox.width,
                    height: selectionBox.height
                  }}
                />
              ) : null}
              {workflow.nodes.map((node) => {
                const plugin = getWorkflowPlugin(node.type)
                const Icon = plugin.icon
                const selected = selectedNodeIds.includes(node.id)
                return (
                  <div
                    className={selected ? 'simNode selected' : 'simNode'}
                    key={node.id}
                    style={{
                      left: node.position.x,
                      top: node.position.y,
                      borderColor: selected ? '#2563eb' : `${plugin.accent}40`
                    }}
                  >
                    <div className="nodeHead">
                      <span style={{ backgroundColor: plugin.accent }}>
                        <Icon size={11} />
                      </span>
                      <strong>{node.title}</strong>
                    </div>
                    <dl>
                      <div>
                        <dt>类型</dt>
                        <dd>{plugin.label}</dd>
                      </div>
                      <div>
                        <dt>状态</dt>
                        <dd>{workflowRun ? statusLabels.succeeded : statusLabels.idle}</dd>
                      </div>
                    </dl>
                    <small>{node.description}</small>
                  </div>
                )
              })}
              </div>
            </div>
          ) : (
            <div className="canvasEmpty">
              <Workflow size={28} />
              <strong>暂无工作流</strong>
              <span>在右侧告诉千智助手你的业务流程，它会生成节点和连接关系。</span>
            </div>
          )}
          <div className="canvasControls">
            <div className="canvasModeMenu">
              <button className={canvasMode === 'move' ? 'active' : ''} onClick={() => setCanvasMode('move')} title="移动画板" type="button">
                <Hand size={16} />
                <span>移动</span>
              </button>
              <button className={canvasMode === 'select' ? 'active' : ''} onClick={() => setCanvasMode('select')} title="框选节点" type="button">
                <MousePointer2 size={16} />
                <span>框选</span>
              </button>
            </div>
            <button disabled={!undoStack.length} onClick={undoCanvas} title="撤销视图移动" type="button">
              <Undo2 size={17} />
            </button>
            <button disabled={!redoStack.length} onClick={redoCanvas} title="前进视图移动" type="button">
              <Redo2 size={17} />
            </button>
            <button disabled={viewport.scale <= 0.45} onClick={() => zoomCanvas(viewport.scale - 0.1)} title="缩小画板" type="button">
              <Minus size={17} />
            </button>
            <span className="canvasZoomValue">{Math.round(viewport.scale * 100)}%</span>
            <button disabled={viewport.scale >= 1.8} onClick={() => zoomCanvas(viewport.scale + 0.1)} title="放大画板" type="button">
              <Plus size={17} />
            </button>
            <button onClick={resetCanvasView} title="重置画板位置" type="button">
              <Workflow size={17} />
            </button>
            <button onClick={() => setIsCanvasFullscreen((value) => !value)} title="全屏显示画板" type="button">
              <Maximize2 size={17} />
            </button>
          </div>
        </div>

        <TerminalPanel
          terminalTab={terminalTab}
          workflowInput={workflowInput}
          workflowRun={workflowRun}
          onTerminalTabChange={onTerminalTabChange}
          onWorkflowInputChange={onWorkflowInputChange}
        />
      </div>

      <aside className="copilotPane">
        <div className="copilotTopActions">
          <button type="button">
            <MoreHorizontal size={17} />
          </button>
          <button type="button">
            <Bot size={17} />
          </button>
          <button className="deployButton" type="button">
            发布
          </button>
          <button className="runButton" disabled={!workflow || isRunningWorkflow} onClick={onRunWorkflow} type="button">
            <Play size={15} />
            {isRunningWorkflow ? '运行中' : '运行'}
          </button>
        </div>

        <div className="rightTabs">
          {(['copilot', 'toolbar', 'editor'] as RightPanelTab[]).map((tab) => (
            <button className={rightTab === tab ? 'active' : ''} key={tab} onClick={() => onRightTabChange(tab)} type="button">
              {tabLabels[tab]}
            </button>
          ))}
        </div>

        {rightTab === 'copilot' ? (
          <CopilotPanel
            isGeneratingWorkflow={isGeneratingWorkflow}
            onGenerateWorkflow={onGenerateWorkflow}
            onWorkflowPromptChange={onWorkflowPromptChange}
            workflow={workflow}
            workflowError={workflowError}
            workflowPrompt={workflowPrompt}
          />
        ) : null}
        {rightTab === 'toolbar' ? <PluginToolbar /> : null}
        {rightTab === 'editor' ? <EditorPanel workflow={workflow} /> : null}
      </aside>
    </section>
  )
}

function CopilotPanel({
  workflow,
  workflowPrompt,
  workflowError,
  isGeneratingWorkflow,
  onGenerateWorkflow,
  onWorkflowPromptChange
}: {
  workflow: WorkflowDefinition | null
  workflowPrompt: string
  workflowError: string
  isGeneratingWorkflow: boolean
  onGenerateWorkflow: (event?: FormEvent<HTMLFormElement>) => void
  onWorkflowPromptChange: (value: string) => void
}) {
  return (
    <div className="copilotContent">
      <div className="copilotTranscript">
        <h2>{workflow?.name || '千智工作流助手'}</h2>
        {workflow ? (
          <>
            <p>{workflow.description}</p>
            <p>
              我已经把你的需求拆成 {workflow.nodes.length} 个可执行节点，并连接成一条初版流程。你可以继续让我增加企业微信、知识库、审批、邮件或数据表节点。
            </p>
          </>
        ) : (
          <p>告诉我你想自动化的业务流程，我会生成工作流节点、连接关系和可运行的初始配置。</p>
        )}
        {workflowError ? (
          <div className="copilotError">
            <AlertTriangle size={16} />
            {workflowError}
          </div>
        ) : null}
        <div className="followUps">
          <span>常用追问</span>
          {workflowSuggestions.map((suggestion, index) => (
            <button
              key={suggestion}
              onClick={() => onWorkflowPromptChange(`${workflowPrompt}\n${suggestion}`)}
              type="button"
            >
              <small>{index + 1}</small>
              {suggestion}
              <span>→</span>
            </button>
          ))}
        </div>
      </div>

      <form className="copilotComposer" onSubmit={onGenerateWorkflow}>
        <textarea
          onChange={(event) => onWorkflowPromptChange(event.target.value)}
          placeholder="给千智发送消息，描述你要自动化的业务流程"
          rows={3}
          value={workflowPrompt}
        />
        <div>
          <button type="button">
            <Plus size={17} />
          </button>
          <button type="button">
            <Upload size={17} />
          </button>
          <button type="button">/</button>
          <button type="button">
            <Mic size={17} />
          </button>
          <button className="sendButton" disabled={isGeneratingWorkflow} type="submit">
            {isGeneratingWorkflow ? <Activity className="spin" size={17} /> : <Send size={17} />}
          </button>
        </div>
      </form>
    </div>
  )
}

function PluginToolbar() {
  const groups = Array.from(new Set(workflowPlugins.map((plugin) => plugin.group)))
  return (
    <div className="toolbarContent">
      {groups.map((group) => (
        <section key={group}>
          <h3>{group}</h3>
          <div className="pluginGrid">
            {workflowPlugins
              .filter((plugin) => plugin.group === group)
              .map((plugin) => {
                const Icon = plugin.icon
                return (
                  <button key={`${group}-${plugin.type}`} type="button">
                    <span style={{ backgroundColor: plugin.accent }}>
                      <Icon size={14} />
                    </span>
                    <strong>{plugin.label}</strong>
                    <small>{plugin.description}</small>
                  </button>
                )
              })}
          </div>
        </section>
      ))}
    </div>
  )
}

function EditorPanel({ workflow }: { workflow: WorkflowDefinition | null }) {
  return (
    <div className="editorContent">
      <h3>工作流配置</h3>
      <pre>{workflow ? JSON.stringify(workflow, null, 2) : '未选择工作流。'}</pre>
    </div>
  )
}

function TerminalPanel({
  terminalTab,
  workflowInput,
  workflowRun,
  onTerminalTabChange,
  onWorkflowInputChange
}: {
  terminalTab: TerminalTab
  workflowInput: string
  workflowRun: WorkflowRun | null
  onTerminalTabChange: (tab: TerminalTab) => void
  onWorkflowInputChange: (value: string) => void
}) {
  return (
    <div className="terminalPanel">
      <div className="terminalTabs">
        {(['logs', 'output', 'input'] as TerminalTab[]).map((tab) => (
          <button className={terminalTab === tab ? 'active' : ''} key={tab} onClick={() => onTerminalTabChange(tab)} type="button">
            {terminalLabels[tab]}
          </button>
        ))}
        <div className="terminalActions">
          <Search size={16} />
          <Trash2 size={16} />
          <Upload size={16} />
          <MoreHorizontal size={16} />
          <ChevronDown size={16} />
        </div>
      </div>

      <div className="terminalBody">
        {terminalTab === 'logs' ? (
          <div className="logsPane">
            {(workflowRun?.steps || []).length ? (
              workflowRun?.steps.map((step, index) => (
                <button key={`${step.nodeId}-${index}`} type="button">
                  <span className={`logIcon type-${step.type}`}>{index + 1}</span>
                  <strong>{step.title}</strong>
                  <small>{statusLabels[step.status]}</small>
                </button>
              ))
            ) : (
              <p>暂无运行日志。</p>
            )}
          </div>
        ) : null}

        {terminalTab === 'output' ? (
          <div className="outputPane">
            <pre>{workflowRun?.output || '运行工作流后可查看输出结果。'}</pre>
          </div>
        ) : null}

        {terminalTab === 'input' ? (
          <div className="inputPane">
            <textarea onChange={(event) => onWorkflowInputChange(event.target.value)} rows={7} value={workflowInput} />
          </div>
        ) : null}
      </div>
    </div>
  )
}

function AgentsModule({
  selectedAgent,
  tone,
  goal,
  context,
  agentRuns,
  agentError,
  isRunningAgent,
  onSelectAgent,
  onToneChange,
  onGoalChange,
  onContextChange,
  onRunAgent
}: {
  selectedAgent: Agent
  tone: string
  goal: string
  context: string
  agentRuns: AgentRun[]
  agentError: string
  isRunningAgent: boolean
  onSelectAgent: (agent: Agent) => void
  onToneChange: (tone: string) => void
  onGoalChange: (goal: string) => void
  onContextChange: (context: string) => void
  onRunAgent: (event: FormEvent<HTMLFormElement>) => void
}) {
  const latestRun = agentRuns[0]
  return (
    <section className="modulePage">
      <header>
        <span>智能体应用</span>
        <h1>面向业务场景的智能助手</h1>
      </header>
      <div className="agentModuleGrid">
        <aside>
          {agents.map((agent) => (
            <button className={agent.id === selectedAgent.id ? 'active' : ''} key={agent.id} onClick={() => onSelectAgent(agent)} type="button">
              <strong>{agent.name}</strong>
              <small>{agent.promise}</small>
            </button>
          ))}
        </aside>
        <form onSubmit={onRunAgent}>
          <h2>{selectedAgent.name}</h2>
          <label>
            {selectedAgent.fields.goalLabel}
            <textarea onChange={(event) => onGoalChange(event.target.value)} rows={4} value={goal} placeholder={selectedAgent.fields.goalPlaceholder} />
          </label>
          <label>
            {selectedAgent.fields.contextLabel}
            <textarea onChange={(event) => onContextChange(event.target.value)} rows={5} value={context} placeholder={selectedAgent.fields.contextPlaceholder} />
          </label>
          <div className="toneOptions">
            {selectedAgent.fields.toneOptions.map((option) => (
              <button className={option === tone ? 'selected' : ''} key={option} onClick={() => onToneChange(option)} type="button">
                {option}
              </button>
            ))}
          </div>
          {agentError ? <div className="errorBox">{agentError}</div> : null}
          <button className="runButton wide" disabled={isRunningAgent} type="submit">
            <Play size={15} />
            {isRunningAgent ? '运行中' : '运行智能体'}
          </button>
        </form>
        <section>
          <h2>运行结果</h2>
          <pre>{latestRun?.output || '暂无输出。'}</pre>
        </section>
      </div>
    </section>
  )
}

function IntegrationsModule() {
  return (
    <section className="modulePage">
      <header>
        <span>集成插件</span>
        <h1>连接企业系统和外部服务</h1>
      </header>
      <div className="pluginListPage">
        {workflowPlugins.map((plugin) => {
          const Icon = plugin.icon
          return (
            <article key={`integration-${plugin.type}`}>
              <span style={{ backgroundColor: plugin.accent }}>
                <Icon size={18} />
              </span>
              <strong>{plugin.label}</strong>
              <p>{plugin.description}</p>
              <small>{plugin.group}</small>
            </article>
          )
        })}
      </div>
    </section>
  )
}

function LogsModule({ workflowRun, agentRuns }: { workflowRun: WorkflowRun | null; agentRuns: AgentRun[] }) {
  return (
    <section className="modulePage">
      <header>
        <span>审计与日志</span>
        <h1>运行记录</h1>
      </header>
      <div className="logsPage">
        <section>
          <h2>工作流</h2>
          {(workflowRun?.steps || []).length ? (
            workflowRun?.steps.map((step) => (
              <div key={step.nodeId}>
                <ListChecks size={16} />
                <strong>{step.title}</strong>
                <span>{statusLabels[step.status]}</span>
              </div>
            ))
          ) : (
            <p>暂无工作流运行记录。</p>
          )}
        </section>
        <section>
          <h2>智能体</h2>
          {agentRuns.length ? (
            agentRuns.map((run) => (
              <div key={run.id}>
                <Bot size={16} />
                <strong>{run.agentName}</strong>
                <span>{run.model}</span>
              </div>
            ))
          ) : (
            <p>暂无智能体运行记录。</p>
          )}
        </section>
      </div>
    </section>
  )
}
