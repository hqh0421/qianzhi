'use client'

import Link from 'next/link'
import { FormEvent, useMemo, useRef, useState } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  ArrowLeft,
  ArrowRight,
  Bot,
  BriefcaseBusiness,
  CheckCircle2,
  ClipboardList,
  Clock3,
  Gauge,
  HeartHandshake,
  Loader2,
  Megaphone,
  Play,
  Search,
  Store,
} from 'lucide-react'
import { apiPost } from '@/lib/api'
import type { Agent, AgentId, AgentRun } from '@/lib/agents'
import { agents } from '@/lib/agents'
import './page.css'

const agentIcons: Record<AgentId, LucideIcon> = {
  'xhs-copywriter': Megaphone,
  'meeting-notes': ClipboardList,
  'resume-polish': BriefcaseBusiness,
  'local-review': Store,
  'mood-companion': HeartHandshake,
}

function formatDuration(durationMs: number) {
  if (durationMs < 1000) return `${durationMs} ms`
  return `${(durationMs / 1000).toFixed(1)} 秒`
}

export default function AgentsPage() {
  const [search, setSearch] = useState('')
  const [selectedAgent, setSelectedAgent] = useState<Agent>(agents[0])
  const [goal, setGoal] = useState(agents[0].example)
  const [context, setContext] = useState('')
  const [tone, setTone] = useState(agents[0].fields.toneOptions[0])
  const [agentRuns, setAgentRuns] = useState<AgentRun[]>([])
  const [agentError, setAgentError] = useState('')
  const [isRunning, setIsRunning] = useState(false)
  const runnerRef = useRef<HTMLElement>(null)

  const filteredAgents = useMemo(() => {
    const keyword = search.trim().toLowerCase()
    if (!keyword) return agents
    return agents.filter((agent) =>
      [agent.name, agent.promise, agent.description, agent.audience, ...agent.tags]
        .some((value) => value.toLowerCase().includes(keyword)),
    )
  }, [search])

  const latestRun = agentRuns.find((run) => run.agentId === selectedAgent.id)
  const SelectedIcon = agentIcons[selectedAgent.id]

  function selectAgent(agent: Agent) {
    setSelectedAgent(agent)
    setGoal(agent.example)
    setContext('')
    setTone(agent.fields.toneOptions[0])
    setAgentError('')
    requestAnimationFrame(() => runnerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }

  async function runAgent(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!goal.trim() || isRunning) return

    setIsRunning(true)
    setAgentError('')
    try {
      const data = await apiPost<{ run?: AgentRun; error?: string }>(
        `/agents/${selectedAgent.id}/run`,
        { input: { goal: goal.trim(), context: context.trim(), tone } },
      )
      if (!data.run) throw new Error(data.error || '运行失败')
      setAgentRuns((current) => [data.run!, ...current].slice(0, 12))
    } catch (error) {
      setAgentError(error instanceof Error ? error.message : '运行失败，请稍后重试')
    } finally {
      setIsRunning(false)
    }
  }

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
            <p>选择面向具体业务场景的智能助手，填写任务后即可运行</p>
          </div>
        </header>

        <label className="agentsSearch">
          <Search size={16} />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="搜索智能体、使用场景或标签..."
          />
        </label>

        {filteredAgents.length ? (
          <section className="agentsGrid" aria-label="智能体列表">
            {filteredAgents.map((agent) => {
              const AgentIcon = agentIcons[agent.id]
              const isSelected = selectedAgent.id === agent.id
              return (
                <button
                  className={`agentsCard${isSelected ? ' selected' : ''}`}
                  key={agent.id}
                  onClick={() => selectAgent(agent)}
                  aria-pressed={isSelected}
                  type="button"
                >
                  <span className="agentsCardTop">
                    <span className="agentsCardIcon"><AgentIcon size={18} /></span>
                    <span className={`agentsPriority priority${agent.priority.slice(1)}`}>{agent.priority}</span>
                  </span>
                  <strong>{agent.name}</strong>
                  <span className="agentsCardPromise">{agent.promise}</span>
                  <span className="agentsCardTags">
                    {agent.tags.map((tag) => <span key={tag}>{tag}</span>)}
                  </span>
                  <span className="agentsCardFooter">
                    <span>{agent.audience}</span>
                    <span className="agentsCardAction">立即使用 <ArrowRight size={14} /></span>
                  </span>
                </button>
              )
            })}
          </section>
        ) : (
          <section className="agentsEmpty">
            <Search size={34} />
            <strong>没有匹配的智能体</strong>
            <p>换一个名称、场景或标签试试。</p>
          </section>
        )}

        <section className="agentsRunner" ref={runnerRef}>
          <div className="agentsRunnerHeader">
            <div className="agentsRunnerIdentity">
              <span className="agentsRunnerIcon"><SelectedIcon size={19} /></span>
              <div>
                <span>智能体工作台</span>
                <h2>{selectedAgent.name}</h2>
              </div>
            </div>
            <p>{selectedAgent.description}</p>
          </div>

          <div className="agentsRunnerGrid">
            <form className="agentsForm" onSubmit={runAgent}>
              <label>
                <span>{selectedAgent.fields.goalLabel}</span>
                <textarea
                  rows={4}
                  value={goal}
                  onChange={(event) => setGoal(event.target.value)}
                  placeholder={selectedAgent.fields.goalPlaceholder}
                />
              </label>
              <label>
                <span>{selectedAgent.fields.contextLabel}</span>
                <textarea
                  rows={5}
                  value={context}
                  onChange={(event) => setContext(event.target.value)}
                  placeholder={selectedAgent.fields.contextPlaceholder}
                />
              </label>
              <fieldset>
                <legend>输出风格</legend>
                <div className="agentsToneOptions">
                  {selectedAgent.fields.toneOptions.map((option) => (
                    <button
                      className={option === tone ? 'selected' : ''}
                      key={option}
                      onClick={() => setTone(option)}
                      type="button"
                    >
                      {option}
                    </button>
                  ))}
                </div>
              </fieldset>
              {agentError ? <div className="agentsError">{agentError}</div> : null}
              <button className="agentsRunButton" disabled={!goal.trim() || isRunning} type="submit">
                {isRunning ? <Loader2 className="agentsSpin" size={16} /> : <Play size={16} />}
                {isRunning ? '正在运行...' : '运行智能体'}
              </button>
            </form>

            <section className="agentsResult" aria-live="polite">
              <div className="agentsResultHeader">
                <div>
                  <span>运行结果</span>
                  <h3>{latestRun ? '任务已完成' : '等待运行'}</h3>
                </div>
                {latestRun ? <CheckCircle2 size={20} /> : <Gauge size={20} />}
              </div>

              {latestRun ? (
                <>
                  <div className="agentsResultMeta">
                    <span><Clock3 size={13} /> {formatDuration(latestRun.durationMs)}</span>
                    <span>{latestRun.model}</span>
                    <span>{latestRun.tokens} tokens</span>
                  </div>
                  <div className="agentsResultOutput">{latestRun.output}</div>
                </>
              ) : (
                <div className="agentsResultEmpty">
                  <Bot size={34} />
                  <p>填写左侧任务并运行后，结果会显示在这里。</p>
                </div>
              )}
            </section>
          </div>
        </section>
      </div>
    </main>
  )
}
