'use client'

import { useEffect, useMemo, useState } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  BarChart3,
  Bot,
  BriefcaseBusiness,
  Building2,
  GraduationCap,
  Headphones,
  Megaphone,
  ShoppingBag,
  Plus,
  Send,
  Ban,
  RotateCcw,
  Pencil,
} from 'lucide-react'
import { disableWorkspaceAgent, generateWorkspaceAgentDraft, listBuiltinSubAgents, listWorkspaceAgentBindings, listWorkspaceAgents, publishWorkspaceAgent, restoreWorkspaceAgentDraft, runWorkspaceAgent, saveWorkspaceAgentDraft, trialRunWorkspaceAgent, updateWorkspaceAgentBinding } from '@/features/agents/api/agents'
import { AgentDraftForm } from '@/features/agents/components/agent-draft-form'
import { AgentsHeaderBuiltinSection } from '@/features/agents/components/agents-header-builtin-section'
import {
  appendGenerationRequirement,
  createAgentRunPayload,
  createEmptyAgentDraft,
  createGenerationDraft,
  filterBuiltinAgents,
  filterScenarioCategories,
  generatedAgentToDraft,
  getAgentRunPrompt,
  getGeneratedChangeLabels,
  normalizeAgentKeyword,
  scenarioCategories,
  serializeAgentDraft,
  workspaceAgentToDraft,
  type BuiltinSubAgent,
  type ScenarioIconKey,
  type WorkspaceAgent,
  type WorkspaceAgentBinding,
  type WorkspaceAgentRunResult,
} from '@/features/agents/model/agents'
import './page.css'

const scenarioAgentIcons: Record<ScenarioIconKey, LucideIcon> = {
  education: GraduationCap,
  ecommerce: ShoppingBag,
  enterprise: BriefcaseBusiness,
  marketing: Megaphone,
  'customer-service': Headphones,
  'data-operations': BarChart3,
}

export default function AgentsPage() {
  const [search, setSearch] = useState('')
  const [builtinAgents, setBuiltinAgents] = useState<BuiltinSubAgent[]>([])
  const [builtinLoading, setBuiltinLoading] = useState(true)
  const [builtinError, setBuiltinError] = useState('')
  const [workspaceAgents, setWorkspaceAgents] = useState<WorkspaceAgent[]>([])
  const [bindings, setBindings] = useState<WorkspaceAgentBinding[]>([])
  const [workspaceError, setWorkspaceError] = useState('')
  const [showCreate, setShowCreate] = useState(false)
  const [saving, setSaving] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [generationRequirement, setGenerationRequirement] = useState('')
  const [generationHistory, setGenerationHistory] = useState<string[]>([])
  const [generatedChanges, setGeneratedChanges] = useState<string[]>([])
  const emptyDraft = createEmptyAgentDraft()
  const [draft, setDraft] = useState(emptyDraft)
  const [runningAgent, setRunningAgent] = useState<WorkspaceAgent | null>(null)
  const [runPrompt, setRunPrompt] = useState('')
  const [runResult, setRunResult] = useState<WorkspaceAgentRunResult | null>(null)
  const [runMessages, setRunMessages] = useState<Array<{ role: 'user' | 'assistant'; content: string }>>([])
  const [runLoading, setRunLoading] = useState(false)

  const refreshWorkspaceAgents = () => listWorkspaceAgents()
    .then(setWorkspaceAgents)
    .catch((error) => setWorkspaceError(error instanceof Error ? error.message : '用户智能体加载失败'))

  useEffect(() => {
    let cancelled = false
    listBuiltinSubAgents()
      .then((items) => {
        if (!cancelled) setBuiltinAgents(items)
      })
    void refreshWorkspaceAgents()
    void listWorkspaceAgentBindings().then(setBindings).catch(() => undefined)
      .catch((error) => {
        if (!cancelled) {
          setBuiltinError(error instanceof Error ? error.message : '系统智能体加载失败')
        }
      })
      .finally(() => {
        if (!cancelled) setBuiltinLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function createAgentDraft() {
    setSaving(true)
    setWorkspaceError('')
    try {
      const created = await saveWorkspaceAgentDraft(serializeAgentDraft(draft))
      setWorkspaceAgents((items) => [created, ...items.filter((item) => item.id !== created.id)])
      setDraft(emptyDraft)
      setShowCreate(false)
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '创建智能体失败')
    } finally {
      setSaving(false)
    }
  }

  async function generateAgentDraft() {
    setGenerating(true)
    setWorkspaceError('')
    try {
      const currentDraft = createGenerationDraft(draft)
      const generated = await generateWorkspaceAgentDraft(generationRequirement, {
        currentDraft: generationHistory.length ? currentDraft : undefined,
        requirementHistory: generationHistory,
      })
      setGeneratedChanges(getGeneratedChangeLabels(currentDraft, generated))
      setGenerationHistory((items) => appendGenerationRequirement(items, generationRequirement))
      setGenerationRequirement('')
      setDraft(generatedAgentToDraft(generated))
      setShowCreate(true)
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '生成智能体草稿失败')
    } finally {
      setGenerating(false)
    }
  }

  function editAgent(agent: WorkspaceAgent) {
    setDraft(workspaceAgentToDraft(agent))
    setShowCreate(true)
  }

  async function transitionAgent(agent: WorkspaceAgent, action: 'publish' | 'disable' | 'restore') {
    try {
      const updated = action === 'publish'
        ? await publishWorkspaceAgent(agent.id)
        : action === 'disable'
          ? await disableWorkspaceAgent(agent.id)
          : await restoreWorkspaceAgentDraft(agent.id)
      setWorkspaceAgents((items) => items.map((item) => item.id === updated.id ? updated : item))
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '更新智能体状态失败')
    }
  }

  async function toggleBinding(agent: WorkspaceAgent) {
    const current = bindings.find((item) => item.agentId === agent.id)
    try {
      const updated = await updateWorkspaceAgentBinding(agent.id, !current?.enabled)
      setBindings((items) => [updated, ...items.filter((item) => item.agentId !== updated.agentId)])
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '更新超级智能体绑定失败')
    }
  }

  async function submitAgentRun(approvalKey?: string) {
    const prompt = getAgentRunPrompt(runPrompt, runMessages, approvalKey)
    if (!runningAgent || !prompt) return
    if (!approvalKey) {
      setRunMessages((items) => [...items, { role: 'user', content: prompt }])
      setRunPrompt('')
    }
    setRunLoading(true)
    setWorkspaceError('')
    try {
      const execute = runningAgent.status === 'published' ? runWorkspaceAgent : trialRunWorkspaceAgent
      const result = await execute(runningAgent.id, createAgentRunPayload(prompt, runResult, approvalKey))
      setRunResult(result)
      if (result.status !== 'approval_required') {
        setRunMessages((items) => [...items, { role: 'assistant', content: result.content || result.errors.join('\n') }])
      }
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '智能体运行失败')
    } finally {
      setRunLoading(false)
    }
  }

  const keyword = normalizeAgentKeyword(search)
  const filteredBuiltinAgents = useMemo(() => {
    return filterBuiltinAgents(builtinAgents, keyword)
  }, [builtinAgents, keyword])

  const filteredScenarioCategories = useMemo(() => {
    return filterScenarioCategories(scenarioCategories, keyword)
  }, [keyword])

  return (
    <main className="agentsPage">
      <div className="agentsShell">
        <AgentsHeaderBuiltinSection
          builtinAgents={builtinAgents}
          builtinError={builtinError}
          builtinLoading={builtinLoading}
          filteredBuiltinAgents={filteredBuiltinAgents}
          onSearchChange={setSearch}
          search={search}
        />

        <section className="builtinAgentsSection" aria-labelledby="workspace-agents-title">
          <div className="agentsSectionHeading">
            <div>
              <span className="agentsSectionEyebrow"><Bot size={13} /> 工作区资产</span>
              <h2 id="workspace-agents-title">用户智能体</h2>
              <p>创建版本化草稿，经确认发布后再进入可运行和委派链路。</p>
            </div>
            <button className="agentPrimaryButton" onClick={() => setShowCreate((value) => !value)} type="button"><Plus size={14} /> 新建智能体</button>
          </div>

          <AgentDraftForm
            draft={draft}
            generatedChanges={generatedChanges}
            generating={generating}
            generationHistory={generationHistory}
            generationRequirement={generationRequirement}
            onCancel={() => { setShowCreate(false); setDraft(emptyDraft) }}
            onDraftChange={setDraft}
            onEndIteration={() => { setGenerationHistory([]); setGeneratedChanges([]) }}
            onGenerate={() => void generateAgentDraft()}
            onGenerationRequirementChange={setGenerationRequirement}
            onSave={() => void createAgentDraft()}
            saving={saving}
            show={showCreate}
          />

          {workspaceError ? <div className="agentsState error">{workspaceError}</div> : null}
          {workspaceAgents.length ? (
            <div className="builtinAgentsGrid">
              {workspaceAgents.map((agent) => (
                <article className="builtinAgentCard" key={agent.id}>
                  <div className="builtinAgentCardTop">
                    <span className="builtinAgentIcon"><Bot size={18} /></span>
                    <span className={`workspaceAgentStatus ${agent.status}`}>{agent.status === 'published' ? '已发布' : agent.status === 'disabled' ? '已停用' : '草稿'}</span>
                  </div>
                  <h3>{agent.name}</h3>
                  <p>{agent.description}</p>
                  <div className="builtinAgentMeta"><span>{agent.category}</span><span>V{agent.schemaVersion}</span><span>修订 {agent.revision}</span></div>
                  <div className="workspaceAgentActions">
                    {agent.status !== 'disabled' ? <button onClick={() => editAgent(agent)} type="button"><Pencil size={13} /> 编辑</button> : null}
                    {agent.status === 'draft' ? <>
                      <button onClick={() => { setRunningAgent(agent); setRunResult(null); setRunMessages([]); setRunPrompt('') }} type="button"><Bot size={13} /> 试运行</button>
                      <button onClick={() => void transitionAgent(agent, 'publish')} type="button"><Send size={13} /> 发布</button>
                    </> : null}
                    {agent.status === 'published' ? <>
                      <button onClick={() => { setRunningAgent(agent); setRunResult(null); setRunMessages([]); setRunPrompt('') }} type="button"><Send size={13} /> 对话测试</button>
                      <button onClick={() => void toggleBinding(agent)} type="button">{bindings.find((item) => item.agentId === agent.id)?.enabled ? '移出超级智能体' : '加入超级智能体'}</button>
                      <button onClick={() => void transitionAgent(agent, 'disable')} type="button"><Ban size={13} /> 停用</button>
                    </> : null}
                    {agent.status === 'disabled' ? <button onClick={() => void transitionAgent(agent, 'restore')} type="button"><RotateCcw size={13} /> 恢复草稿</button> : null}
                  </div>
                </article>
              ))}
            </div>
          ) : !workspaceError ? <div className="agentsState">当前工作区还没有用户智能体。</div> : null}

          {runningAgent ? (
            <div className="workspaceAgentRunner">
              <div className="workspaceAgentRunnerHeader">
                <div><strong>{runningAgent.name}</strong><span>{runningAgent.status === 'published' ? `固定运行发布修订 ${runningAgent.revision}` : `草稿试运行 · 修订 ${runningAgent.revision} · 不会发布`}</span></div>
                <button onClick={() => setRunningAgent(null)} type="button">关闭</button>
              </div>
              <div className="workspaceAgentTranscript">
                {runMessages.length ? runMessages.map((message, index) => <div className={message.role} key={`${message.role}-${index}`}><b>{message.role === 'user' ? '你' : runningAgent.name}</b><p>{message.content}</p></div>) : <p className="empty">发送消息，直接验证这个已发布智能体的提示词和工具配置。</p>}
              </div>
              {runResult?.status === 'approval_required' ? <div className="workspaceAgentApproval">
                <span>智能体请求执行需审批的工具。</span>
                {runResult.approvalRequests.map((request, index) => <button disabled={runLoading || !request.toolCallKey} key={request.toolCallKey || index} onClick={() => void submitAgentRun(request.toolCallKey)} type="button">批准并继续</button>)}
              </div> : null}
              <div className="workspaceAgentComposer">
                <textarea disabled={runLoading || runResult?.status === 'approval_required'} value={runPrompt} onChange={(event) => setRunPrompt(event.target.value)} placeholder="输入测试消息……" />
                <button disabled={runLoading || !runPrompt.trim() || runResult?.status === 'approval_required'} onClick={() => void submitAgentRun()} type="button">{runLoading ? '运行中…' : '发送'}</button>
              </div>
            </div>
          ) : null}
        </section>

        <section className="scenarioSection" aria-labelledby="scenario-title">
          <div className="agentsSectionHeading">
            <div>
              <span className="agentsSectionEyebrow muted"><Building2 size={13} /> 场景目录</span>
              <h2 id="scenario-title">场景智能体</h2>
              <p>先建立一级行业入口；真实智能体发布后再进入对应场景，不展示模拟数据。</p>
            </div>
            <span className="agentsSectionCount">规划中</span>
          </div>

          {filteredScenarioCategories.length ? (
            <div className="scenarioGrid">
              {filteredScenarioCategories.map((category) => {
                const ScenarioIcon = scenarioAgentIcons[category.iconKey]
                return (
                  <article className="scenarioCard" key={category.id}>
                    <div className="scenarioCardTop">
                      <span className="scenarioIcon"><ScenarioIcon size={19} /></span>
                      <span className="scenarioStatus">待建设</span>
                    </div>
                    <h3>{category.name}</h3>
                    <p>{category.description}</p>
                    <div className="scenarioExamples">
                      {category.examples.map((example) => <span key={example}>{example}</span>)}
                    </div>
                    <footer>
                      <span>0 个已发布智能体</span>
                      <span>场景预留</span>
                    </footer>
                  </article>
                )
              })}
            </div>
          ) : (
            <div className="agentsState">没有匹配的行业场景。</div>
          )}
        </section>
      </div>
    </main>
  )
}
