import type { LucideIcon } from 'lucide-react'
import { BarChart3, BriefcaseBusiness, Building2, GraduationCap, Headphones, Megaphone, ShoppingBag } from 'lucide-react'
import type { ScenarioCategory, ScenarioIconKey } from '@/features/agents/model/agents'

const scenarioAgentIcons: Record<ScenarioIconKey, LucideIcon> = {
  education: GraduationCap,
  ecommerce: ShoppingBag,
  enterprise: BriefcaseBusiness,
  marketing: Megaphone,
  'customer-service': Headphones,
  'data-operations': BarChart3,
}

type AgentsScenarioSectionProps = {
  categories: ScenarioCategory[]
}

export function AgentsScenarioSection({ categories }: AgentsScenarioSectionProps) {
  return (
    <section className="scenarioSection" aria-labelledby="scenario-title">
      <div className="agentsSectionHeading">
        <div>
          <span className="agentsSectionEyebrow muted"><Building2 size={13} /> 场景目录</span>
          <h2 id="scenario-title">场景智能体</h2>
          <p>先建立一级行业入口；真实智能体发布后再进入对应场景，不展示模拟数据。</p>
        </div>
        <span className="agentsSectionCount">规划中</span>
      </div>

      {categories.length ? (
        <div className="scenarioGrid">
          {categories.map((category) => {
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
  )
}
