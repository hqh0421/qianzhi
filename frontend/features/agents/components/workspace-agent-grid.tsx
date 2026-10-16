import { Ban, Bot, Pencil, RotateCcw, Send } from 'lucide-react'
import type { WorkspaceAgent, WorkspaceAgentBinding } from '@/features/agents/model/agents'

type WorkspaceAgentGridProps = {
  agents: WorkspaceAgent[]
  bindings: WorkspaceAgentBinding[]
  error: string
  onEdit: (agent: WorkspaceAgent) => void
  onOpenRun: (agent: WorkspaceAgent) => void
  onToggleBinding: (agent: WorkspaceAgent) => void
  onTransition: (agent: WorkspaceAgent, action: 'publish' | 'disable' | 'restore') => void
}

export function WorkspaceAgentGrid({ agents, bindings, error, onEdit, onOpenRun, onToggleBinding, onTransition }: WorkspaceAgentGridProps) {
  return <>
    {error ? <div className="agentsState error">{error}</div> : null}
    {agents.length ? (
      <div className="builtinAgentsGrid workspaceAgentsGrid">
        {agents.map((agent) => (
          <article className="builtinAgentCard" key={agent.id}>
            <div className="builtinAgentCardTop">
              <span className="builtinAgentIcon"><Bot size={18} /></span>
              <span className={`workspaceAgentStatus ${agent.status}`}>{agent.status === 'published' ? '已发布' : agent.status === 'disabled' ? '已停用' : '草稿'}</span>
            </div>
            <h3>{agent.name}</h3>
            <p>{agent.description}</p>
            <div className="builtinAgentMeta"><span>{agent.category}</span><span>V{agent.schemaVersion}</span><span>修订 {agent.revision}</span></div>
            <div className="workspaceAgentActions">
              {agent.status !== 'disabled' ? <button className="ghostButton" onClick={() => onEdit(agent)} type="button"><Pencil size={13} /> 编辑</button> : null}
              {agent.status === 'draft' ? <>
                <button className="ghostButton" onClick={() => onOpenRun(agent)} type="button"><Bot size={13} /> 试运行</button>
                <button className="ghostButton" onClick={() => onTransition(agent, 'publish')} type="button"><Send size={13} /> 发布</button>
              </> : null}
              {agent.status === 'published' ? <>
                <button className="ghostButton" onClick={() => onOpenRun(agent)} type="button"><Send size={13} /> 对话测试</button>
                <button className="ghostButton" onClick={() => onToggleBinding(agent)} type="button">{bindings.find((item) => item.agentId === agent.id)?.enabled ? '移出超级智能体' : '加入超级智能体'}</button>
                <button className="ghostButton danger" onClick={() => onTransition(agent, 'disable')} type="button"><Ban size={13} /> 停用</button>
              </> : null}
              {agent.status === 'disabled' ? <button className="ghostButton" onClick={() => onTransition(agent, 'restore')} type="button"><RotateCcw size={13} /> 恢复草稿</button> : null}
            </div>
          </article>
        ))}
      </div>
    ) : !error ? <div className="agentsState">当前工作区还没有用户智能体。</div> : null}
  </>
}
