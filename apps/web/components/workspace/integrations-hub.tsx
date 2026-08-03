'use client'

import Link from 'next/link'
import { type FormEvent, type KeyboardEvent, useEffect, useState } from 'react'
import {
  ArrowLeft,
  BookOpenText,
  BriefcaseBusiness,
  CalendarDays,
  ChevronDown,
  Clock3,
  Ellipsis,
  KeyRound,
  Mail,
  MessageCircle,
  MessagesSquare,
  PackageOpen,
  Plus,
  Search,
  ShieldCheck,
  ShoppingBag,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { WorkspaceMcpServer } from '@/lib/agent-registry'
import { McpServerManager } from '@/components/workspace/integrations/mcp-server-manager'
import { McpToolManager } from '@/components/workspace/integrations/mcp-tool-manager'
import { SkillManager } from '@/components/workspace/integrations/skill-manager'
import {
  connectWorkspaceIntegration,
  disconnectIntegrationConnection,
  getGmailMessage,
  listGmailMessages,
  installIntegration,
  listIntegrationActionBindings,
  listIntegrationConnections,
  listIntegrationCatalog,
  listIntegrationInstallations,
  listIntegrationProviderConfigs,
  saveIntegrationProviderConfig,
  setIntegrationActionBinding,
  startGmailAuthorization,
  refreshIntegrationConnection,
  uninstallIntegration,
  updateIntegrationInstallation,
  type IntegrationCatalogAvailability,
  type IntegrationCatalogItem,
  type IntegrationAuthorizationMode,
  type IntegrationInstallation,
  type IntegrationProvider,
  type IntegrationProviderConfigOverview,
  type IntegrationCatalogSource,
  type IntegrationCatalogResponse,
  type IntegrationActionBinding,
  type IntegrationActionId,
  type IntegrationConnection,
  type GmailMessageSummary,
  type GmailMessageDetail,
} from '@/lib/integrations'

type PrimaryTab = 'plugins' | 'skills' | 'authorizations' | 'custom'
type PluginView = 'marketplace' | 'mine'

const iconByKey: Record<string, LucideIcon> = {
  'book-open-text': BookOpenText,
  'calendar-days': CalendarDays,
  'mail': Mail,
  'message-circle': MessageCircle,
  'messages-square': MessagesSquare,
  'shopping-bag': ShoppingBag,
}

const sourceLabels: Record<IntegrationCatalogSource, string> = {
  official: '官方',
  verified: '已验证',
  community: '社区',
  workspace: '工作区私有',
}

const componentTypeLabels = {
  connector: 'Connector',
  mcp: 'MCP',
  skill: 'Skill',
}

const availabilityLabels: Record<IntegrationCatalogAvailability, string> = {
  available: '可安装',
  planned: '即将接入',
}

const riskLabels = {
  read: '受控读取',
  write: '受控写入',
  external: '外发需审批',
}

const installationStatusLabels = {
  configuration_required: '已安装',
  disabled: '已停用',
}

const actionsByProvider: Record<IntegrationProvider, Array<{
  id: IntegrationActionId
  label: string
  approval: boolean
}>> = {
  gmail: [
    { id: 'gmail.search_messages', label: '搜索摘要', approval: false },
    { id: 'gmail.read_message', label: '读取正文', approval: false },
    { id: 'gmail.create_draft', label: '创建草稿', approval: true },
    { id: 'gmail.send_message', label: '发送邮件', approval: true },
  ],
  feishu: [
    { id: 'feishu.send_message', label: '发送消息', approval: true },
    { id: 'feishu.bitable.list_records', label: '读取多维表格', approval: false },
    { id: 'feishu.bitable.create_record', label: '新增表格记录', approval: true },
    { id: 'feishu.bitable.update_record', label: '更新表格记录', approval: true },
    { id: 'feishu.docs.read', label: '读取文档', approval: false },
  ],
  dingtalk: [
    { id: 'dingtalk.send_group_message', label: '机器人群消息', approval: true },
    { id: 'dingtalk.create_todo', label: '创建待办', approval: true },
  ],
}

const providerNames: Record<IntegrationProvider, string> = {
  gmail: 'Gmail',
  feishu: '飞书',
  dingtalk: '钉钉',
}

export function IntegrationsHub({ workspaceId = 'default' }: { workspaceId?: string }) {
  const [servers, setServers] = useState<WorkspaceMcpServer[]>([])
  const [primaryTab, setPrimaryTab] = useState<PrimaryTab>('plugins')
  const [pluginView, setPluginView] = useState<PluginView>('marketplace')
  const [catalog, setCatalog] = useState<IntegrationCatalogResponse | null>(null)
  const [catalogError, setCatalogError] = useState('')
  const [installations, setInstallations] = useState<IntegrationInstallation[]>([])
  const [installationsError, setInstallationsError] = useState('')
  const [providerConfigs, setProviderConfigs] = useState<IntegrationProviderConfigOverview[]>([])
  const [connections, setConnections] = useState<IntegrationConnection[]>([])
  const [actionBindings, setActionBindings] = useState<IntegrationActionBinding[]>([])
  const [providerConfigsError, setProviderConfigsError] = useState('')
  const [loadingCatalog, setLoadingCatalog] = useState(true)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [source, setSource] = useState<IntegrationCatalogSource | ''>('')
  const [selectedPlugin, setSelectedPlugin] = useState<IntegrationCatalogItem | null>(null)
  const [catalogReload, setCatalogReload] = useState(0)
  const [changingInstallationId, setChangingInstallationId] = useState('')
  const [configuringProvider, setConfiguringProvider] = useState<IntegrationProvider | null>(null)
  const [providerForm, setProviderForm] = useState({ clientId: '', clientSecret: '', authorizationMode: 'workspace_app' as IntegrationAuthorizationMode })
  const [savingProvider, setSavingProvider] = useState(false)
  const [startingGmailAuthorization, setStartingGmailAuthorization] = useState(false)
  const [connectingProvider, setConnectingProvider] = useState<IntegrationProvider | ''>('')
  const [changingConnectionId, setChangingConnectionId] = useState('')
  const [connectionFeedback, setConnectionFeedback] = useState<Record<string, string>>({})
  const [mailboxConnectionId, setMailboxConnectionId] = useState('')
  const [mailboxQuery, setMailboxQuery] = useState('')
  const [mailboxMessages, setMailboxMessages] = useState<GmailMessageSummary[]>([])
  const [mailboxMessageDetail, setMailboxMessageDetail] = useState<GmailMessageDetail | null>(null)
  const [loadingMailboxMessage, setLoadingMailboxMessage] = useState(false)
  const [loadingMailbox, setLoadingMailbox] = useState(false)
  const [mailboxError, setMailboxError] = useState('')
  const [oauthFeedback, setOauthFeedback] = useState('')

  useEffect(() => {
    let active = true
    setLoadingCatalog(true)
    setCatalogError('')
    setInstallationsError('')
    setProviderConfigsError('')
    Promise.all([
      listIntegrationCatalog({
        query,
        category,
        source: source || undefined,
      }),
      listIntegrationInstallations(),
      listIntegrationProviderConfigs(),
      listIntegrationConnections(),
      listIntegrationActionBindings(),
    ])
      .then(([catalogResponse, installationResponse, providerConfigResponse, connectionResponse, bindingResponse]) => {
        if (active) {
          setCatalog(catalogResponse)
          setInstallations(installationResponse)
          setProviderConfigs(providerConfigResponse)
          setConnections(connectionResponse)
          setActionBindings(bindingResponse)
        }
      })
      .catch((error: unknown) => {
        if (active) {
          const message = error instanceof Error ? error.message : '无法加载插件目录'
          setCatalogError(message)
          setInstallationsError(message)
          setProviderConfigsError(message)
        }
      })
      .finally(() => {
        if (active) setLoadingCatalog(false)
      })

    return () => { active = false }
  }, [category, catalogReload, query, source, workspaceId])

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    if (params.get('oauth') !== 'gmail') return
    setPrimaryTab('authorizations')
    const result = params.get('oauthResult')
    setOauthFeedback(
      result === 'connected' ? 'Gmail 已连接。' : result === 'denied' ? '已取消 Gmail 授权。' : result === 'failed' ? 'Gmail 授权失败，请重新发起连接。' : '',
    )
    window.history.replaceState({}, '', window.location.pathname)
  }, [])

  function openMarketplace() {
    setPrimaryTab('plugins')
    setPluginView('marketplace')
  }

  const installationByPlugin = new Map(installations.map((installation) => [installation.pluginId, installation]))
  const providerConfigByProvider = new Map(providerConfigs.map((config) => [config.provider, config]))
  const gmailConnections = connections.filter((connection) => connection.provider === 'gmail' && connection.status === 'active')
  const bindingByConnectionAction = new Map(
    actionBindings.map((binding) => [`${binding.connectionId}:${binding.actionId}`, binding]),
  )

  async function handleInstall(plugin: IntegrationCatalogItem) {
    if (changingInstallationId || !['gmail', 'feishu', 'dingtalk'].includes(plugin.id)) return
    setChangingInstallationId(plugin.id)
    setInstallationsError('')
    try {
      const installation = await installIntegration(plugin.id as IntegrationInstallation['pluginId'])
      setInstallations((current) => {
        const existingIndex = current.findIndex((item) => item.id === installation.id)
        if (existingIndex === -1) return [installation, ...current]
        return current.map((item) => item.id === installation.id ? installation : item)
      })
      setSelectedPlugin(null)
      setPluginView('mine')
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '安装插件失败')
    } finally {
      setChangingInstallationId('')
    }
  }

  async function handleInstallationEnabled(installation: IntegrationInstallation, enabled: boolean) {
    if (changingInstallationId) return
    setChangingInstallationId(installation.id)
    setInstallationsError('')
    try {
      const updated = await updateIntegrationInstallation(installation.id, enabled)
      setInstallations((current) => current.map((item) => item.id === updated.id ? updated : item))
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '更新插件状态失败')
    } finally {
      setChangingInstallationId('')
    }
  }

  async function handleUninstall(installation: IntegrationInstallation) {
    if (changingInstallationId || !window.confirm(`确定卸载 ${installation.pluginId} 插件吗？`)) return
    setChangingInstallationId(installation.id)
    setInstallationsError('')
    try {
      await uninstallIntegration(installation.id)
      setInstallations((current) => current.filter((item) => item.id !== installation.id))
      setSelectedPlugin(null)
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '卸载插件失败')
    } finally {
      setChangingInstallationId('')
    }
  }

  function openProviderConfig(provider: IntegrationProvider) {
    const config = providerConfigByProvider.get(provider)
    setProviderConfigsError('')
    setConfiguringProvider(provider)
    setProviderForm({
      clientId: '',
      clientSecret: '',
      authorizationMode: config?.authorizationMode || (provider === 'gmail' ? 'user_oauth' : 'workspace_app'),
    })
  }

  async function handleProviderConfigSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!configuringProvider || savingProvider) return
    setSavingProvider(true)
    setProviderConfigsError('')
    try {
      const saved = await saveIntegrationProviderConfig(configuringProvider, {
        clientId: providerForm.clientId,
        ...(providerForm.clientSecret ? { clientSecret: providerForm.clientSecret } : {}),
        authorizationMode: providerForm.authorizationMode,
        enabled: true,
      })
      setProviderConfigs((current) => current.map((item) => item.provider === saved.provider ? saved : item))
      setConfiguringProvider(null)
      setProviderForm({ clientId: '', clientSecret: '', authorizationMode: 'workspace_app' })
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '保存应用配置失败')
    } finally {
      setSavingProvider(false)
    }
  }

  async function handleGmailAuthorization() {
    if (startingGmailAuthorization) return
    setStartingGmailAuthorization(true)
    setProviderConfigsError('')
    try {
      const { authorizationUrl } = await startGmailAuthorization()
      window.location.assign(authorizationUrl)
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '无法发起 Gmail 授权')
      setStartingGmailAuthorization(false)
    }
  }

  async function handleActionBinding(connection: IntegrationConnection, actionId: IntegrationActionId) {
    if (changingConnectionId) return
    setChangingConnectionId(connection.id)
    setProviderConfigsError('')
    setConnectionFeedback((current) => ({ ...current, [connection.id]: '' }))
    try {
      const current = bindingByConnectionAction.get(`${connection.id}:${actionId}`)
      const binding = await setIntegrationActionBinding(connection.id, actionId, !current?.enabled)
      setActionBindings((items) => {
        const index = items.findIndex((item) => item.id === binding.id)
        return index < 0 ? [...items, binding] : items.map((item) => item.id === binding.id ? binding : item)
      })
      setConnectionFeedback((current) => ({
        ...current,
        [connection.id]: binding.enabled ? '动作已启用' : '动作已停用',
      }))
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '更新集成动作失败')
    } finally {
      setChangingConnectionId('')
    }
  }

  async function handleWorkspaceConnection(provider: Exclude<IntegrationProvider, 'gmail'>) {
    if (connectingProvider) return
    setConnectingProvider(provider)
    setProviderConfigsError('')
    try {
      const connection = await connectWorkspaceIntegration(provider)
      setConnections((current) => {
        const index = current.findIndex((item) => item.id === connection.id)
        return index < 0
          ? [connection, ...current]
          : current.map((item) => item.id === connection.id ? connection : item)
      })
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : `无法连接${providerNames[provider]}`)
    } finally {
      setConnectingProvider('')
    }
  }

  async function handleConnectionRefresh(connection: IntegrationConnection) {
    if (changingConnectionId) return
    setChangingConnectionId(connection.id)
    setProviderConfigsError('')
    setConnectionFeedback((current) => ({ ...current, [connection.id]: '' }))
    try {
      const refreshed = await refreshIntegrationConnection(connection.id)
      setConnections((current) => current.map((item) => item.id === refreshed.id ? refreshed : item))
      setConnectionFeedback((current) => ({
        ...current,
        [connection.id]: refreshed.status === 'active' ? '验证成功' : '验证完成，需要重新连接',
      }))
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '集成连接刷新失败')
    } finally {
      setChangingConnectionId('')
    }
  }

  async function handleConnectionDisconnect(connection: IntegrationConnection) {
    if (changingConnectionId || !window.confirm(`确定断开 ${connection.displayName} 吗？`)) return
    setChangingConnectionId(connection.id)
    setProviderConfigsError('')
    try {
      await disconnectIntegrationConnection(connection.id)
      setConnections((current) => current.filter((item) => item.id !== connection.id))
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '集成连接断开失败')
    } finally {
      setChangingConnectionId('')
    }
  }

  async function loadMailbox(connectionId: string, query = mailboxQuery) {
    if (loadingMailbox) return
    setMailboxConnectionId(connectionId)
    setMailboxMessageDetail(null)
    setLoadingMailbox(true)
    setMailboxError('')
    try {
      const response = await listGmailMessages(connectionId, { query, maxResults: 10 })
      setMailboxMessages(response.messages)
    } catch (error) {
      setMailboxMessages([])
      setMailboxError(error instanceof Error ? error.message : '无法读取 Gmail 邮件')
    } finally {
      setLoadingMailbox(false)
    }
  }

  async function loadMailboxMessage(messageId: string) {
    if (!mailboxConnectionId || loadingMailboxMessage) return
    setLoadingMailboxMessage(true)
    setMailboxError('')
    try {
      setMailboxMessageDetail(await getGmailMessage(mailboxConnectionId, messageId))
    } catch (error) {
      setMailboxError(error instanceof Error ? error.message : '无法读取 Gmail 邮件正文')
    } finally {
      setLoadingMailboxMessage(false)
    }
  }

  function handleMailboxSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (mailboxConnectionId) void loadMailbox(mailboxConnectionId)
  }

  function openPluginFromKeyboard(event: KeyboardEvent<HTMLElement>, plugin: IntegrationCatalogItem) {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      setSelectedPlugin(plugin)
    }
  }

  return (
    <div className="integrationsRoutePage">
      <div className="integrationsShell">
        <nav className="integrationsBreadcrumb" aria-label="面包屑导航">
          <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
          <span>/</span>
          <span className="current">集成中心</span>
        </nav>

        <header className="marketplaceHeader">
          <div className="marketplacePrimaryTabs" role="tablist" aria-label="集成中心分类">
            <button aria-selected={primaryTab === 'plugins'} className={primaryTab === 'plugins' ? 'active' : ''} onClick={() => setPrimaryTab('plugins')} role="tab" type="button">
              插件
            </button>
            <button aria-selected={primaryTab === 'skills'} className={primaryTab === 'skills' ? 'active' : ''} onClick={() => setPrimaryTab('skills')} role="tab" type="button">
              技能
            </button>
            <button aria-selected={primaryTab === 'authorizations'} className={primaryTab === 'authorizations' ? 'active' : ''} onClick={() => setPrimaryTab('authorizations')} role="tab" type="button">
              应用授权
            </button>
            <button aria-selected={primaryTab === 'custom'} className={primaryTab === 'custom' ? 'active' : ''} onClick={() => setPrimaryTab('custom')} role="tab" type="button">
              自定义集成
            </button>
          </div>
          <div className="marketplaceHeaderActions">
            {primaryTab === 'plugins' ? (
              <label className="marketplaceSearch">
                <Search size={19} />
                <input aria-label="搜索插件" onChange={(event) => setQuery(event.target.value)} placeholder="搜索插件" value={query} />
              </label>
            ) : null}
            {primaryTab === 'plugins' ? (
              <button className="marketplaceAddButton" onClick={openMarketplace} type="button">
                <Plus size={19} /> 添加插件
              </button>
            ) : null}
          </div>
        </header>

        {primaryTab === 'plugins' ? (
          <section className="marketplaceSection">
            <div className="marketplaceSubnav">
              <div className="marketplaceViewTabs" role="tablist" aria-label="插件视图">
                <button aria-selected={pluginView === 'marketplace'} className={pluginView === 'marketplace' ? 'active' : ''} onClick={() => setPluginView('marketplace')} role="tab" type="button">市场</button>
                <button aria-selected={pluginView === 'mine'} className={pluginView === 'mine' ? 'active' : ''} onClick={() => { setQuery(''); setCategory(''); setSource(''); setPluginView('mine') }} role="tab" type="button">我的</button>
              </div>
              {pluginView === 'marketplace' ? (
                <div className="marketplaceFilters">
                  <label>
                    <span className="srOnly">分类</span>
                    <select aria-label="按分类筛选" onChange={(event) => setCategory(event.target.value)} value={category}>
                      <option value="">全部分类</option>
                      {catalog?.categories.map((item) => <option key={item} value={item}>{item}</option>)}
                    </select>
                    <ChevronDown aria-hidden size={14} />
                  </label>
                  <label>
                    <span className="srOnly">来源</span>
                    <select aria-label="按来源筛选" onChange={(event) => setSource(event.target.value as IntegrationCatalogSource | '')} value={source}>
                      <option value="">全部来源</option>
                      {catalog?.sources.map((item) => <option key={item} value={item}>{sourceLabels[item]}</option>)}
                    </select>
                    <ChevronDown aria-hidden size={14} />
                  </label>
                </div>
              ) : null}
            </div>

            {pluginView === 'marketplace' ? (
              <>
                <div className="marketplaceTitleRow">
                  <div>
                    <p>精选</p>
                    <h1>{catalog ? `${catalog.totalCount} 个插件` : '插件市场'}</h1>
                  </div>
                </div>
                {catalogError ? (
                  <div className="marketplaceFeedback" role="alert">
                    <p>{catalogError}</p>
                    <button onClick={() => setCatalogReload((value) => value + 1)} type="button">重试</button>
                  </div>
                ) : null}
                {loadingCatalog ? <div className="marketplaceLoading">正在加载插件目录</div> : null}
                {!loadingCatalog && !catalogError && catalog?.items.length === 0 ? (
                  <div className="marketplaceEmpty"><Search size={22} /><p>没有找到匹配的插件</p></div>
                ) : null}
                {!loadingCatalog && !catalogError && catalog?.items.length ? (
                  <div className="marketplaceGrid">
                    {catalog.items.map((plugin) => {
                      const Icon = iconByKey[plugin.iconKey] || BriefcaseBusiness
                      const installation = installationByPlugin.get(plugin.id as IntegrationInstallation['pluginId'])
                      return (
                        <article className="marketplaceCard" key={plugin.id} onClick={() => setSelectedPlugin(plugin)} onKeyDown={(event) => openPluginFromKeyboard(event, plugin)} role="button" tabIndex={0}>
                          <div className="marketplaceCardTop">
                            <span className={`marketplacePluginIcon icon-${plugin.id}`}><Icon size={26} /></span>
                            <div className="marketplaceCardTitle">
                              <h2>{plugin.name}</h2>
                              <p>{sourceLabels[plugin.source]} · {plugin.publisher}</p>
                            </div>
                            <button aria-label={installation ? `查看 ${plugin.name} 已安装状态` : `查看 ${plugin.name} 详情`} className={`marketplaceCardAction ${installation ? 'installed' : ''}`} onClick={(event) => { event.stopPropagation(); setSelectedPlugin(plugin) }} title={installation ? '已安装' : '查看详情'} type="button">
                              {installation ? <ShieldCheck size={19} /> : <Ellipsis size={20} />}
                            </button>
                          </div>
                          <p className="marketplaceCardDescription">{plugin.description}</p>
                          <div className="marketplaceCardMeta">
                            <span>{plugin.category}</span>
                            <span>{plugin.actionCount} 个动作</span>
                            <span className={`marketplaceStatus ${installation?.status || (plugin.availability === 'available' ? 'available' : 'planned')}`}>
                              {installation ? (installation.status === 'disabled' ? <Clock3 size={13} /> : <ShieldCheck size={13} />) : plugin.availability === 'available' ? <Plus size={13} /> : <Clock3 size={13} />}
                              {installation ? installationStatusLabels[installation.status] : availabilityLabels[plugin.availability]}
                            </span>
                          </div>
                        </article>
                      )
                    })}
                  </div>
                ) : null}
              </>
            ) : (
              <div className="marketplaceMine">
                {installationsError ? <div className="marketplaceInlineError" role="alert">{installationsError}</div> : null}
                {installations.length === 0 ? (
                  <div className="marketplaceEmpty marketplaceMineEmpty">
                    <PackageOpen size={26} />
                    <h1>暂无已安装插件</h1>
                    <p>这里仅管理已安装插件的版本、启用状态和卸载；账号连接与动作权限请前往“应用授权”。</p>
                    <button className="marketplaceTextButton" onClick={() => setPluginView('marketplace')} type="button">浏览市场</button>
                  </div>
                ) : (
                  <div className="marketplaceInstallationList">
                    {installations.map((installation) => {
                      const plugin = catalog?.items.find((item) => item.id === installation.pluginId)
                      if (!plugin) return null
                      const Icon = iconByKey[plugin.iconKey] || BriefcaseBusiness
                      const pending = changingInstallationId === installation.id
                      return (
                        <article className="marketplaceInstallation" key={installation.id}>
                          <span className={`marketplacePluginIcon icon-${plugin.id}`}><Icon size={24} /></span>
                          <div className="marketplaceInstallationCopy">
                            <h2>{plugin.name}</h2>
                            <p>{installation.enabled ? `v${installation.version} · 官方插件已安装` : `v${installation.version} · 插件已停用`}</p>
                          </div>
                          <span className={`marketplaceStatus ${installation.status}`}>{installationStatusLabels[installation.status]}</span>
                            <div className="marketplaceInstallationActions">
                              <button className="ghostButton" disabled={pending} onClick={() => handleInstallationEnabled(installation, !installation.enabled)} type="button">
                                {installation.enabled ? '停用' : '启用'}
                              </button>
                              <button className="ghostButton" disabled={pending} onClick={() => setPrimaryTab('authorizations')} type="button">
                                管理授权
                              </button>
                              <button className="ghostButton danger" disabled={pending} onClick={() => handleUninstall(installation)} type="button">卸载</button>
                            </div>
                        </article>
                      )
                    })}
                  </div>
                )}
              </div>
            )}
          </section>
        ) : null}

        {primaryTab === 'skills' ? (
          <div className="integrationsSubpage">
            <div className="integrationSubpageHeader">
              <span>技能</span>
              <h2>助手技能</h2>
              <p>集中维护技能文档、描述、来源和启停状态，供 Agent 按需发现和加载。</p>
            </div>
            <SkillManager workspaceId={workspaceId} />
          </div>
        ) : null}

        {primaryTab === 'custom' ? (
          <div className="integrationsSubpage">
            <div className="integrationSubpageHeader">
              <span>自定义集成</span>
              <h2>MCP 服务与工具</h2>
              <p>用于接入内部 API、私有服务或市场之外的 MCP 能力。官方 Gmail、飞书和钉钉请在“应用授权”中管理。</p>
            </div>
            <div className="integrationsStack marketplaceCustomStack">
              <McpServerManager onServersChange={setServers} workspaceId={workspaceId} />
              <McpToolManager servers={servers} workspaceId={workspaceId} />
            </div>
          </div>
        ) : null}

        {primaryTab === 'authorizations' ? (
          <section className="marketplaceAuthorization">
            <div className="marketplaceAuthorizationHeader">
              <div>
                <span className="marketplaceAuthorizationIcon"><KeyRound size={22} /></span>
                <h1>应用授权</h1>
                <p>连接个人 Gmail 或工作区飞书、钉钉企业应用，再按连接启用 Agent 可见动作。</p>
              </div>
              <span><ShieldCheck size={15} /> Secret 仅在服务端加密保存</span>
            </div>
            {providerConfigsError ? <div className="marketplaceInlineError" role="alert">{providerConfigsError}</div> : null}
            {oauthFeedback ? <div className="marketplaceOauthFeedback" role="status">{oauthFeedback}</div> : null}
            {installations.length === 0 ? (
              <div className="marketplaceAuthorizationEmpty">
                <PackageOpen size={26} />
                <h1>暂无待配置应用</h1>
                <p>先在插件市场安装 Gmail、飞书或钉钉，再配置对应的厂商应用。</p>
                <button className="marketplaceTextButton" onClick={openMarketplace} type="button">浏览插件市场</button>
              </div>
            ) : (
              <div className="marketplaceAuthorizationList">
                {installations.map((installation) => {
                  const plugin = catalog?.items.find((item) => item.id === installation.pluginId)
                  if (!plugin) return null
                  const provider = installation.pluginId as IntegrationProvider
                  const config = providerConfigByProvider.get(provider)
                  const isGmail = provider === 'gmail'
                  const providerConnections = connections.filter((connection) => connection.provider === provider)
                  const connectedCount = providerConnections.filter((connection) => connection.status === 'active').length
                  const Icon = iconByKey[plugin.iconKey] || BriefcaseBusiness
                  return (
                    <article className="marketplaceAuthorizationItem" key={provider}>
                      <span className={`marketplacePluginIcon icon-${plugin.id}`}><Icon size={24} /></span>
                      <div>
                        <h2>{plugin.name}</h2>
                        <p>{config?.configured ? (connectedCount ? `已连接 ${connectedCount} 个${isGmail ? '个人账号' : '工作区应用'}` : '应用已配置，等待建立连接') : '需要由工作区管理员配置厂商应用'}</p>
                      </div>
                      <span className={`marketplaceStatus ${config?.configured ? 'configuration_required' : 'disabled'}`}>
                        {connectedCount ? '已连接' : config?.configured ? '等待连接' : '未配置'}
                      </span>
                      {isGmail && config?.configured ? <button className="ghostButton" disabled={startingGmailAuthorization} onClick={handleGmailAuthorization} type="button">{startingGmailAuthorization ? '正在跳转' : gmailConnections.length ? '添加账号' : '连接 Gmail'}</button> : null}
                      {!isGmail && config?.configured && !connectedCount ? (
                        <button className="ghostButton" disabled={Boolean(connectingProvider)} onClick={() => void handleWorkspaceConnection(provider as Exclude<IntegrationProvider, 'gmail'>)} type="button">
                          {connectingProvider === provider ? '正在验证' : '连接工作区'}
                        </button>
                      ) : null}
                      <button className="ghostButton" onClick={() => openProviderConfig(provider)} type="button">配置应用</button>
                    </article>
                  )
                })}
              </div>
            )}
            {connections.length ? (
              <div className="marketplaceConnectionList">
                {connections.map((connection) => {
                  const pending = changingConnectionId === connection.id
                  const reauthRequired = connection.status === 'reauth_required'
                  return (
                    <div className="marketplaceConnectionRow" key={connection.id}>
                      <div className="marketplaceConnectionIdentity">
                        <strong>{connection.displayName}</strong>
                        <span>{reauthRequired ? '需要重新验证' : `${providerNames[connection.provider]} · ${connection.authMode === 'user_oauth' ? '个人连接' : '工作区共享连接'}`}</span>
                        {connectionFeedback[connection.id] ? <span className="marketplaceConnectionFeedback" role="status">{connectionFeedback[connection.id]}</span> : null}
                      </div>
                      <span className={`marketplaceStatus ${reauthRequired ? 'disabled' : 'configuration_required'}`}>{reauthRequired ? '需重连' : '已连接'}</span>
                      <div className="marketplaceConnectionActions" aria-label={`${connection.displayName} 可用动作`}>
                        {actionsByProvider[connection.provider].map((action) => {
                          const binding = bindingByConnectionAction.get(`${connection.id}:${action.id}`)
                          return (
                            <label className="marketplaceActionToggle" key={action.id}>
                              <input
                                aria-label={`${action.label} ${connection.displayName}`}
                                checked={Boolean(binding?.enabled)}
                                disabled={pending || reauthRequired}
                                onChange={() => void handleActionBinding(connection, action.id)}
                                type="checkbox"
                              />
                              <span>{action.label}{action.approval ? <small>每次审批</small> : null}</span>
                            </label>
                          )
                        })}
                      </div>
                      <div className="marketplaceConnectionCommands">
                        {connection.provider === 'gmail' ? <button className="ghostButton" disabled={pending || reauthRequired} onClick={() => void loadMailbox(connection.id)} type="button">查看邮件</button> : null}
                        <button className="ghostButton" disabled={pending} onClick={() => void handleConnectionRefresh(connection)} type="button">{pending ? '验证中…' : '验证'}</button>
                        <button className="ghostButton danger" disabled={pending} onClick={() => void handleConnectionDisconnect(connection)} type="button">断开</button>
                      </div>
                    </div>
                  )
                })}
              </div>
            ) : null}
            {mailboxConnectionId ? (
              <section className="marketplaceMailbox" aria-label="Gmail 邮件预览">
                <form className="marketplaceMailboxHeader" onSubmit={handleMailboxSearch}>
                  <div>
                    <p>Gmail</p>
                    <h2>最近邮件</h2>
                  </div>
                  <label className="marketplaceMailboxSearch">
                    <Search size={15} />
                    <input aria-label="搜索 Gmail 邮件" onChange={(event) => setMailboxQuery(event.target.value)} placeholder="搜索邮件" value={mailboxQuery} />
                  </label>
                  <button className="ghostButton" disabled={loadingMailbox} type="submit">查询</button>
                  <button aria-label="关闭邮件预览" className="marketplaceCardAction" onClick={() => { setMailboxConnectionId(''); setMailboxMessages([]); setMailboxMessageDetail(null); setMailboxError('') }} title="关闭" type="button"><X size={18} /></button>
                </form>
                {mailboxError ? <div className="marketplaceInlineError" role="alert">{mailboxError}</div> : null}
                {loadingMailbox ? <div className="marketplaceMailboxEmpty">正在读取邮件</div> : null}
                {!loadingMailbox && !mailboxError && mailboxMessages.length === 0 ? <div className="marketplaceMailboxEmpty">没有匹配的邮件</div> : null}
                {!loadingMailbox && mailboxMessages.length ? (
                  <div className="marketplaceMailboxMessages">
                    {mailboxMessages.map((message) => (
                      <button className="marketplaceMailboxMessage" key={message.id} onClick={() => void loadMailboxMessage(message.id)} type="button">
                        <div><strong>{message.subject || '无主题'}</strong><span>{message.from || '未知发件人'}</span></div>
                        <time>{message.date}</time>
                        <p>{message.snippet}</p>
                      </button>
                    ))}
                  </div>
                ) : null}
                {loadingMailboxMessage ? <div className="marketplaceMailboxEmpty">正在读取邮件正文</div> : null}
                {mailboxMessageDetail ? (
                  <article className="marketplaceMailboxDetail">
                    <div><strong>{mailboxMessageDetail.subject || '无主题'}</strong><span>{mailboxMessageDetail.from || '未知发件人'} · {mailboxMessageDetail.date}</span></div>
                    <pre>{mailboxMessageDetail.bodyText || '这封邮件没有可展示的纯文本正文。'}</pre>
                    {mailboxMessageDetail.bodyTruncated ? <p>正文过长，仅展示前 20,000 个字符。</p> : null}
                  </article>
                ) : null}
              </section>
            ) : null}
            {configuringProvider ? (
              <form className="marketplaceProviderForm" onSubmit={handleProviderConfigSave}>
                <div className="marketplaceProviderFormHeader">
                  <div>
                    <p>厂商应用</p>
                    <h2>{providerConfigByProvider.get(configuringProvider)?.name || configuringProvider}</h2>
                  </div>
                  <button className="marketplaceCardAction" onClick={() => setConfiguringProvider(null)} title="关闭" type="button"><X size={19} /></button>
                </div>
                <label>
                  <span>{configuringProvider === 'feishu' ? 'App ID' : configuringProvider === 'dingtalk' ? 'AppKey' : 'OAuth Client ID'}</span>
                  <input autoComplete="off" onChange={(event) => setProviderForm((current) => ({ ...current, clientId: event.target.value }))} placeholder={providerConfigByProvider.get(configuringProvider)?.configured ? '留空则保留当前 ID' : ''} required={!providerConfigByProvider.get(configuringProvider)?.configured} value={providerForm.clientId} />
                </label>
                <label>
                  <span>{configuringProvider === 'feishu' ? 'App Secret' : configuringProvider === 'dingtalk' ? 'AppSecret' : 'OAuth Client Secret'}</span>
                  <input autoComplete="new-password" onChange={(event) => setProviderForm((current) => ({ ...current, clientSecret: event.target.value }))} placeholder={providerConfigByProvider.get(configuringProvider)?.configured ? '留空则保留当前 Secret' : ''} required={!providerConfigByProvider.get(configuringProvider)?.configured} type="password" value={providerForm.clientSecret} />
                </label>
                <label>
                  <span>授权模式</span>
                  <select disabled value={providerForm.authorizationMode}>
                    <option value={configuringProvider === 'gmail' ? 'user_oauth' : 'workspace_app'}>{configuringProvider === 'gmail' ? '个人 OAuth' : '工作区企业应用'}</option>
                  </select>
                </label>
                <div className="marketplaceProviderFormActions">
                  <button className="ghostButton" onClick={() => setConfiguringProvider(null)} type="button">取消</button>
                  <button className="marketplaceInstallButton" disabled={savingProvider} type="submit">保存配置</button>
                </div>
              </form>
            ) : null}
          </section>
        ) : null}

        {selectedPlugin ? (
          <div className="marketplaceDetailBackdrop" onMouseDown={() => setSelectedPlugin(null)} role="presentation">
            <aside aria-label={`${selectedPlugin.name} 插件详情`} className="marketplaceDetail" onMouseDown={(event) => event.stopPropagation()}>
              <header>
                <div className="marketplaceDetailTitle">
                  <span className={`marketplacePluginIcon icon-${selectedPlugin.id}`}>
                    {(() => {
                      const Icon = iconByKey[selectedPlugin.iconKey] || BriefcaseBusiness
                      return <Icon size={25} />
                    })()}
                  </span>
                  <div><h2>{selectedPlugin.name}</h2><p>{sourceLabels[selectedPlugin.source]} · {selectedPlugin.publisher}</p></div>
                </div>
                <button aria-label="关闭详情" className="marketplaceCardAction" onClick={() => setSelectedPlugin(null)} title="关闭" type="button"><X size={20} /></button>
              </header>
              <p className="marketplaceDetailDescription">{selectedPlugin.description}</p>
              <dl className="marketplaceDetailList">
                <div><dt>类型</dt><dd>{selectedPlugin.componentTypes.map((item) => componentTypeLabels[item]).join('、')}</dd></div>
                <div><dt>动作</dt><dd>{selectedPlugin.actionCount} 个预定义动作</dd></div>
                <div><dt>风险</dt><dd>{riskLabels[selectedPlugin.riskLevel]}</dd></div>
                <div><dt>状态</dt><dd>{availabilityLabels[selectedPlugin.availability]}</dd></div>
              </dl>
              {installationByPlugin.get(selectedPlugin.id as IntegrationInstallation['pluginId']) ? (
                <div className="marketplaceDetailActions">
                  <div className="marketplaceDetailNotice"><ShieldCheck size={16} /> 已安装。完成应用配置和连接后，可按连接显式启用动作。</div>
                  <button className="ghostButton danger" disabled={changingInstallationId === installationByPlugin.get(selectedPlugin.id as IntegrationInstallation['pluginId'])?.id} onClick={() => handleUninstall(installationByPlugin.get(selectedPlugin.id as IntegrationInstallation['pluginId'])!)} type="button">卸载插件</button>
                </div>
              ) : (
                <div className="marketplaceDetailActions">
                  <div className="marketplaceDetailNotice"><ShieldCheck size={16} /> 安装记录按工作区隔离；Secret 和访问令牌只在服务端加密保存。</div>
                  <button className="marketplaceInstallButton" disabled={changingInstallationId === selectedPlugin.id} onClick={() => handleInstall(selectedPlugin)} type="button"><Plus size={17} /> 安装插件</button>
                </div>
              )}
            </aside>
          </div>
        ) : null}
      </div>
    </div>
  )
}
