'use client'

import { useState } from 'react'
import { Boxes, BrainCircuit, Cable } from 'lucide-react'
import type { WorkspaceMcpServer } from '@/lib/agent-registry'
import { McpServerManager } from '@/components/workspace/integrations/mcp-server-manager'
import { McpToolManager } from '@/components/workspace/integrations/mcp-tool-manager'
import { SkillManager } from '@/components/workspace/integrations/skill-manager'

export function IntegrationsModule({ workspaceId = 'default' }: { workspaceId?: string }) {
  const [servers, setServers] = useState<WorkspaceMcpServer[]>([])

  return (
    <section className="modulePage integrationsPage">
      <header>
        <span>集成插件</span>
        <h1>统一管理 Skills 与 MCP 注册配置</h1>
        <p className="integrationsIntro">
          这里维护的是 Agent 运行时可动态装载的能力注册表，后续工具节点与 Agent 调用会共用这套配置。
        </p>
      </header>

      <div className="integrationOverviewGrid">
        <article>
          <span><BrainCircuit size={18} /></span>
          <strong>Skills</strong>
          <p>管理可注入助手上下文的技能说明、提示词与行为约束。</p>
        </article>
        <article>
          <span><Cable size={18} /></span>
          <strong>MCP Servers</strong>
          <p>维护服务端连接、鉴权头与启停状态，作为 MCP tools 的承载层。</p>
        </article>
        <article>
          <span><Boxes size={18} /></span>
          <strong>MCP Tools</strong>
          <p>配置工具暴露名、输入 schema 与执行参数，供 Agent 与流程节点共享。</p>
        </article>
      </div>

      <div className="integrationsStack">
        <SkillManager workspaceId={workspaceId} />
        <McpServerManager onServersChange={setServers} workspaceId={workspaceId} />
        <McpToolManager servers={servers} workspaceId={workspaceId} />
      </div>
    </section>
  )
}
