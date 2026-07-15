'use client'

import Link from 'next/link'
import { KeyboardEvent, useState } from 'react'
import { ArrowLeft, ArrowRight, Boxes, BrainCircuit, Cable, Wrench } from 'lucide-react'
import type { WorkspaceMcpServer } from '@/lib/agent-registry'
import { McpServerManager } from '@/components/workspace/integrations/mcp-server-manager'
import { McpToolManager } from '@/components/workspace/integrations/mcp-tool-manager'
import { SkillManager } from '@/components/workspace/integrations/skill-manager'

type IntegrationTab = 'overview' | 'skills' | 'mcp'

function activateOnKeyboard(event: KeyboardEvent<HTMLElement>, onActivate: () => void) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    onActivate()
  }
}

export function IntegrationsHub({ workspaceId = 'default' }: { workspaceId?: string }) {
  const [servers, setServers] = useState<WorkspaceMcpServer[]>([])
  const [activeTab, setActiveTab] = useState<IntegrationTab>('overview')

  return (
    <div className="integrationsRoutePage">
      <div className="integrationsShell">
        <nav className="integrationsBreadcrumb" aria-label="面包屑导航">
          <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
          <span>/</span>
          <span className="current">集成插件</span>
        </nav>

        <header className="integrationsHeader">
          <div className="integrationsHeaderIcon"><Wrench size={20} /></div>
          <div>
            <h1>集成插件</h1>
            <p>统一管理 Skills 与 MCP 注册配置</p>
          </div>
        </header>

        <div className="integrationTabs" role="tablist" aria-label="集成插件分类">
          <button aria-selected={activeTab === 'overview'} className={activeTab === 'overview' ? 'active' : ''} onClick={() => setActiveTab('overview')} role="tab" type="button">
            集成总览
          </button>
          <button aria-selected={activeTab === 'skills'} className={activeTab === 'skills' ? 'active' : ''} onClick={() => setActiveTab('skills')} role="tab" type="button">
            Skills
          </button>
          <button aria-selected={activeTab === 'mcp'} className={activeTab === 'mcp' ? 'active' : ''} onClick={() => setActiveTab('mcp')} role="tab" type="button">
            MCP
          </button>
        </div>

        {activeTab === 'overview' ? (
          <div className="integrationOverviewGrid">
            <article
              className="integrationOverviewCard"
              onClick={() => setActiveTab('skills')}
              onKeyDown={(event) => activateOnKeyboard(event, () => setActiveTab('skills'))}
              role="button"
              tabIndex={0}
            >
              <span className="integrationCardIcon"><BrainCircuit size={19} /></span>
              <div className="integrationCardCopy">
                <strong>Skills</strong>
                <p>管理可注入助手上下文的技能说明、提示词与行为约束。</p>
              </div>
              <ArrowRight className="integrationCardArrow" size={17} />
            </article>
            <article
              className="integrationOverviewCard"
              onClick={() => setActiveTab('mcp')}
              onKeyDown={(event) => activateOnKeyboard(event, () => setActiveTab('mcp'))}
              role="button"
              tabIndex={0}
            >
              <span className="integrationCardIcon"><Cable size={19} /></span>
              <div className="integrationCardCopy">
                <strong>MCP Servers</strong>
                <p>维护服务端连接、鉴权头与启停状态，作为 MCP tools 的承载层。</p>
              </div>
              <ArrowRight className="integrationCardArrow" size={17} />
            </article>
            <article
              className="integrationOverviewCard"
              onClick={() => setActiveTab('mcp')}
              onKeyDown={(event) => activateOnKeyboard(event, () => setActiveTab('mcp'))}
              role="button"
              tabIndex={0}
            >
              <span className="integrationCardIcon"><Boxes size={19} /></span>
              <div className="integrationCardCopy">
                <strong>MCP Tools</strong>
                <p>配置工具暴露名、输入 schema 与执行参数，供 Agent 与流程节点共享。</p>
              </div>
              <ArrowRight className="integrationCardArrow" size={17} />
            </article>
          </div>
        ) : null}

        {activeTab === 'skills' ? (
          <div className="integrationsSubpage">
            <div className="integrationSubpageHeader">
              <span>Skills</span>
              <h2>助手技能</h2>
              <p>集中维护技能文档、描述、来源和启停状态，供 Agent 按需发现和加载。</p>
            </div>
            <SkillManager workspaceId={workspaceId} />
          </div>
        ) : null}

        {activeTab === 'mcp' ? (
          <div className="integrationsSubpage">
            <div className="integrationSubpageHeader">
              <span>MCP</span>
              <h2>MCP 服务与工具</h2>
              <p>先维护 Server 连接，再配置其下属 Tools，让 Agent 与流程节点共享同一套能力注册。</p>
            </div>
            <div className="integrationsStack">
              <McpServerManager onServersChange={setServers} workspaceId={workspaceId} />
              <McpToolManager servers={servers} workspaceId={workspaceId} />
            </div>
          </div>
        ) : null}
      </div>
    </div>
  )
}
