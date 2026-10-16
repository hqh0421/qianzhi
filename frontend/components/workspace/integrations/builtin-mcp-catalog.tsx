'use client'

import { useEffect, useMemo, useState } from 'react'
import { BookOpen, ChevronDown, ChevronUp, Plug, Sparkles } from 'lucide-react'
import type { BuiltinMcpService, WorkspaceMcpServer } from '@/lib/agent-registry'
import { connectBuiltinMcpService, fetchBuiltinMcpCatalog } from '@/lib/agent-registry'
import { useToastStore } from '@/stores/toast'

function isConnected(servers: WorkspaceMcpServer[], service: BuiltinMcpService) {
  return servers.some((server) => server.id.startsWith(`${service.key}-`) || server.name === `[内置] ${service.name}`)
}

function CatalogCard({
  service,
  connected,
  connecting,
  token,
  onTokenChange,
  onConnect,
}: {
  service: BuiltinMcpService
  connected: boolean
  connecting: boolean
  token: string
  onTokenChange: (value: string) => void
  onConnect: () => void
}) {
  const expanded = !connected && token !== null
  return (
    <article
      className={`marketplaceCard mcpCollapsible ${connected ? '' : 'collapsed'}`}
      onClick={() => { if (!connected) onConnect() }}
      role="button"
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
              autoFocus
              onChange={(event) => onTokenChange(event.target.value)}
              placeholder="在服务商控制台获取；仅保存到本工作区的 MCP 配置"
              type="password"
              value={token}
            />
          </label>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              className="primaryButton"
              disabled={connecting || !token.trim()}
              onClick={onConnect}
              type="button"
            >
              <Plug size={14} />
              {connecting ? '接入中...' : '确认接入'}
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
      {connected ? (
        <div onClick={(event) => event.stopPropagation()}>
          <small style={{ color: '#98a2b3' }}>{service.endpoint}</small>
        </div>
      ) : null}
    </article>
  )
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
  const [openIndustries, setOpenIndustries] = useState<string[]>([])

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
    const map = new Map<string, { label: string; services: BuiltinMcpService[]; connected: number }>()
    for (const service of services) {
      const entry = map.get(service.industry) || {
        label: service.industryLabel,
        services: [],
        connected: 0,
      }
      entry.services.push(service)
      if (isConnected(servers, service)) entry.connected += 1
      map.set(service.industry, entry)
    }
    return Array.from(map.entries())
  }, [services, servers])

  const allOpen = industries.length > 0 && openIndustries.length >= industries.length

  function toggleIndustry(industry: string) {
    setOpenIndustries((current) => (
      current.includes(industry) ? current.filter((item) => item !== industry) : [...current, industry]
    ))
  }

  function toggleAll() {
    setOpenIndustries(allOpen ? [] : industries.map(([industry]) => industry))
  }

  function startConnect(service: BuiltinMcpService) {
    setExpandedKey((current) => (current === service.key ? null : service.key))
    setTokenDraft('')
  }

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

  return (
    <section>
      <div className="mcpSectionHead">
        <div>
          <p>行业精选</p>
          <h2>内置 MCP 服务</h2>
          <small>
            {services.length
              ? `${services.length} 个服务 · 按行业折叠，点行业栏展开；接入只需本工作区 Token，工具自动发现`
              : '按行业分类的平台内置目录'}
          </small>
        </div>
        <div className="mcpSectionActions">
          {industries.length ? (
            <button className="ghostButton" onClick={toggleAll} type="button">
              {allOpen ? <><ChevronUp size={14} />全部收起</> : <><ChevronDown size={14} />全部展开</>}
            </button>
          ) : null}
        </div>
      </div>

      {loading && services.length === 0 ? <div className="marketplaceLoading">正在加载内置目录</div> : null}
      {!loading && services.length === 0 ? (
        <div className="marketplaceEmpty"><Sparkles size={22} /><p>暂无内置 MCP 服务</p></div>
      ) : null}

      {industries.map(([industry, group]) => {
        const open = openIndustries.includes(industry)
        return (
          <div className="mcpIndustrySection" key={industry}>
            <button
              aria-expanded={open}
              className="mcpIndustryHead"
              onClick={() => toggleIndustry(industry)}
              type="button"
            >
              <strong><Sparkles size={16} />{group.label}行业</strong>
              <small>{group.services.length} 个服务 · {group.connected} 已接入</small>
              <span className="mcpIndustryToggle">
                {open ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                {open ? '收起' : '展开'}
              </span>
            </button>
            {open ? (
              <div className="mcpIndustryBody marketplaceGrid">
                {group.services.map((service) => (
                  <CatalogCard
                    connected={isConnected(servers, service)}
                    connecting={connectingKey === service.key}
                    key={service.key}
                    onConnect={() => {
                      if (expandedKey === service.key && !isConnected(servers, service)) {
                        void handleConnect(service)
                      } else {
                        startConnect(service)
                      }
                    }}
                    onTokenChange={setTokenDraft}
                    service={service}
                    token={expandedKey === service.key ? tokenDraft : ''}
                  />
                ))}
              </div>
            ) : null}
          </div>
        )
      })}
    </section>
  )
}
