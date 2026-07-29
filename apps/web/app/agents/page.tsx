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
  Workflow,
} from 'lucide-react'
import type { BuiltinSubAgent } from '@/lib/agent-registry'
import { listBuiltinSubAgents } from '@/lib/agent-registry'
import './page.css'

type ScenarioCategory = {
  id: string
  name: string
  description: string
  examples: string[]
  icon: LucideIcon
}

const builtinAgentIcons: Record<string, LucideIcon> = {
  workflow: Workflow,
  knowledge: BookOpen,
  research: Globe2,
}

const scenarioCategories: ScenarioCategory[] = [
  {
    id: 'education',
    name: '教育',
    description: '覆盖教学设计、备课、题库、学习辅导和教务运营。',
    examples: ['课程设计', '备课助教', '学习辅导'],
    icon: GraduationCap,
  },
  {
    id: 'ecommerce',
    name: '电商',
    description: '覆盖商品运营、内容营销、客服和经营分析。',
    examples: ['商品运营', '营销内容', '售前客服'],
    icon: ShoppingBag,
  },
  {
    id: 'enterprise',
    name: '企业办公',
    description: '覆盖项目协作、会议、知识管理和行政事务。',
    examples: ['项目协作', '会议管理', '企业知识'],
    icon: BriefcaseBusiness,
  },
  {
    id: 'marketing',
    name: '市场营销',
    description: '覆盖品牌策划、活动增长、内容创作和投放复盘。',
    examples: ['品牌策划', '增长活动', '内容营销'],
    icon: Megaphone,
  },
  {
    id: 'customer-service',
    name: '客户服务',
    description: '覆盖智能接待、工单处理、客户成功和服务质检。',
    examples: ['智能接待', '工单处理', '服务质检'],
    icon: Headphones,
  },
  {
    id: 'data-operations',
    name: '数据与经营',
    description: '覆盖数据分析、经营诊断、报告生成和决策支持。',
    examples: ['数据分析', '经营诊断', '决策报告'],
    icon: BarChart3,
  },
]

export default function AgentsPage() {
  const [search, setSearch] = useState('')
  const [builtinAgents, setBuiltinAgents] = useState<BuiltinSubAgent[]>([])
  const [builtinLoading, setBuiltinLoading] = useState(true)
  const [builtinError, setBuiltinError] = useState('')

  useEffect(() => {
    let cancelled = false
    listBuiltinSubAgents()
      .then((items) => {
        if (!cancelled) setBuiltinAgents(items)
      })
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

  const keyword = search.trim().toLowerCase()
  const filteredBuiltinAgents = useMemo(() => {
    if (!keyword) return builtinAgents
    return builtinAgents.filter((agent) =>
      [agent.displayName, agent.description, agent.category, ...agent.toolNames]
        .some((value) => value.toLowerCase().includes(keyword)),
    )
  }, [builtinAgents, keyword])

  const filteredScenarioCategories = useMemo(() => {
    if (!keyword) return scenarioCategories
    return scenarioCategories.filter((category) =>
      [category.name, category.description, ...category.examples]
        .some((value) => value.toLowerCase().includes(keyword)),
    )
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
                const ScenarioIcon = category.icon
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
