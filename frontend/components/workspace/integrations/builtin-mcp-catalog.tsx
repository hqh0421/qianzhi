'use client'

import { useEffect, useMemo, useState } from 'react'
import { BookOpen, Plug, Sparkles } from 'lucide-react'
import type { BuiltinMcpService, WorkspaceMcpServer } from '@/lib/agent-registry'
import { connectBuiltinMcpService, fetchBuiltinMcpCatalog } from '@/lib/agent-registry'
import { RegistrySection } from '@/components/workspace/integrations/registry-section'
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
  return (
    <article className="registryListItem">
      <div className="registryListItemHeader">
        <strong>{service.name}</strong>
        <span className={`registryStatus ${connected ? 'enabled' : 'disabled'}`}>
          {connected ? '已接入' : '未接入'}
        </span>
      </div>
      <p>{service.description}</p>
      <small>
        {service.provider} · {service.endpoint.replace(/^https:\/\//, '')}
        {service.presetAgent ? ` · 预设智能体：${service.presetAgent.name}` : ''}
      </small>
      <div className="registryListItemActions">
        {service.docsUrl ? (
          <a className="ghostButton" href={service.docsUrl} rel="noreferrer" target="_blank" type="button">
            <BookOpen size={14} />
            文档
          </a>
        ) : null}
        {connected ? null : (
          <button className="ghostButton" disabled={connecting} onClick={onConnect} type="button">
            <Plug size={14} />
            {connecting ? '接入中...' : '接入'}
          </button>
        )}
      </div>
      {!connected && token !== null ? (
        <div className="registryForm" style={{ marginTop: 8 }}>
          <label>
            Access Token
            <input
              onChange={(event) => onTokenChange(event.target.value)}
              placeholder="在服务商控制台获取，仅保存到本工作区的 MCP 配置"
              type="password"
              value={token}
            />
          </label>
          <button className="primaryButton wide" disabled={connecting || !token.trim()} onClick={onConnect} type="button">
            {connecting ? '接入中...' : `接入 ${service.provider}`}
          </button>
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

  function startConnect(service: BuiltinMcpService) {
    setExpandedKey(service.key)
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
    <RegistrySection
      count={services.length}
      description="平台内置的 MCP 服务目录，按行业分类。接入只需提供本工作区的访问 Token（只写入本工作区的 MCP 配置），工具自动发现；声明了预设智能体的服务会同时创建绑定工具的智能体。"
      onRefresh={() => { setExpandedKey(null) }}
      title="内置 MCP 服务"
    >
      <div className="registrySectionBody">
        {loading && services.length === 0 ? <div className="registryEmpty">加载中...</div> : null}
        {!loading && services.length === 0 ? <div className="registryEmpty">暂无内置 MCP 服务。</div> : null}
        {industries.length > 1 ? (
          <div aria-label="按行业筛选" className="modelTypeFilters" role="group" style={{ marginBottom: 12 }}>
            {(['all', ...industries.map(([industry]) => industry)] as string[]).map((industry) => (
              <button
                aria-pressed={industryFilter === industry}
                className={industryFilter === industry ? 'active' : ''}
                key={industry}
                onClick={() => setIndustryFilter(industry)}
                type="button"
              >
                {industry === 'all'
                  ? '全部'
                  : (industries.find(([key]) => key === industry)?.[1] ?? industry)}
                <span>{industry === 'all' ? services.length : services.filter((service) => service.industry === industry).length}</span>
              </button>
            ))}
          </div>
        ) : null}
        {industries
          .filter(([industry]) => industryFilter === 'all' || industryFilter === industry)
          .map(([industry, label]) => (
            <div key={industry} style={{ marginBottom: 16 }}>
              <div className="registryFormHeader">
                <strong>
                  <Sparkles size={14} style={{ verticalAlign: '-2px', marginRight: 4 }} />
                  {label}行业
                </strong>
              </div>
              <div className="registryList">
                {visible
                  .filter((service) => service.industry === industry)
                  .map((service) => (
                    <CatalogCard
                      connected={isConnected(servers, service)}
                      connecting={connectingKey === service.key}
                      key={service.key}
                      onConnect={() => {
                        if (expandedKey === service.key) { void handleConnect(service) } else { startConnect(service) }
                      }}
                      onTokenChange={setTokenDraft}
                      service={service}
                      token={expandedKey === service.key ? tokenDraft : ''}
                    />
                  ))}
              </div>
            </div>
          ))}
      </div>
    </RegistrySection>
  )
}
