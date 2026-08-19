import Link from 'next/link'
import type { LucideIcon } from 'lucide-react'
import { ArrowLeft, BookOpen, Bot, CheckCircle2, Globe2, Loader2, Search, ShieldCheck, Workflow } from 'lucide-react'
import type { BuiltinSubAgent } from '@/features/agents/model/agents'

const builtinAgentIcons: Record<string, LucideIcon> = {
  workflow: Workflow,
  knowledge: BookOpen,
  research: Globe2,
}

type AgentsHeaderBuiltinSectionProps = {
  builtinAgents: BuiltinSubAgent[]
  builtinError: string
  builtinLoading: boolean
  filteredBuiltinAgents: BuiltinSubAgent[]
  onSearchChange: (value: string) => void
  search: string
}

export function AgentsHeaderBuiltinSection({
  builtinAgents,
  builtinError,
  builtinLoading,
  filteredBuiltinAgents,
  onSearchChange,
  search,
}: AgentsHeaderBuiltinSectionProps) {
  return <>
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
        onChange={(event) => onSearchChange(event.target.value)}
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
  </>
}
