'use client'

import Link from 'next/link'
import { useEffect, useMemo, useState } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  ArrowLeft,
  BarChart3,
  BookOpen,
  Bot,
  BriefcaseBusiness,
  Building2,
  CheckCircle2,
  GraduationCap,
  Globe2,
  Headphones,
  Loader2,
  Megaphone,
  Search,
  ShieldCheck,
  ShoppingBag,
  Plus,
  Send,
  Ban,
  RotateCcw,
  Pencil,
  Workflow,
} from 'lucide-react'
import { disableWorkspaceAgent, generateWorkspaceAgentDraft, listBuiltinSubAgents, listWorkspaceAgentBindings, listWorkspaceAgents, publishWorkspaceAgent, restoreWorkspaceAgentDraft, runWorkspaceAgent, saveWorkspaceAgentDraft, trialRunWorkspaceAgent, updateWorkspaceAgentBinding } from '@/features/agents/api/agents'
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

const builtinAgentIcons: Record<string, LucideIcon> = {
  workflow: Workflow,
  knowledge: BookOpen,
  research: Globe2,
}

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
        <nav className="agentsBreadcrumb" aria-label="面包屑导航">
          <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
          <span>/</span>
          <span className="current">智能体</span>
        </nav>

        <header className="agentsHeader">
          <div className="agentsHeaderIcon"><Bot size={20} /></div>
          <div>
            <h1>智能体</h1>
            <p>统一查看系统能力，以及后续按行业建设的场景智能体。</p>
          </div>
        </header>

        <label className="agentsSearch">
          <Search size={16} />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索系统智能体或行业场景..."
          />
        </label>

        <section className="builtinAgentsSection" aria-labelledby="builtin-agents-title">
          <div className="agentsSectionHeading">
            <div>
              <span className="agentsSectionEyebrow"><ShieldCheck size={13} /> 系统能力</span>
              <h2 id="builtin-agents-title">系统内置子智能体</h2>
              <p>由千智维护，超级智能体会根据任务需要自动委派。</p>
            </div>
            <span className="agentsSectionCount">{builtinAgents.length} 个</span>
          </div>

          {builtinLoading ? (
            <div className="agentsState"><Loader2 className="agentsSpin" size={18} /> 正在加载系统智能体...</div>
          ) : builtinError ? (
            <div className="agentsState error">{builtinError}</div>
          ) : filteredBuiltinAgents.length ? (
            <div className="builtinAgentsGrid">
              {filteredBuiltinAgents.map((agent) => {
                const AgentIcon = builtinAgentIcons[agent.iconKey] ?? Bot
                return (
                  <article className="builtinAgentCard" id={`builtin-${agent.id}`} key={agent.id}>
                    <div className="builtinAgentCardTop">
                      <span className="builtinAgentIcon"><AgentIcon size={18} /></span>
                      <span className="builtinAgentSource">系统内置</span>
                    </div>
                    <h3>{agent.displayName}</h3>
                    <p>{agent.description}</p>
                    <div className="builtinAgentMeta">
                      <span>{agent.category}</span>
                      <span>{agent.toolNames.length} 个工具</span>
                      <span>最多 {agent.maxSteps} 步</span>
                    </div>
                    <div className="builtinAgentFooter">
                      <span><CheckCircle2 size={13} /> 已加入超级智能体</span>
                      <span>按需委派</span>
                    </div>
                  </article>
                )
              })}
            </div>
          ) : (
            <div className="agentsState">没有匹配的系统内置子智能体。</div>
          )}
        </section>

        <section className="builtinAgentsSection" aria-labelledby="workspace-agents-title">
          <div className="agentsSectionHeading">
            <div>
              <span className="agentsSectionEyebrow"><Bot size={13} /> 工作区资产</span>
              <h2 id="workspace-agents-title">用户智能体</h2>
              <p>创建版本化草稿，经确认发布后再进入可运行和委派链路。</p>
            </div>
            <button className="agentPrimaryButton" onClick={() => setShowCreate((value) => !value)} type="button"><Plus size={14} /> 新建智能体</button>
          </div>

          {showCreate ? (
            <div className="agentDraftForm">
              <div className="wide agentGenerateBar">
                <textarea placeholder={generationHistory.length ? '继续补充要求，例如：保留原配置，但增加结构化输出……' : '描述你希望智能体完成的任务，超级智能体会生成受约束草稿，确认后才保存和发布。'} value={generationRequirement} onChange={(event) => setGenerationRequirement(event.target.value)} />
                <button disabled={generating || !generationRequirement.trim()} onClick={() => void generateAgentDraft()} type="button">{generating ? '生成中…' : generationHistory.length ? '按补充要求迭代' : '超级智能体生成草稿'}</button>
              </div>
              {generationHistory.length ? <div className="wide agentGenerationTrace">
                <span>已进行 {generationHistory.length} 轮生成</span>
                {generatedChanges.length ? <span>本轮变更：{generatedChanges.join('、')}</span> : <span>本轮内容无变化</span>}
                <button onClick={() => { setGenerationHistory([]); setGeneratedChanges([]) }} type="button">结束迭代</button>
              </div> : null}
              <input placeholder="智能体名称" value={draft.name} onChange={(event) => setDraft({ ...draft, name: event.target.value })} />
              <input placeholder="分类，例如：市场营销" value={draft.category} onChange={(event) => setDraft({ ...draft, category: event.target.value })} />
              <input className="wide" placeholder="一句话说明它能完成什么" value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} />
              <textarea className="wide" placeholder="智能体指令：目标、边界、执行要求和输出格式" value={draft.instructions} onChange={(event) => setDraft({ ...draft, instructions: event.target.value })} />
              <input className="wide" placeholder="工具名称，多个用逗号分隔，例如 web_search, file_read" value={draft.toolNames} onChange={(event) => setDraft({ ...draft, toolNames: event.target.value })} />
              <input className="wide" placeholder="Workflow Tool 引用，多个用逗号分隔" value={draft.workflowRefs} onChange={(event) => setDraft({ ...draft, workflowRefs: event.target.value })} />
              <label className="agentDraftNumber">最大执行步数<input min={1} max={20} type="number" value={draft.maxSteps} onChange={(event) => setDraft({ ...draft, maxSteps: Number(event.target.value) })} /></label>
              <div className="wide agentDraftActions">
                <button onClick={() => { setShowCreate(false); setDraft(emptyDraft) }} type="button">取消</button>
                <button disabled={saving || !draft.name.trim() || !draft.description.trim() || !draft.instructions.trim()} onClick={() => void createAgentDraft()} type="button">{saving ? '保存中…' : draft.id ? '更新草稿' : '保存草稿'}</button>
              </div>
            </div>
          ) : null}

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
