'use client'

import { useEffect, useMemo, useState } from 'react'
import { BookOpen, Plug, Sparkles } from 'lucide-react'
import type { BuiltinMcpService, WorkspaceMcpServer } from '@/lib/agent-registry'
import { connectBuiltinMcpService, fetchBuiltinMcpCatalog } from '@/lib/agent-registry'
import { useToastStore } from '@/stores/toast'

function isConnected(servers: WorkspaceMcpServer[], service: BuiltinMcpService) {
  return servers.some((server) => server.id.startsWith(`${service.key}-`) || server.name === `[内置] ${service.name}`)
}

export function BuiltinMcpCatalog({
  workspaceId,
  servers,
  onConnected,
}: {
  workspaceId: string
  servers: WorkspaceMcpServer[]
  onConnected: () => void
}) {
  const addToast = useToastStore((s) => s.addToast)
  const [services, setServices] = useState<BuiltinMcpService[]>([])
  const [loading, setLoading] = useState(false)
  const [connectingKey, setConnectingKey] = useState<string | null>(null)
  const [expandedKey, setExpandedKey] = useState<string | null>(null)
  const [tokenDraft, setTokenDraft] = useState('')
  const [industryFilter, setIndustryFilter] = useState<string>('all')

  useEffect(() => {
    setLoading(true)
    fetchBuiltinMcpCatalog()
      .then((data) => setServices(data.services))
      .catch((error: unknown) => {
        const message = error instanceof Error ? error.message : '加载内置 MCP 目录失败'
        addToast('error', message)
      })
      .finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspaceId])

  const industries = useMemo(() => {
    const map = new Map<string, string>()
    for (const service of services) map.set(service.industry, service.industryLabel)
    return Array.from(map.entries())
  }, [services])

  const visible = useMemo(
    () => (industryFilter === 'all' ? services : services.filter((service) => service.industry === industryFilter)),
    [services, industryFilter],
  )

  async function handleConnect(service: BuiltinMcpService) {
    setConnectingKey(service.key)
    try {
      const result = await connectBuiltinMcpService(service.key, tokenDraft.trim())
      const agentLine = result.agent
        ? result.agent.status === 'created'
          ? `，已创建预设智能体「${result.agent.name}」`
          : `，预设智能体「${result.agent.name}」已存在`
        : ''
      addToast('success', `已接入 ${service.name}：发现 ${result.toolsDiscovered} 个工具${agentLine}`)
      setExpandedKey(null)
      setTokenDraft('')
      onConnected()
    } catch (error) {
      const message = error instanceof Error ? error.message : '接入内置 MCP 失败'
      addToast('error', message)
    } finally {
      setConnectingKey(null)
    }
  }

  function toggleExpand(service: BuiltinMcpService) {
    if (isConnected(servers, service)) return
    setExpandedKey((current) => (current === service.key ? null : service.key))
    setTokenDraft('')
  }

  return (
    <section>
      <div className="mcpSectionHead">
        <div>
          <p>行业精选</p>
          <h2>内置 MCP 服务</h2>
          <small>{services.length ? `${services.length} 个服务 · 接入只需本工作区 Token，工具自动发现` : '按行业分类的平台内置目录'}</small>
        </div>
        <div className="mcpSectionActions">
          {industries.map(([industry, label]) => (
            <button
              aria-pressed={industryFilter === industry}
              className={`mcpIndustryChip ${industryFilter === industry ? 'active' : ''}`}
              key={industry}
              onClick={() => setIndustryFilter(industry)}
              type="button"
            >
              {label}
              <small>{services.filter((service) => service.industry === industry).length}</small>
            </button>
          ))}
          {industries.length > 1 ? (
            <button
              aria-pressed={industryFilter === 'all'}
              className={`mcpIndustryChip ${industryFilter === 'all' ? 'active' : ''}`}
              onClick={() => setIndustryFilter('all')}
              type="button"
            >
              全部
              <small>{services.length}</small>
            </button>
          ) : null}
        </div>
      </div>

      {loading && services.length === 0 ? <div className="marketplaceLoading">正在加载内置目录</div> : null}
      {!loading && services.length === 0 ? (
        <div className="marketplaceEmpty"><Sparkles size={22} /><p>暂无内置 MCP 服务</p></div>
      ) : null}

      <div className="marketplaceGrid">
        {visible.map((service) => {
          const connected = isConnected(servers, service)
          const expanded = expandedKey === service.key
          return (
            <article
              className={`marketplaceCard mcpCollapsible ${expanded ? '' : 'collapsed'}`}
              key={service.key}
              onClick={() => toggleExpand(service)}
              role="button"
              style={expanded ? { gridRow: 'span 1', cursor: 'default' } : undefined}
              tabIndex={0}
            >
              <div className="marketplaceCardTop">
                <span className="marketplacePluginIcon"><Sparkles size={26} /></span>
                <div className="marketplaceCardTitle">
                  <h2>{service.name}</h2>
                  <span>{service.provider}</span>
                </div>
              </div>
              <p className="marketplaceCardDescription">{service.description}</p>
              <div className="marketplaceCardFooter">
                <div className="marketplaceCardMeta">
                  {service.presetAgent ? <span>预设智能体 · {service.presetAgent.name}</span> : <span>{service.endpoint.replace(/^https:\/\//, '').split('/')[0]}</span>}
                </div>
                <span className={`marketplaceStatus marketplaceCardState ${connected ? 'available' : 'planned'}`}>
                  {connected ? '已接入' : <><Plug size={13} />接入</>}
                </span>
              </div>

              {expanded && !connected ? (
                <div className="mcpCardExpand" onClick={(event) => event.stopPropagation()}>
                  <label>
                    Access Token
                    <input
                      onChange={(event) => setTokenDraft(event.target.value)}
                      placeholder="在服务商控制台获取；仅保存到本工作区的 MCP 配置"
                      type="password"
                      value={tokenDraft}
                    />
                  </label>
                  <div style={{ display: 'flex', gap: 8 }}>
                    <button
                      className="primaryButton"
                      disabled={connectingKey === service.key || !tokenDraft.trim()}
                      onClick={() => { void handleConnect(service) }}
                      type="button"
                    >
                      <Plug size={14} />
                      {connectingKey === service.key ? '接入中...' : '确认接入'}
                    </button>
                    {service.docsUrl ? (
                      <a className="ghostButton" href={service.docsUrl} rel="noreferrer" target="_blank" type="button">
                        <BookOpen size={14} />
                        接入文档
                      </a>
                    ) : null}
                  </div>
                </div>
              ) : null}
              {expanded && connected ? (
                <div className="mcpCardExpand" onClick={(event) => event.stopPropagation()}>
                  <small style={{ color: '#475467' }}>{service.endpoint}</small>
                  <small style={{ color: '#98a2b3' }}>已接入本工作区；工具与密钥在下方「我的 MCP 接入」中管理。</small>
                </div>
              ) : null}
            </article>
          )
        })}
      </div>
    </section>
  )
}
