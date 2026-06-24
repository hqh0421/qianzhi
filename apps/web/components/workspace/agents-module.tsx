'use client'

import { FormEvent } from 'react'
import { Play } from 'lucide-react'
import type { Agent, AgentRun } from '@/lib/agents'
import { agents } from '@/lib/agents'

export function AgentsModule({
  selectedAgent, tone, goal, context, agentRuns, agentError, isRunningAgent,
  onSelectAgent, onToneChange, onGoalChange, onContextChange, onRunAgent
}: {
  selectedAgent: Agent; tone: string; goal: string; context: string; agentRuns: AgentRun[]
  agentError: string; isRunningAgent: boolean
  onSelectAgent: (a: Agent) => void; onToneChange: (t: string) => void
  onGoalChange: (g: string) => void; onContextChange: (c: string) => void
  onRunAgent: (e: FormEvent<HTMLFormElement>) => void
}) {
  const latestRun = agentRuns[0]
  return (
    <section className="modulePage">
      <header><span>智能体应用</span><h1>面向业务场景的智能助手</h1></header>
      <div className="agentModuleGrid">
        <aside>
          {agents.map((agent) => (
            <button className={agent.id === selectedAgent.id ? 'active' : ''} key={agent.id} onClick={() => onSelectAgent(agent)} type="button">
              <strong>{agent.name}</strong><small>{agent.promise}</small>
            </button>
          ))}
        </aside>
        <form onSubmit={onRunAgent}>
          <h2>{selectedAgent.name}</h2>
          <label>{selectedAgent.fields.goalLabel}<textarea onChange={(e) => onGoalChange(e.target.value)} rows={4} value={goal} placeholder={selectedAgent.fields.goalPlaceholder} /></label>
          <label>{selectedAgent.fields.contextLabel}<textarea onChange={(e) => onContextChange(e.target.value)} rows={5} value={context} placeholder={selectedAgent.fields.contextPlaceholder} /></label>
          <div className="toneOptions">
            {selectedAgent.fields.toneOptions.map((option) => (
              <button className={option === tone ? 'selected' : ''} key={option} onClick={() => onToneChange(option)} type="button">{option}</button>
            ))}
          </div>
          {agentError ? <div className="errorBox">{agentError}</div> : null}
          <button className="runButton wide" disabled={isRunningAgent} type="submit"><Play size={15} />{isRunningAgent ? '运行中' : '运行智能体'}</button>
        </form>
        <section><h2>运行结果</h2><pre>{latestRun?.output || '暂无输出。'}</pre></section>
      </div>
    </section>
  )
}
