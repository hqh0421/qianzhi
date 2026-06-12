'use client'

import Link from 'next/link'
import { FormEvent, useEffect, useMemo, useState } from 'react'
import {
  Bot,
  ChevronDown,
  Database,
  Files,
  HelpCircle,
  Home,
  Logs,
  MessageSquare,
  MoreHorizontal,
  PanelLeft,
  Plus,
  Search,
  Settings,
  Table2,
  Wrench
} from 'lucide-react'
import type { Agent, AgentId, AgentRun } from '@/lib/agents'
import { agents } from '@/lib/agents'
import type { WorkflowDefinition, WorkflowRun } from '@/lib/workflows'
import { CopilotPanel } from '@/components/workspace/copilot-panel'
import { TerminalPanel } from '@/components/workspace/terminal-panel'
import { AgentsModule } from '@/components/workspace/agents-module'
import { IntegrationsModule } from '@/components/workspace/integrations-module'
import { LogsModule } from '@/components/workspace/logs-module'
import { WorkflowCanvas } from '@/components/workflow/workflow-canvas'
import { NodePanel } from '@/components/workflow/node-panel'
import './page.css'

type WorkspaceModule = 'workflow' | 'agents' | 'integrations' | 'logs'

const initialAgentInput = {
  goal: agents[0].example,
  context: '',
  tone: agents[0].fields.toneOptions[0]
}

const initialWorkflowPrompt =
  '当有新的高意向客户提交表单时，自动在企业微信群通知销售主管，并创建跟进任务，3 天后未跟进自动提醒。'

export default function HomePage() {
  // ── Module navigation ──
  const [activeModule, setActiveModule] = useState<WorkspaceModule>('workflow')
  const [terminalTab, setTerminalTab] = useState<'logs' | 'output' | 'input'>('logs')

  // ── Workflow state ──
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([])
  const [workflow, setWorkflow] = useState<WorkflowDefinition | null>(null)
  const [openWorkflowMenuId, setOpenWorkflowMenuId] = useState<string | null>(null)
  const [workflowPrompt, setWorkflowPrompt] = useState(initialWorkflowPrompt)
  const [workflowInput, setWorkflowInput] = useState('客户来源=官网表单；意向阈值=高；通知人=销售主管')
  const [workflowRun, setWorkflowRun] = useState<WorkflowRun | null>(null)
  const [isGeneratingWorkflow, setIsGeneratingWorkflow] = useState(false)
  const [workflowError, setWorkflowError] = useState('')

  // ── Agent state ──
  const [selectedAgentId, setSelectedAgentId] = useState<AgentId>(agents[0].id)
  const [goal, setGoal] = useState(initialAgentInput.goal)
  const [context, setContext] = useState(initialAgentInput.context)
  const [tone, setTone] = useState(initialAgentInput.tone)
  const [agentRuns, setAgentRuns] = useState<AgentRun[]>([])
  const [isRunningAgent, setIsRunningAgent] = useState(false)
  const [agentError, setAgentError] = useState('')

  const selectedAgent = useMemo(
    () => agents.find((a) => a.id === selectedAgentId) ?? agents[0],
    [selectedAgentId]
  )

  useEffect(() => { void loadWorkflows() }, [])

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
    setWorkflow((c) => c || loaded[0])
  }

  async function generateWorkflow(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault()
    setIsGeneratingWorkflow(true)
    setWorkflowError('')
    setWorkflowRun(null)
    try {
      const res = await fetch('/api/v1/workflows/generate', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: workflowPrompt })
      })
      const data = (await res.json()) as { workflow?: WorkflowDefinition; error?: string }
      if (!res.ok || !data.workflow) throw new Error(data.error || '生成工作流失败')
      setWorkflow(data.workflow)
      setWorkflows((c) => [data.workflow!, ...c.filter((i) => i.id !== data.workflow!.id)])
    } catch (e) { setWorkflowError(e instanceof Error ? e.message : '生成工作流失败') }
    finally { setIsGeneratingWorkflow(false) }
  }

  async function runWorkflow() {
    if (!workflow) return
    setTerminalTab('logs')
    setWorkflowError('')
    try {
      const res = await fetch('/api/v1/workflows/run', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ workflowId: workflow.id, input: workflowInput })
      })
      const data = (await res.json()) as { run?: WorkflowRun; error?: string }
      if (!res.ok || !data.run) throw new Error(data.error || '运行工作流失败')
      setWorkflowRun(data.run)
    } catch (e) { setWorkflowError(e instanceof Error ? e.message : '运行工作流失败') }
  }

  function createBlankWorkflow(name = '空白工作流'): WorkflowDefinition {
    const now = new Date().toISOString()
    return { id: `wf_${Date.now()}`, name, description: '手动创建的空白画布。', prompt: '', nodes: [], edges: [], createdAt: now, updatedAt: now }
  }

  function createNewWorkflow() {
    const next = createBlankWorkflow(`空白工作流 ${workflows.length + 1}`)
    setWorkflows((c) => [next, ...c])
    setWorkflow(next)
    setActiveModule('workflow')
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

  function deleteWorkflow(id: string) {
    const next = workflows.filter((i) => i.id !== id)
    const fb = next[0] ?? createBlankWorkflow()
    setWorkflows(next.length ? next : [fb]); if (workflow?.id === id) setWorkflow(fb)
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
  return (
    <main className="simShell">
      {/* ── 左侧导航 ── */}
      <aside className="simSidebar">
        <div className="workspacePicker">
          <div className="workspaceIcon">千</div>
          <span>千智企业工作台</span>
          <ChevronDown size={15} />
          <PanelLeft className="collapseIcon" size={17} />
        </div>

        <nav className="sidebarNav">
          <button className={activeModule === 'workflow' ? 'active' : ''} onClick={() => setActiveModule('workflow')} type="button"><Home size={17} />工作流</button>
          <button className={activeModule === 'agents' ? 'active' : ''} onClick={() => setActiveModule('agents')} type="button"><Bot size={17} />智能体</button>
          <button type="button"><Search size={17} />全局搜索</button>
        </nav>

        <div className="sidebarGroup"><span>协作</span><button type="button"><MessageSquare size={17} />对话记录</button><p>暂无团队会话</p></div>

        <div className="sidebarGroup">
          <span>资源</span>
          <button type="button"><Table2 size={17} />数据表</button>
          <button type="button"><Files size={17} />文件库</button>
          <button type="button"><Database size={17} />知识库</button>
          <button className={activeModule === 'integrations' ? 'active' : ''} onClick={() => setActiveModule('integrations')} type="button"><Wrench size={17} />集成插件</button>
          <button className={activeModule === 'logs' ? 'active' : ''} onClick={() => setActiveModule('logs')} type="button"><Logs size={17} />运行日志</button>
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
          <button type="button"><HelpCircle size={17} />帮助中心</button>
          <Link href="/settings/models"><Settings size={17} />模型配置</Link>
        </div>
      </aside>

      {/* ── 内容区 ── */}
      {activeModule === 'workflow' && (
        <div className="canvasPane">
          {/* ReactFlow 画布 + Block面板 + 节点配置 */}
          <div style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>
            <div style={{ flex: 1 }}><WorkflowCanvas /></div>
            <div style={{ width: 280, borderLeft: '1px solid #e5e7eb', overflow: 'auto', flexShrink: 0 }}><NodePanel /></div>
          </div>
          {/* 右侧 Copilot */}
          <aside className="copilotPane">
            <CopilotPanel
              workflow={workflow}
              workflowPrompt={workflowPrompt}
              workflowError={workflowError}
              isGeneratingWorkflow={isGeneratingWorkflow}
              onGenerateWorkflow={generateWorkflow}
              onWorkflowPromptChange={setWorkflowPrompt}
            />
          </aside>
          {/* 底部终端 */}
          <TerminalPanel
            terminalTab={terminalTab}
            workflowInput={workflowInput}
            workflowRun={workflowRun}
            onTerminalTabChange={setTerminalTab}
            onWorkflowInputChange={setWorkflowInput}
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

      {activeModule === 'integrations' && <IntegrationsModule />}
      {activeModule === 'logs' && <LogsModule workflowRun={workflowRun} agentRuns={agentRuns} />}
    </main>
  )
}
