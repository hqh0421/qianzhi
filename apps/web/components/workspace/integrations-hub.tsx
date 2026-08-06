'use client'

import Link from 'next/link'
import { type FormEvent, type KeyboardEvent, useEffect, useState } from 'react'
import {
  ArrowLeft,
  BookOpenText,
  BriefcaseBusiness,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  Clock3,
  Mail,
  MessageCircle,
  MessagesSquare,
  PackageOpen,
  Plus,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  ShoppingBag,
  Settings2,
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
  listIntegrationSetupStatus,
  saveIntegrationProviderConfig,
  setIntegrationActionBinding,
  startGmailAuthorization,
  refreshIntegrationConnection,
  runIntegrationAcceptance,
  uninstallIntegration,
  updateIntegrationInstallation,
  type IntegrationCatalogAvailability,
  type IntegrationCatalogItem,
  type IntegrationAuthorizationMode,
  type IntegrationInstallation,
  type IntegrationProvider,
  type IntegrationProviderConfigOverview,
  type IntegrationSetupStatusItem,
  type IntegrationCatalogResponse,
  type IntegrationActionBinding,
  type IntegrationActionId,
  type IntegrationConnection,
  type IntegrationAcceptanceResponse,
  type GmailMessageSummary,
  type GmailMessageDetail,
} from '@/lib/integrations'

type PrimaryTab = 'plugins' | 'skills' | 'custom'
type PluginView = 'marketplace' | 'mine'

const iconByKey: Record<string, LucideIcon> = {
  'book-open-text': BookOpenText,
  'calendar-days': CalendarDays,
  'mail': Mail,
  'message-circle': MessageCircle,
  'messages-square': MessagesSquare,
  'shopping-bag': ShoppingBag,
}

const nativeLogoByPlugin: Record<string, string> = {
  gmail: 'gmail',
  feishu: 'lark',
  dingtalk: 'dingtalk',
  wechat: 'wechat',
  outlook: 'microsoftoutlook',
  github: 'github',
  slack: 'slack',
  notion: 'notion',
  'google-calendar': 'googlecalendar',
  'microsoft-teams': 'microsoftteams',
}

function IntegrationBrandIcon({ pluginId, iconKey, size = 28 }: { pluginId: string; iconKey: string; size?: number }) {
  const [nativeIconFailed, setNativeIconFailed] = useState(false)
  const Icon = iconByKey[iconKey] || BriefcaseBusiness
  const logo = nativeLogoByPlugin[pluginId]

  if (!logo || nativeIconFailed) return <Icon size={size} />
  return (
    <img
      alt=""
      height={size}
      onError={() => setNativeIconFailed(true)}
      src={`https://cdn.simpleicons.org/${logo}`}
      width={size}
    />
  )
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

const providerSetupGuides: Record<IntegrationProvider, {
  summary: string
  fields: string[]
  steps: string[]
}> = {
  gmail: {
    summary: '需要 Google OAuth Web 应用凭据；用户授权后才能连接个人 Gmail。',
    fields: ['OAuth Client ID', 'OAuth Client Secret'],
    steps: ['在 Google Cloud 创建 OAuth Client（Web application）', '启用 Gmail API，并配置下面显示的回调地址', '保存 Client ID/Secret 后，点击“连接 Gmail”完成个人授权'],
  },
  feishu: {
    summary: '需要飞书企业自建应用的 App ID 和 App Secret；连接后由工作区共享。',
    fields: ['App ID', 'App Secret'],
    steps: ['在飞书开放平台创建企业自建应用', '开启机器人、消息或所需资源权限，并发布应用', '保存 App ID/Secret 后，点击“连接工作区”获取租户令牌'],
  },
  dingtalk: {
    summary: '需要钉钉企业应用的 AppKey 和 AppSecret；连接后由工作区共享。',
    fields: ['AppKey', 'AppSecret'],
    steps: ['在钉钉开放平台创建企业内部应用', '配置机器人/待办等所需权限并发布应用', '保存 AppKey/AppSecret 后，点击“连接工作区”获取租户令牌'],
  },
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
  const [mineQuery, setMineQuery] = useState('')
  const [mineFilter, setMineFilter] = useState<'all' | 'needs_config' | 'connected' | 'disabled'>('all')
  const [catalog, setCatalog] = useState<IntegrationCatalogResponse | null>(null)
  const [catalogError, setCatalogError] = useState('')
  const [installations, setInstallations] = useState<IntegrationInstallation[]>([])
  const [installationsError, setInstallationsError] = useState('')
  const [providerConfigs, setProviderConfigs] = useState<IntegrationProviderConfigOverview[]>([])
  const [setupStatuses, setSetupStatuses] = useState<IntegrationSetupStatusItem[]>([])
  const [connections, setConnections] = useState<IntegrationConnection[]>([])
  const [actionBindings, setActionBindings] = useState<IntegrationActionBinding[]>([])
  const [providerConfigsError, setProviderConfigsError] = useState('')
  const [loadingCatalog, setLoadingCatalog] = useState(true)
  const [query, setQuery] = useState('')
  const [category, setCategory] = useState('')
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
  const [acceptanceByConnectionId, setAcceptanceByConnectionId] = useState<Record<string, IntegrationAcceptanceResponse>>({})
  const [acceptanceConnectionId, setAcceptanceConnectionId] = useState('')
  const [expandedConnectionProvider, setExpandedConnectionProvider] = useState<IntegrationProvider | null>(null)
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
      }),
      listIntegrationInstallations(),
      listIntegrationProviderConfigs(),
      listIntegrationSetupStatus(),
      listIntegrationConnections(),
      listIntegrationActionBindings(),
    ])
      .then(([catalogResponse, installationResponse, providerConfigResponse, setupStatusResponse, connectionResponse, bindingResponse]) => {
        if (active) {
          setCatalog(catalogResponse)
          setInstallations(installationResponse)
          setProviderConfigs(providerConfigResponse)
          setSetupStatuses(setupStatusResponse.items)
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
  }, [category, catalogReload, query, workspaceId])

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    if (params.get('oauth') !== 'gmail') return
    setPrimaryTab('plugins')
    setPluginView('mine')
    const result = params.get('oauthResult')
    const reason = params.get('oauthReason')
    setOauthFeedback(
      result === 'connected' ? 'Gmail 已连接。' : result === 'denied' ? '已取消 Gmail 授权。' : result === 'failed'
        ? reason === 'state_expired'
          ? 'Gmail 授权已过期或已被使用。请在当前页面重新发起连接，并在 10 分钟内完成授权。'
          : reason === 'token_invalid_client'
            ? 'Google 拒绝了 Client ID 或 Client Secret。请在 Google Cloud Console 轮换或复制该 Web 客户端的最新 Secret，并更新应用连接后重新发起授权。'
            : reason === 'token_invalid_grant'
              ? 'Google 拒绝了本次授权码（可能已过期、已使用，或授权过程中服务曾重启）。请重新发起一次连接，并在当前浏览器中立即完成授权。'
              : reason === 'token_redirect_uri_mismatch'
                ? '令牌兑换时的回调地址不匹配。Google OAuth Web 客户端必须精确登记 http://localhost:3000/api/v1/integrations/oauth/gmail/callback。'
                : reason === 'token_network_error'
                  ? '后端无法访问 Google 令牌服务。请检查网络或代理设置后重新连接。'
                  : reason === 'token_exchange_failed' || reason === 'token_response_invalid'
                    ? 'Gmail 授权码已返回，但令牌兑换失败。请重新发起连接；若持续失败，请根据后端日志中的 Google error 代号排查。'
                    : reason === 'configuration_invalid'
                      ? 'Gmail 应用连接配置无效。请检查 OAuth Client ID、Client Secret 和已授权的重定向 URI。'
                      : 'Gmail 授权失败，请重新发起连接。'
        : '',
    )
    window.history.replaceState({}, '', window.location.pathname)
  }, [])

  const installationByPlugin = new Map(installations.map((installation) => [installation.pluginId, installation]))
  const setupStatusByPlugin = new Map(setupStatuses.map((item) => [item.pluginId, item]))
  const providerConfigByProvider = new Map(providerConfigs.map((config) => [config.provider, config]))
  const bindingByConnectionAction = new Map(
    actionBindings.map((binding) => [`${binding.connectionId}:${binding.actionId}`, binding]),
  )
  const filteredMineInstallations = installations.filter((installation) => {
    const plugin = catalog?.items.find((item) => item.id === installation.pluginId)
    if (!plugin) return false
    const provider = ['gmail', 'feishu', 'dingtalk'].includes(plugin.id) ? plugin.id as IntegrationProvider : null
    const setup = setupStatusByPlugin.get(plugin.id)
    const configured = provider ? (setup?.configured ?? providerConfigByProvider.get(provider)?.configured === true) : true
    const connected = provider ? (setup?.activeConnectionCount ? setup.activeConnectionCount > 0 : connections.some((connection) => connection.provider === provider && connection.status === 'active')) : false
    const matchesFilter = mineFilter === 'all'
      || (mineFilter === 'disabled' && !installation.enabled)
      || (mineFilter === 'connected' && connected)
      || (mineFilter === 'needs_config' && installation.enabled && (!configured || !connected))
    const searchable = `${plugin.name} ${plugin.publisher} ${plugin.category}`.toLowerCase()
    return matchesFilter && (!mineQuery.trim() || searchable.includes(mineQuery.trim().toLowerCase()))
  })

  async function refreshSetupStatus() {
    try {
      const response = await listIntegrationSetupStatus()
      setSetupStatuses(response.items)
    } catch {
      // The local installation/connection responses remain usable if the summary refresh fails.
    }
  }

  async function handleInstall(plugin: IntegrationCatalogItem) {
    if (changingInstallationId) return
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
      await refreshSetupStatus()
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
      await refreshSetupStatus()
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
      await refreshSetupStatus()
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

  function openPluginSetup(plugin: IntegrationCatalogItem) {
    if (!['gmail', 'feishu', 'dingtalk'].includes(plugin.id)) {
      setSelectedPlugin(plugin)
      return
    }
    setPrimaryTab('plugins')
    setPluginView('mine')
    openProviderConfig(plugin.id as IntegrationProvider)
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
      await refreshSetupStatus()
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
    setExpandedConnectionProvider(provider)
    try {
      const connection = await connectWorkspaceIntegration(provider)
      setConnections((current) => {
        const index = current.findIndex((item) => item.id === connection.id)
        return index < 0
          ? [connection, ...current]
          : current.map((item) => item.id === connection.id ? connection : item)
      })
      await refreshSetupStatus()
      setConnectionFeedback((current) => ({
        ...current,
        [connection.id]: `${providerNames[provider]} 连接成功，正在进行只读租户验收`,
      }))
      setAcceptanceConnectionId(connection.id)
      try {
        const report = await runIntegrationAcceptance(connection.id)
        setAcceptanceByConnectionId((current) => ({ ...current, [connection.id]: report }))
        setConnectionFeedback((current) => ({
          ...current,
          [connection.id]: report.status === 'passed' ? '连接成功，真实租户验收通过' : '连接成功，但租户验收发现权限问题',
        }))
      } catch (error) {
        setConnectionFeedback((current) => ({
          ...current,
          [connection.id]: error instanceof Error ? `连接成功，租户验收失败：${error.message}` : '连接成功，但租户验收失败',
        }))
      } finally {
        setAcceptanceConnectionId('')
      }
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
      await refreshSetupStatus()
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

  async function handleConnectionAcceptance(connection: IntegrationConnection) {
    if (changingConnectionId || acceptanceConnectionId) return
    setAcceptanceConnectionId(connection.id)
    setProviderConfigsError('')
    try {
      const report = await runIntegrationAcceptance(connection.id)
      setAcceptanceByConnectionId((current) => ({ ...current, [connection.id]: report }))
      setConnectionFeedback((current) => ({
        ...current,
        [connection.id]: report.status === 'passed' ? '真实租户验收通过' : '真实租户验收发现问题',
      }))
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '真实租户验收失败')
    } finally {
      setAcceptanceConnectionId('')
    }
  }

  async function handleConnectionDisconnect(connection: IntegrationConnection) {
    if (changingConnectionId || !window.confirm(`确定断开 ${connection.displayName} 吗？`)) return
    setChangingConnectionId(connection.id)
    setProviderConfigsError('')
    try {
      await disconnectIntegrationConnection(connection.id)
      setConnections((current) => current.filter((item) => item.id !== connection.id))
      await refreshSetupStatus()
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

  function renderProviderConnections(provider: IntegrationProvider) {
    if (expandedConnectionProvider !== provider) return null
    const providerConnections = connections.filter((connection) => connection.provider === provider)
    return <div className="marketplaceInlineConnections">
      {providerConnections.length === 0 ? <div className="marketplaceConnectionEmpty">还没有连接，完成应用配置后即可建立连接。</div> : null}
      {providerConnections.map((connection) => {
        const pending = changingConnectionId === connection.id
        const acceptancePending = acceptanceConnectionId === connection.id
        const acceptance = acceptanceByConnectionId[connection.id]
        const reauthRequired = connection.status === 'reauth_required'
        return <div className="marketplaceConnectionRow" key={connection.id}>
          <div className="marketplaceConnectionIdentity">
            <strong>{connection.displayName}</strong>
            <span>{reauthRequired ? '需要重新验证' : `${providerNames[connection.provider]} · ${connection.authMode === 'user_oauth' ? '个人连接' : '工作区共享连接'}`}</span>
            {connectionFeedback[connection.id] ? <span className="marketplaceConnectionFeedback" role="status">{connectionFeedback[connection.id]}</span> : null}
          </div>
          <span className={`marketplaceStatus ${reauthRequired ? 'disabled' : 'configuration_required'}`}>{reauthRequired ? '需重连' : '已连接'}</span>
          <div className="marketplaceConnectionActions" aria-label={`${connection.displayName} 可用动作`}>
            {actionsByProvider[connection.provider].map((action) => {
              const binding = bindingByConnectionAction.get(`${connection.id}:${action.id}`)
              return <label className="marketplaceActionToggle" key={action.id}>
                <input aria-label={`${action.label} ${connection.displayName}`} checked={Boolean(binding?.enabled)} disabled={pending || reauthRequired} onChange={() => void handleActionBinding(connection, action.id)} type="checkbox" />
                <span>{action.label}{action.approval ? <small>每次审批</small> : null}</span>
              </label>
            })}
          </div>
          <div className="marketplaceConnectionCommands" aria-label={`${connection.displayName} 操作`}>
            <button className="ghostButton" disabled={pending || acceptancePending || reauthRequired} onClick={() => void handleConnectionAcceptance(connection)} type="button"><ClipboardCheck size={15} />{acceptancePending ? '验收中' : '租户验收'}</button>
            {connection.provider === 'gmail' ? <button className="ghostButton" disabled={pending || reauthRequired} onClick={() => void loadMailbox(connection.id)} type="button">查看邮件</button> : null}
            <button className="ghostButton" disabled={pending} onClick={() => void handleConnectionRefresh(connection)} type="button">{pending ? '验证中…' : '验证'}</button>
            <button className="ghostButton danger" disabled={pending} onClick={() => void handleConnectionDisconnect(connection)} type="button">断开</button>
          </div>
          {acceptance ? <section className={`marketplaceAcceptanceReport ${acceptance.status}`} aria-label={`${connection.displayName} 租户验收报告`}>
            <header><strong>真实租户验收 · {acceptance.status === 'passed' ? '通过' : '未通过'}</strong><time>{new Date(acceptance.checkedAt).toLocaleString()}</time></header>
            <div>{acceptance.checks.map((check) => <span className={`marketplaceAcceptanceCheck ${check.status}`} key={check.id}><b>{check.status === 'passed' ? '通过' : check.status === 'failed' ? '失败' : '跳过'}</b>{check.label}：{check.message}</span>)}</div>
          </section> : null}
        </div>
      })}
    </div>
  }

  return (
    <div className="integrationsRoutePage">
      <div className="integrationsShell">
        <div className="integrationsTopbar">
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
              <button aria-selected={primaryTab === 'custom'} className={primaryTab === 'custom' ? 'active' : ''} onClick={() => setPrimaryTab('custom')} role="tab" type="button">
                自定义集成
              </button>
            </div>
            <div className="marketplaceHeaderContext">
              <PackageOpen size={17} />
              <span>{primaryTab === 'plugins' ? '发现并管理工作区插件' : primaryTab === 'skills' ? '管理 Agent 技能' : '连接内部服务与工具'}</span>
            </div>
          </header>
        </div>

        {primaryTab === 'plugins' ? (
          <section className="marketplaceSection">
            <div className="marketplaceSubnav">
              <div className="marketplaceViewTabs" role="tablist" aria-label="插件视图">
                <button aria-selected={pluginView === 'marketplace'} className={pluginView === 'marketplace' ? 'active' : ''} onClick={() => setPluginView('marketplace')} role="tab" type="button"><ShoppingBag size={16} />市场</button>
                <button aria-selected={pluginView === 'mine'} className={pluginView === 'mine' ? 'active' : ''} onClick={() => { setQuery(''); setCategory(''); setPluginView('mine') }} role="tab" type="button"><PackageOpen size={16} />我的</button>
              </div>
              <div className="marketplaceSideNavMeta">
                <span>插件中心</span>
                <small>{pluginView === 'marketplace' ? '浏览、安装和查看详情' : '管理已安装插件和连接'}</small>
              </div>
              <label className="marketplaceSideSearch">
                <Search size={16} />
                <input
                  aria-label={pluginView === 'marketplace' ? '搜索插件' : '搜索我的插件'}
                  onChange={(event) => pluginView === 'marketplace' ? setQuery(event.target.value) : setMineQuery(event.target.value)}
                  placeholder={pluginView === 'marketplace' ? '搜索插件' : '搜索我的插件'}
                  value={pluginView === 'marketplace' ? query : mineQuery}
                />
              </label>
              <div className="marketplaceFilters">
                <label>
                  <span>插件分类</span>
                  <div className="marketplaceCategorySelect">
                    <select aria-label="按分类筛选" onChange={(event) => setCategory(event.target.value)} value={category}>
                      <option value="">全部分类</option>
                      {catalog?.categories.map((item) => <option key={item} value={item}>{item}</option>)}
                    </select>
                    <ChevronDown aria-hidden size={15} />
                  </div>
                </label>
              </div>
            </div>

            <div className="marketplaceMain">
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
                      const installation = installationByPlugin.get(plugin.id as IntegrationInstallation['pluginId'])
                      return (
                        <article className="marketplaceCard" key={plugin.id} onClick={() => setSelectedPlugin(plugin)} onKeyDown={(event) => openPluginFromKeyboard(event, plugin)} role="button" tabIndex={0}>
                          <div className="marketplaceCardTop">
                             <span className={`marketplacePluginIcon icon-${plugin.id}`}><IntegrationBrandIcon iconKey={plugin.iconKey} pluginId={plugin.id} size={36} /></span>
                            <div className="marketplaceCardTitle">
                              <h2>{plugin.name}</h2>
                              <span>{plugin.publisher}</span>
                            </div>
                          </div>
                          <p className="marketplaceCardDescription">{plugin.description}</p>
                          <div className="marketplaceCardFooter">
                            <div className="marketplaceCardMeta">
                            <span>{plugin.category}</span>
                            <span>{plugin.actionCount} 个动作</span>
                            </div>
                            <span className={`marketplaceStatus marketplaceCardState ${installation?.status || (plugin.availability === 'available' ? 'available' : 'planned')}`}>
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
                <div className="marketplaceMineHeader">
                  <div>
                    <p className="marketplaceEyebrow">我的插件</p>
                    <h1>已安装插件</h1>
                    <p>集中查看配置进度、连接状态和动作权限。</p>
                  </div>
                  <div className="marketplaceMineStats" aria-label="插件状态概览">
                    <span><b>{installations.length}</b>已安装</span>
                    <span><b>{installations.filter((item) => !item.enabled).length}</b>已停用</span>
                    <span><b>{connections.filter((item) => item.status === 'active').length}</b>已连接</span>
                  </div>
                </div>
                <div className="marketplaceMineToolbar">
                  <div className="marketplaceMineFilters" role="tablist" aria-label="我的插件筛选">
                    <button aria-selected={mineFilter === 'all'} className={mineFilter === 'all' ? 'active' : ''} onClick={() => setMineFilter('all')} role="tab" type="button">全部</button>
                    <button aria-selected={mineFilter === 'needs_config'} className={mineFilter === 'needs_config' ? 'active' : ''} onClick={() => setMineFilter('needs_config')} role="tab" type="button"><SlidersHorizontal size={14} />待配置</button>
                    <button aria-selected={mineFilter === 'connected'} className={mineFilter === 'connected' ? 'active' : ''} onClick={() => setMineFilter('connected')} role="tab" type="button"><CheckCircle2 size={14} />已连接</button>
                    <button aria-selected={mineFilter === 'disabled'} className={mineFilter === 'disabled' ? 'active' : ''} onClick={() => setMineFilter('disabled')} role="tab" type="button">已停用</button>
                  </div>
                </div>
                {installationsError ? <div className="marketplaceInlineError" role="alert">{installationsError}</div> : null}
                {providerConfigsError ? <div className="marketplaceInlineError" role="alert">{providerConfigsError}</div> : null}
                {oauthFeedback ? <div className="marketplaceOauthFeedback" role="status">{oauthFeedback}</div> : null}
                {installations.length === 0 ? (
                  <div className="marketplaceEmpty marketplaceMineEmpty">
                    <PackageOpen size={26} />
                    <h1>暂无已安装插件</h1>
                    <p>这里管理已安装插件、账号连接、租户验收和 Agent 动作权限。</p>
                    <button className="marketplaceTextButton" onClick={() => setPluginView('marketplace')} type="button">浏览市场</button>
                  </div>
                ) : (
                  <div className="marketplaceInstallationList">
                    {filteredMineInstallations.length === 0 ? <div className="marketplaceEmpty marketplaceMineEmpty"><Search size={22} /><h2>没有匹配的插件</h2><p>调整搜索词或筛选条件试试。</p></div> : null}
                    {filteredMineInstallations.map((installation) => {
                      const plugin = catalog?.items.find((item) => item.id === installation.pluginId)
                      if (!plugin) return null
                      const pending = changingInstallationId === installation.id
                      const provider = ['gmail', 'feishu', 'dingtalk'].includes(plugin.id) ? plugin.id as IntegrationProvider : null
                      const config = provider ? providerConfigByProvider.get(provider) : null
                      const setup = setupStatusByPlugin.get(plugin.id)
                      const providerConnections = provider ? connections.filter((connection) => connection.provider === provider) : []
                      const activeConnectionCount = setup?.activeConnectionCount ?? providerConnections.filter((connection) => connection.status === 'active').length
                      const reauthConnectionCount = setup?.reauthConnectionCount ?? providerConnections.filter((connection) => connection.status === 'reauth_required').length
                      const configured = setup?.configured ?? config?.configured ?? false
                      return (
                        <article className="marketplaceInstallation" key={installation.id}>
                           <span className={`marketplacePluginIcon icon-${plugin.id}`}><IntegrationBrandIcon iconKey={plugin.iconKey} pluginId={plugin.id} size={32} /></span>
                          <div className="marketplaceInstallationCopy">
                            <h2>{plugin.name}</h2>
                            {provider ? (
                              <div className="marketplaceSetupChecklist" aria-label={`${plugin.name} 配置进度`}>
                                <span className="done">✓ 安装</span>
                                <span className={configured ? 'done' : 'pending'}>{configured ? '✓ 应用已配置' : '应用待配置'}</span>
                                <span className={activeConnectionCount ? 'done' : 'pending'}>{activeConnectionCount ? `✓ 已连接 ${activeConnectionCount}` : reauthConnectionCount ? `${reauthConnectionCount} 个连接需重连` : '账号待连接'}</span>
                              </div>
                            ) : <span className="marketplaceSetupHint">插件已安装；详情页查看配置方式</span>}
                            <p>{installation.enabled ? `v${installation.version} · 官方插件已安装` : `v${installation.version} · 插件已停用`}</p>
                          </div>
                          <span className={`marketplaceStatus ${installation.status}`}>{installationStatusLabels[installation.status]}</span>
                            <div className="marketplaceInstallationActions">
                              <button className="ghostButton primaryAction" disabled={pending} onClick={() => provider ? openPluginSetup(plugin) : setSelectedPlugin(plugin)} type="button">
                                {configured ? '应用设置' : '配置应用'}
                              </button>
                              <div className="marketplaceInstallationLifecycle">
                                <button className="ghostButton" disabled={pending} onClick={() => handleInstallationEnabled(installation, !installation.enabled)} type="button">
                                  {installation.enabled ? '停用' : '启用'}
                                </button>
                                <button className="ghostButton danger" disabled={pending} onClick={() => handleUninstall(installation)} type="button">卸载</button>
                              </div>
                            </div>
                            {provider ? (
                              <div className="marketplaceInstallationConnections">
                                <div className="marketplaceInstallationConnectionSummary">
                                  <div>
                                    <strong>应用连接</strong>
                                    <span>{configured ? (activeConnectionCount ? `已连接 ${activeConnectionCount} 个账号` : reauthConnectionCount ? `${reauthConnectionCount} 个连接需要重新验证` : '应用已配置，等待建立连接') : '先完成应用配置，再建立账号连接'}</span>
                                  </div>
                                  <div className="marketplaceInstallationConnectionActions">
                                    {provider === 'gmail' && configured ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={startingGmailAuthorization} onClick={handleGmailAuthorization} type="button">{startingGmailAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 Gmail 账号' : '连接 Gmail'}</button>
                                    ) : null}
                                    {provider !== 'gmail' && configured && !activeConnectionCount ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={Boolean(connectingProvider) || Boolean(acceptanceConnectionId)} onClick={() => void handleWorkspaceConnection(provider)} type="button">{connectingProvider === provider ? '正在连接并验收…' : '连接并验收'}</button>
                                    ) : null}
                                    <button aria-expanded={expandedConnectionProvider === provider} className="ghostButton marketplaceConnectionToggle" onClick={() => setExpandedConnectionProvider(expandedConnectionProvider === provider ? null : provider)} type="button">
                                      {activeConnectionCount ? `管理连接（${activeConnectionCount}）` : '查看连接'} <ChevronDown className={expandedConnectionProvider === provider ? 'rotated' : ''} size={16} />
                                    </button>
                                  </div>
                                </div>
                                {expandedConnectionProvider === provider ? renderProviderConnections(provider) : null}
                              </div>
                            ) : null}
                        </article>
                      )
                    })}
                  </div>
                )}
              </div>
            )}
            </div>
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
              <p>用于接入内部 API、私有服务或市场之外的 MCP 能力。官方插件的账号连接请在“插件 · 我的”中管理。</p>
            </div>
            <div className="integrationsStack marketplaceCustomStack">
              <McpServerManager onServersChange={setServers} workspaceId={workspaceId} />
              <McpToolManager servers={servers} workspaceId={workspaceId} />
            </div>
          </div>
        ) : null}

        {primaryTab === 'plugins' && pluginView === 'mine' ? (
          <>
            {mailboxConnectionId ? (
              <div
                className="marketplaceMailboxBackdrop"
                onMouseDown={() => { setMailboxConnectionId(''); setMailboxMessages([]); setMailboxMessageDetail(null); setMailboxError('') }}
                role="presentation"
              >
                <section
                  aria-label="Gmail 邮件预览"
                  aria-modal="true"
                  className="marketplaceMailbox marketplaceMailboxDrawer"
                  onMouseDown={(event) => event.stopPropagation()}
                  role="dialog"
                >
                  <form className="marketplaceMailboxHeader" onSubmit={handleMailboxSearch}>
                    <div className="marketplaceMailboxTitle">
                      <span><Mail size={18} /></span>
                      <div>
                        <p>Gmail 邮箱</p>
                        <h2>邮件浏览</h2>
                      </div>
                    </div>
                    <label className="marketplaceMailboxSearch">
                      <Search size={15} />
                      <input aria-label="搜索 Gmail 邮件" onChange={(event) => setMailboxQuery(event.target.value)} placeholder="主题、发件人或关键词" value={mailboxQuery} />
                    </label>
                    <button className="ghostButton primaryAction" disabled={loadingMailbox} type="submit">查询</button>
                    <button aria-label="关闭邮件预览" className="marketplaceCardAction" onClick={() => { setMailboxConnectionId(''); setMailboxMessages([]); setMailboxMessageDetail(null); setMailboxError('') }} title="关闭" type="button"><X size={18} /></button>
                  </form>
                  {mailboxError ? <div className="marketplaceInlineError marketplaceMailboxError" role="alert">{mailboxError}</div> : null}
                  <div className="marketplaceMailboxWorkspace">
                    <section className="marketplaceMailboxListPane" aria-label="邮件列表">
                      <div className="marketplaceMailboxPaneTitle"><strong>最近邮件</strong><span>{mailboxMessages.length ? `${mailboxMessages.length} 封` : '最近 10 封'}</span></div>
                      {loadingMailbox ? <div className="marketplaceMailboxEmpty">正在读取邮件</div> : null}
                      {!loadingMailbox && !mailboxError && mailboxMessages.length === 0 ? <div className="marketplaceMailboxEmpty">没有匹配的邮件</div> : null}
                      {!loadingMailbox && mailboxMessages.length ? (
                        <div className="marketplaceMailboxMessages">
                          {mailboxMessages.map((message) => (
                            <button
                              aria-pressed={mailboxMessageDetail?.id === message.id}
                              className={`marketplaceMailboxMessage ${mailboxMessageDetail?.id === message.id ? 'active' : ''}`}
                              key={message.id}
                              onClick={() => void loadMailboxMessage(message.id)}
                              type="button"
                            >
                              <div><strong>{message.subject || '无主题'}</strong><span>{message.from || '未知发件人'}</span></div>
                              <time>{message.date}</time>
                              <p>{message.snippet}</p>
                            </button>
                          ))}
                        </div>
                      ) : null}
                    </section>
                    <section className="marketplaceMailboxReadingPane" aria-label="邮件正文">
                      {loadingMailboxMessage ? <div className="marketplaceMailboxEmpty">正在读取邮件正文</div> : null}
                      {!loadingMailboxMessage && !mailboxMessageDetail ? (
                        <div className="marketplaceMailboxReadingEmpty"><Mail size={24} /><strong>选择一封邮件</strong><span>邮件正文会在这里打开，无需离开插件管理页。</span></div>
                      ) : null}
                      {mailboxMessageDetail ? (
                        <article className="marketplaceMailboxDetail">
                          <div><strong>{mailboxMessageDetail.subject || '无主题'}</strong><span>{mailboxMessageDetail.from || '未知发件人'} · {mailboxMessageDetail.date}</span></div>
                          <pre>{mailboxMessageDetail.bodyText || '这封邮件没有可展示的纯文本正文。'}</pre>
                          {mailboxMessageDetail.bodyTruncated ? <p>正文过长，仅展示前 20,000 个字符。</p> : null}
                        </article>
                      ) : null}
                    </section>
                  </div>
                </section>
              </div>
            ) : null}
          </>
        ) : null}

        {configuringProvider ? (
          <div className="marketplaceModalBackdrop" onMouseDown={() => setConfiguringProvider(null)} role="presentation">
            <form className="marketplaceProviderModal" onMouseDown={(event) => event.stopPropagation()} onSubmit={handleProviderConfigSave}>
              <header className="marketplaceProviderFormHeader">
                <div>
                  <p>本地应用配置</p>
                  <h2>{providerConfigByProvider.get(configuringProvider!)?.name || providerNames[configuringProvider!]}</h2>
                </div>
                <button aria-label="关闭应用配置" className="marketplaceCardAction" onClick={() => setConfiguringProvider(null)} title="关闭" type="button"><X size={19} /></button>
              </header>
              <section className="marketplaceProviderGuide">
                <strong>配置前准备</strong>
                <p>{providerSetupGuides[configuringProvider!].summary}</p>
                <div className="marketplaceProviderGuideFields">需要填写：{providerSetupGuides[configuringProvider!].fields.join('、')}</div>
                <ol>{providerSetupGuides[configuringProvider!].steps.map((step) => <li key={step}>{step}</li>)}</ol>
                {configuringProvider === 'gmail' ? <p className="marketplaceCallbackHint">Google OAuth 回调地址：<code>{typeof window !== 'undefined' ? `${window.location.origin}/api/v1/integrations/oauth/gmail/callback` : '/api/v1/integrations/oauth/gmail/callback'}</code></p> : null}
              </section>
              <label>
                <span>{configuringProvider === 'feishu' ? 'App ID' : configuringProvider === 'dingtalk' ? 'AppKey' : 'OAuth Client ID'}</span>
                <input autoComplete="off" onChange={(event) => setProviderForm((current) => ({ ...current, clientId: event.target.value }))} placeholder={providerConfigByProvider.get(configuringProvider!)?.configured ? '留空则保留当前 ID' : '请输入应用 ID'} required={!providerConfigByProvider.get(configuringProvider!)?.configured} value={providerForm.clientId} />
              </label>
              <label>
                <span>{configuringProvider === 'feishu' ? 'App Secret' : configuringProvider === 'dingtalk' ? 'AppSecret' : 'OAuth Client Secret'}</span>
                <input autoComplete="new-password" onChange={(event) => setProviderForm((current) => ({ ...current, clientSecret: event.target.value }))} placeholder={providerConfigByProvider.get(configuringProvider!)?.configured ? '留空则保留当前 Secret' : '请输入应用 Secret'} required={!providerConfigByProvider.get(configuringProvider!)?.configured} type="password" value={providerForm.clientSecret} />
              </label>
              <label>
                <span>授权模式</span>
                <select disabled value={providerForm.authorizationMode}>
                  <option value={configuringProvider === 'gmail' ? 'user_oauth' : 'workspace_app'}>{configuringProvider === 'gmail' ? '个人 OAuth' : '工作区企业应用'}</option>
                </select>
              </label>
              {providerConfigsError ? <div className="marketplaceInlineError" role="alert">{providerConfigsError}</div> : null}
              <div className="marketplaceProviderFormActions">
                <button className="ghostButton" onClick={() => setConfiguringProvider(null)} type="button">取消</button>
                <button className="marketplaceInstallButton" disabled={savingProvider} type="submit">{savingProvider ? '保存中…' : '保存配置'}</button>
              </div>
            </form>
          </div>
        ) : null}

        {selectedPlugin ? (
          <div className="marketplaceDetailBackdrop" onMouseDown={() => setSelectedPlugin(null)} role="presentation">
              <aside aria-label={`${selectedPlugin.name} 插件详情`} className="marketplaceDetail" onMouseDown={(event) => event.stopPropagation()}>
              <header className="marketplaceDetailHeader">
                <div className="marketplaceDetailTitle">
                  <span className={`marketplacePluginIcon icon-${selectedPlugin.id}`}><IntegrationBrandIcon iconKey={selectedPlugin.iconKey} pluginId={selectedPlugin.id} size={46} /></span>
                  <div><p className="marketplaceDetailEyebrow">{selectedPlugin.category}</p><h2>{selectedPlugin.name}</h2><p>{selectedPlugin.publisher}</p></div>
                </div>
                <button aria-label="关闭详情" className="marketplaceCardAction" onClick={() => setSelectedPlugin(null)} title="关闭" type="button"><X size={20} /></button>
              </header>
              <p className="marketplaceDetailDescription">{selectedPlugin.description}</p>
              <div className="marketplaceDetailTags">{selectedPlugin.tags.map((tag) => <span key={tag}>{tag}</span>)}</div>
              <div className="marketplaceDetailStats">
                <div><strong>v{selectedPlugin.version}</strong><span>当前版本</span></div>
                <div><strong>{selectedPlugin.actionCount}</strong><span>可用动作</span></div>
                <div><strong>{riskLabels[selectedPlugin.riskLevel]}</strong><span>安全策略</span></div>
              </div>
              {selectedPlugin.features.length ? <section className="marketplaceDetailSectionChinese"><h3>你可以用它</h3><ul>{selectedPlugin.features.map((feature) => <li key={feature}>{feature}</li>)}</ul></section> : null}
              {selectedPlugin.requirements.length ? <section className="marketplaceDetailSectionChinese"><h3>配置前准备</h3><ul>{selectedPlugin.requirements.map((requirement) => <li key={requirement}>{requirement}</li>)}</ul></section> : null}
              {selectedPlugin.setupSteps.length ? <section className="marketplaceDetailSectionChinese"><h3>安装与配置</h3><ol>{selectedPlugin.setupSteps.map((step) => <li key={step}>{step}</li>)}</ol></section> : null}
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
