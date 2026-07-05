'use client'

import { KeyboardEvent, useState } from 'react'
import { Boxes, BrainCircuit, Cable } from 'lucide-react'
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
    <section className="modulePage integrationsPage">
      <header>
        <span>集成插件</span>
        <h1>统一管理 Skills 与 MCP 注册配置</h1>
        <p className="integrationsIntro">
          这里维护的是 Agent 运行时可动态装载的能力注册表，后续工具节点与 Agent 调用会共用这套配置。
        </p>
      </header>

      <div className="integrationTabs">
        <button className={activeTab === 'overview' ? 'active' : ''} onClick={() => setActiveTab('overview')} type="button">
          Integrations
        </button>
        <button className={activeTab === 'skills' ? 'active' : ''} onClick={() => setActiveTab('skills')} type="button">
          Skills
        </button>
        <button className={activeTab === 'mcp' ? 'active' : ''} onClick={() => setActiveTab('mcp')} type="button">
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
            <span><BrainCircuit size={18} /></span>
            <strong>Skills</strong>
            <p>管理可注入助手上下文的技能说明、提示词与行为约束。</p>
          </article>
          <article
            className="integrationOverviewCard"
            onClick={() => setActiveTab('mcp')}
            onKeyDown={(event) => activateOnKeyboard(event, () => setActiveTab('mcp'))}
            role="button"
            tabIndex={0}
          >
            <span><Cable size={18} /></span>
            <strong>MCP Servers</strong>
            <p>维护服务端连接、鉴权头与启停状态，作为 MCP tools 的承载层。</p>
          </article>
          <article
            className="integrationOverviewCard"
            onClick={() => setActiveTab('mcp')}
            onKeyDown={(event) => activateOnKeyboard(event, () => setActiveTab('mcp'))}
            role="button"
            tabIndex={0}
          >
            <span><Boxes size={18} /></span>
            <strong>MCP Tools</strong>
            <p>配置工具暴露名、输入 schema 与执行参数，供 Agent 与流程节点共享。</p>
          </article>
        </div>
      ) : null}

      {activeTab === 'skills' ? (
        <div className="integrationsSubpage">
          <div className="integrationSubpageHeader">
            <div>
              <span>Skills</span>
              <h2>独立管理助手技能</h2>
              <p>把技能文档、描述和启停状态收口到一个子页面，避免和其他集成配置混在一起。</p>
            </div>
          </div>
          <SkillManager workspaceId={workspaceId} />
        </div>
      ) : null}

      {activeTab === 'mcp' ? (
        <div className="integrationsSubpage">
          <div className="integrationSubpageHeader">
            <div>
              <span>MCP</span>
              <h2>独立管理 MCP 服务与工具</h2>
              <p>先维护 Server 连接，再配置其下属 Tools，结构更清晰，也更符合后续生产化接入方式。</p>
            </div>
          </div>
          <div className="integrationsStack">
            <McpServerManager onServersChange={setServers} workspaceId={workspaceId} />
            <McpToolManager servers={servers} workspaceId={workspaceId} />
          </div>
        </div>
      ) : null}
    </section>
  )
}
