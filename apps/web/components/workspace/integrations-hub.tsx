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
  getIntegrationInstallationImpact,
  getIntegrationUpgradePreview,
  getIntegrationRollbackPreview,
  listGmailMessages,
  listOutlookActionExecutions,
  installIntegration,
  listIntegrationActionBindings,
  listIntegrationConnections,
  listIntegrationCatalog,
  listIntegrationInstallations,
  listIntegrationReleaseOperations,
  listIntegrationProviderConfigs,
  listIntegrationSetupStatus,
  saveIntegrationProviderConfig,
  setIntegrationActionBinding,
  startGmailAuthorization,
  startGitHubAuthorization,
  startGoogleCalendarAuthorization,
  startOutlookAuthorization,
  startNotionAuthorization,
  refreshIntegrationConnection,
  runIntegrationAcceptance,
  reconcileOutlookActionExecution,
  uninstallIntegration,
  updateIntegrationInstallation,
  upgradeIntegration,
  rollbackIntegration,
  type IntegrationCatalogAvailability,
  type IntegrationCatalogItem,
  type IntegrationAuthorizationMode,
  type IntegrationInstallation,
  type IntegrationReleaseOperation,
  type IntegrationProvider,
  type NativeIntegrationProvider,
  type IntegrationUpgradePreview,
  type IntegrationRollbackPreview,
  type IntegrationProviderConfigOverview,
  type IntegrationSetupStatusItem,
  type IntegrationCatalogResponse,
  type IntegrationActionBinding,
  type IntegrationActionId,
  type IntegrationConnection,
  type IntegrationAcceptanceResponse,
  type IntegrationActionExecution,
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


const releaseOperationErrorLabels: Record<string, string> = {
  archive_verification_failed: '发布物签名、扫描或归档校验失败',
  confirmation_required: '操作未完成显式确认',
  impact_conflict: '受影响资源已变化，需要重新审阅',
  internal_error: '内部执行失败，请检查服务日志后重试',
  invalid_target: '目标版本或发布通道无效',
  version_conflict: '安装版本已变化，需要重新获取预览',
}

function releaseOperationStatus(operation: IntegrationReleaseOperation) {
  if (operation.status === 'succeeded') return { label: '已完成', tone: 'success' }
  if (operation.status === 'failed') return { label: '失败待复核', tone: 'failed' }
  const updatedAt = new Date(operation.updatedAt).getTime()
  const stale = Number.isFinite(updatedAt) && Date.now() - updatedAt > 5 * 60 * 1000
  return stale
    ? { label: '执行中断待复核', tone: 'failed' }
    : { label: '执行中', tone: 'pending' }
}

const actionsByProvider: Record<NativeIntegrationProvider, Array<{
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
  'google-calendar': [
    { id: 'google-calendar.list_events', label: '查询日程', approval: false },
    { id: 'google-calendar.find_free_time', label: '查询忙闲', approval: false },
    { id: 'google-calendar.create_event', label: '创建日程', approval: true },
    { id: 'google-calendar.update_event', label: '更新日程', approval: true },
  ],
  outlook: [
    { id: 'outlook.search_messages', label: '搜索摘要', approval: false },
    { id: 'outlook.read_message', label: '读取正文', approval: false },
    { id: 'outlook.create_draft', label: '创建草稿', approval: true },
    { id: 'outlook.send_message', label: '发送邮件', approval: true },
  ],
  github: [
    { id: 'github.get_me', label: '读取当前账号', approval: false },
    { id: 'github.search_repositories', label: '搜索仓库', approval: false },
    { id: 'github.get_file_contents', label: '读取仓库文件', approval: false },
    { id: 'github.list_issues', label: '列出 Issue', approval: false },
  ],
  notion: [
    { id: 'notion.get_self', label: '读取当前工作区', approval: false },
    { id: 'notion.search', label: '搜索 Notion', approval: false },
    { id: 'notion.fetch', label: '读取页面或数据源', approval: false },
  ],  feishu: [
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

const authorizationModeLabels: Record<IntegrationAuthorizationMode, string> = {
  user_oauth: '用户 OAuth 授权',
  workspace_app: '工作区企业应用',
  api_key: '访问令牌 / API Key',
  webhook: 'Webhook / 回调凭据',
}

const providerNames: Record<IntegrationProvider, string> = {
  gmail: 'Gmail',
  feishu: '飞书',
  dingtalk: '钉钉',
  wecom: '企业微信',
  wechat: '微信公众号',
  outlook: 'Outlook',
  github: 'GitHub',
  slack: 'Slack',
  notion: 'Notion',
  'google-calendar': 'Google Calendar',
  'microsoft-teams': 'Microsoft Teams',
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
  const [providerForm, setProviderForm] = useState({ credentials: {} as Record<string, string>, authorizationMode: 'workspace_app' as IntegrationAuthorizationMode })
  const [savingProvider, setSavingProvider] = useState(false)
  const [startingGmailAuthorization, setStartingGmailAuthorization] = useState(false)
  const [startingGoogleCalendarAuthorization, setStartingGoogleCalendarAuthorization] = useState(false)
  const [startingOutlookAuthorization, setStartingOutlookAuthorization] = useState(false)
  const [startingGitHubAuthorization, setStartingGitHubAuthorization] = useState(false)
  const [startingNotionAuthorization, setStartingNotionAuthorization] = useState(false)
  const [connectingProvider, setConnectingProvider] = useState<NativeIntegrationProvider | ''>('')
  const [changingConnectionId, setChangingConnectionId] = useState('')
  const [connectionFeedback, setConnectionFeedback] = useState<Record<string, string>>({})
  const [acceptanceByConnectionId, setAcceptanceByConnectionId] = useState<Record<string, IntegrationAcceptanceResponse>>({})
  const [outlookExecutionsByConnectionId, setOutlookExecutionsByConnectionId] = useState<Record<string, IntegrationActionExecution[]>>({})
  const [loadingOutlookExecutionsConnectionId, setLoadingOutlookExecutionsConnectionId] = useState('')
  const [reconcilingOutlookExecutionId, setReconcilingOutlookExecutionId] = useState('')
  const [acceptanceConnectionId, setAcceptanceConnectionId] = useState('')
  const [expandedConnectionProvider, setExpandedConnectionProvider] = useState<NativeIntegrationProvider | null>(null)
  const [mailboxConnectionId, setMailboxConnectionId] = useState('')
  const [mailboxQuery, setMailboxQuery] = useState('')
  const [mailboxMessages, setMailboxMessages] = useState<GmailMessageSummary[]>([])
  const [mailboxMessageDetail, setMailboxMessageDetail] = useState<GmailMessageDetail | null>(null)
  const [loadingMailboxMessage, setLoadingMailboxMessage] = useState(false)
  const [loadingMailbox, setLoadingMailbox] = useState(false)
  const [mailboxError, setMailboxError] = useState('')
  const [oauthFeedback, setOauthFeedback] = useState('')
  const [upgradePreview, setUpgradePreview] = useState<IntegrationUpgradePreview | null>(null)
  const [rollbackPreview, setRollbackPreview] = useState<IntegrationRollbackPreview | null>(null)
  const [releaseOperationsByInstallationId, setReleaseOperationsByInstallationId] = useState<Record<string, IntegrationReleaseOperation[]>>({})
  const [expandedReleaseOperationsId, setExpandedReleaseOperationsId] = useState('')
  const [loadingReleaseOperationsId, setLoadingReleaseOperationsId] = useState('')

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
    const oauthProvider = params.get('oauth')
    if (oauthProvider !== 'gmail' && oauthProvider !== 'google-calendar' && oauthProvider !== 'outlook' && oauthProvider !== 'github' && oauthProvider !== 'notion') return
    setPrimaryTab('plugins')
    setPluginView('mine')
    const result = params.get('oauthResult')
    const reason = params.get('oauthReason')
    const providerLabel = oauthProvider === 'gmail' ? 'Gmail' : oauthProvider === 'outlook' ? 'Outlook' : oauthProvider === 'github' ? 'GitHub' : oauthProvider === 'notion' ? 'Notion' : 'Google Calendar'
    const authorityLabel = oauthProvider === 'outlook' ? 'Microsoft' : oauthProvider === 'github' ? 'GitHub' : oauthProvider === 'notion' ? 'Notion' : 'Google'
    const callbackPath = `/api/v1/integrations/oauth/${oauthProvider}/callback`
    let message = ''
    if (result === 'connected') {
      message = `${providerLabel} 已连接。`
    } else if (result === 'denied') {
      message = `已取消 ${providerLabel} 授权。`
    } else if (result === 'failed') {
      if (reason === 'state_expired') {
        message = `${providerLabel} 授权已过期或已被使用。请重新发起连接，并在 10 分钟内完成授权。`
      } else if (reason === 'token_invalid_client') {
        message = `${authorityLabel} 拒绝了 Client ID 或 Client Secret。请更新 OAuth Web 应用凭据后重试。`
      } else if (reason === 'token_invalid_grant') {
        message = `${authorityLabel} 拒绝了本次授权码。请在当前浏览器重新发起并立即完成授权。`
      } else if (reason === 'token_redirect_uri_mismatch') {
        message = `令牌兑换时的回调地址不匹配。${authorityLabel} OAuth Web 应用必须精确登记 ${window.location.origin}${callbackPath}。`
      } else if (reason === 'token_network_error') {
        message = `后端无法访问 ${authorityLabel} 令牌服务。请检查网络或代理设置后重新连接。`
      } else if (reason === 'token_exchange_failed' || reason === 'token_response_invalid') {
        message = `${providerLabel} 授权码已返回，但令牌兑换失败。请重新发起连接并检查后端日志。`
      } else if (reason === 'configuration_invalid') {
        message = `${providerLabel} 应用连接配置无效。请检查 OAuth Client ID、Client Secret 和回调地址。`
      } else {
        message = `${providerLabel} 授权失败，请重新发起连接。`
      }
    }
    setOauthFeedback(message)
    window.history.replaceState({}, '', window.location.pathname)
  }, [])

  const installationByPlugin = new Map(installations.map((installation) => [installation.pluginId, installation]))
  const setupStatusByPlugin = new Map(setupStatuses.map((item) => [item.pluginId, item]))
  const providerConfigByProvider = new Map(providerConfigs.map((config) => [config.provider, config]))
  const bindingByConnectionAction = new Map(
    actionBindings.map((binding) => [`${binding.connectionId}:${binding.actionId}`, binding]),
  )
  const activeProviderConfig = configuringProvider
    ? providerConfigByProvider.get(configuringProvider)
    : null
  const filteredMineInstallations = installations.filter((installation) => {
    const plugin = catalog?.items.find((item) => item.id === installation.pluginId)
    if (!plugin) return false
    const provider = plugin.id as IntegrationProvider
    const setup = setupStatusByPlugin.get(plugin.id)
    const config = providerConfigByProvider.get(provider)
    const configured = setup?.configured ?? config?.configured === true
    const runtimeReady = setup?.runtimeReady ?? config?.runtimeReady ?? plugin.runtimeReady
    const connected = setup?.activeConnectionCount
      ? setup.activeConnectionCount > 0
      : connections.some((connection) => connection.provider === provider && connection.status === 'active')
    const setupComplete = configured && (!runtimeReady || connected)
    const matchesFilter = mineFilter === 'all'
      || (mineFilter === 'disabled' && !installation.enabled)
      || (mineFilter === 'connected' && connected)
      || (mineFilter === 'needs_config' && installation.enabled && !setupComplete)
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

  async function handleOpenUpgrade(installation: IntegrationInstallation) {
    if (changingInstallationId) return
    setChangingInstallationId(installation.id)
    setInstallationsError('')
    try {
      setUpgradePreview(await getIntegrationUpgradePreview(installation.id))
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '读取插件升级信息失败')
    } finally {
      setChangingInstallationId('')
    }
  }

  async function handleConfirmUpgrade() {
    if (!upgradePreview || changingInstallationId) return
    setChangingInstallationId(upgradePreview.installationId)
    setInstallationsError('')
    try {
      const updated = await upgradeIntegration(upgradePreview.installationId, upgradePreview)
      setInstallations((current) => current.map((item) => item.id === updated.id ? updated : item))
      setUpgradePreview(null)
      await refreshSetupStatus()
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '升级插件失败，请重新审阅变更')
    } finally {
      if (expandedReleaseOperationsId === upgradePreview.installationId) await refreshReleaseOperations(upgradePreview.installationId)
      setChangingInstallationId('')
    }
  }

  async function handleOpenRollback(installation: IntegrationInstallation) {
    if (changingInstallationId || !installation.rollbackAvailable) return
    setChangingInstallationId(installation.id)
    setInstallationsError('')
    try {
      setRollbackPreview(await getIntegrationRollbackPreview(
        installation.id,
        installation.rollbackTargetVersion || undefined,
      ))
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '读取插件回滚信息失败')
    } finally {
      setChangingInstallationId('')
    }
  }

  async function handleConfirmRollback() {
    if (!rollbackPreview || changingInstallationId) return
    setChangingInstallationId(rollbackPreview.installationId)
    setInstallationsError('')
    try {
      const updated = await rollbackIntegration(rollbackPreview.installationId, rollbackPreview)
      setInstallations((current) => current.map((item) => item.id === updated.id ? updated : item))
      setRollbackPreview(null)
      await refreshSetupStatus()
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '回滚插件失败，请重新审阅影响')
    } finally {
      if (expandedReleaseOperationsId === rollbackPreview.installationId) await refreshReleaseOperations(rollbackPreview.installationId)
      setChangingInstallationId('')
    }
  }

  async function refreshReleaseOperations(installationId: string) {
    setLoadingReleaseOperationsId(installationId)
    try {
      const records = await listIntegrationReleaseOperations(installationId)
      setReleaseOperationsByInstallationId((current) => ({ ...current, [installationId]: records }))
    } catch (error) {
      setInstallationsError(error instanceof Error ? error.message : '读取发布操作记录失败')
    } finally {
      setLoadingReleaseOperationsId('')
    }
  }

  async function handleToggleReleaseOperations(installationId: string) {
    if (expandedReleaseOperationsId === installationId) {
      setExpandedReleaseOperationsId('')
      return
    }
    setExpandedReleaseOperationsId(installationId)
    await refreshReleaseOperations(installationId)
  }
  async function handleUninstall(installation: IntegrationInstallation) {
    if (changingInstallationId) return
    setChangingInstallationId(installation.id)
    setInstallationsError('')
    try {
      const impact = await getIntegrationInstallationImpact(installation.id)
      const impactSummary = impact.resources.length
        ? `当前影响：${impact.connectionCount} 个连接、${impact.enabledActionCount} 个已启用动作、${impact.workflowCount} 个工作流。`
        : '当前未发现连接、动作或工作流引用。'
      if (!window.confirm(`确定卸载 ${installation.pluginId} 插件吗？\n\n${impactSummary}`)) return
      await uninstallIntegration(installation.id, impact.impactHash)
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
      credentials: {},
      authorizationMode: config?.authorizationMode || 'workspace_app',
    })
  }

  function openPluginSetup(plugin: IntegrationCatalogItem) {
    setSelectedPlugin(null)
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
        credentials: providerForm.credentials,
        authorizationMode: providerForm.authorizationMode,
        enabled: true,
      })
      setProviderConfigs((current) => current.map((item) => item.provider === saved.provider ? saved : item))
      setConfiguringProvider(null)
      setProviderForm({ credentials: {}, authorizationMode: 'workspace_app' })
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

  async function handleGoogleCalendarAuthorization() {
    if (startingGoogleCalendarAuthorization) return
    setStartingGoogleCalendarAuthorization(true)
    setProviderConfigsError('')
    try {
      const { authorizationUrl } = await startGoogleCalendarAuthorization()
      window.location.assign(authorizationUrl)
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '无法发起 Google Calendar 授权')
      setStartingGoogleCalendarAuthorization(false)
    }
  }
  async function handleOutlookAuthorization() {
    if (startingOutlookAuthorization) return
    setStartingOutlookAuthorization(true)
    setProviderConfigsError('')
    try {
      const { authorizationUrl } = await startOutlookAuthorization()
      window.location.assign(authorizationUrl)
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '无法发起 Outlook 授权')
      setStartingOutlookAuthorization(false)
    }
  }

  async function handleGitHubAuthorization() {
    if (startingGitHubAuthorization) return
    setStartingGitHubAuthorization(true)
    setProviderConfigsError('')
    try {
      const { authorizationUrl } = await startGitHubAuthorization()
      window.location.assign(authorizationUrl)
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '无法发起 GitHub 授权')
      setStartingGitHubAuthorization(false)
    }
  }

  async function handleNotionAuthorization() {
    if (startingNotionAuthorization) return
    setStartingNotionAuthorization(true)
    setProviderConfigsError('')
    try {
      const { authorizationUrl } = await startNotionAuthorization()
      window.location.assign(authorizationUrl)
    } catch (error) {
      setProviderConfigsError(error instanceof Error ? error.message : '无法发起 Notion 授权')
      setStartingNotionAuthorization(false)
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

  async function handleWorkspaceConnection(provider: Exclude<NativeIntegrationProvider, 'gmail' | 'google-calendar' | 'outlook' | 'github' | 'notion'>) {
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

  async function loadOutlookActionExecutions(connectionId: string) {
    if (loadingOutlookExecutionsConnectionId) return
    setLoadingOutlookExecutionsConnectionId(connectionId)
    try {
      const records = await listOutlookActionExecutions(connectionId)
      setOutlookExecutionsByConnectionId((current) => ({ ...current, [connectionId]: records }))
      setConnectionFeedback((current) => ({
        ...current,
        [connectionId]: records.length ? `发现 ${records.length} 条待人工核销写入` : '没有待人工核销的 Outlook 写入',
      }))
    } catch (error) {
      setConnectionFeedback((current) => ({
        ...current,
        [connectionId]: error instanceof Error ? error.message : '无法加载 Outlook 待核销记录',
      }))
    } finally {
      setLoadingOutlookExecutionsConnectionId('')
    }
  }

  async function handleOutlookExecutionReconciliation(
    connection: IntegrationConnection,
    execution: IntegrationActionExecution,
    applied: boolean,
  ) {
    if (!execution.canReconcile || reconcilingOutlookExecutionId) return
    const actionLabel = execution.actionId === 'outlook.create_draft' ? '创建草稿' : '发送邮件'
    const prompt = applied
      ? `请确认你已在 ${execution.actionId === 'outlook.create_draft' ? '草稿箱' : '已发送'}中找到对应邮件。确认后系统会将“${actionLabel}”标记为已执行，后续相同执行键只回放结果。`
      : `请确认你已人工检查邮箱且未找到对应邮件。确认后系统会将“${actionLabel}”标记为未执行，允许使用原执行键重试。`
    if (!window.confirm(prompt)) return

    setReconcilingOutlookExecutionId(execution.id)
    try {
      const verification = applied
        ? execution.actionId === 'outlook.create_draft' ? 'draft_found' : 'sent_item_found'
        : 'not_found'
      await reconcileOutlookActionExecution(
        connection.id,
        execution.id,
        applied ? 'confirmed_succeeded' : 'confirmed_not_applied',
        verification,
      )
      setOutlookExecutionsByConnectionId((current) => ({
        ...current,
        [connection.id]: (current[connection.id] || []).filter((item) => item.id !== execution.id),
      }))
      setConnectionFeedback((current) => ({
        ...current,
        [connection.id]: applied ? '已核销为远端执行成功' : '已确认远端未执行，可使用原执行键重试',
      }))
    } catch (error) {
      setConnectionFeedback((current) => ({
        ...current,
        [connection.id]: error instanceof Error ? error.message : 'Outlook 写入核销失败',
      }))
    } finally {
      setReconcilingOutlookExecutionId('')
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

  function renderProviderConnections(provider: NativeIntegrationProvider) {
    if (expandedConnectionProvider !== provider) return null
    const providerConnections = connections.filter((connection) => connection.provider === provider)
    return <div className="marketplaceInlineConnections">
      {providerConnections.length === 0 ? <div className="marketplaceConnectionEmpty">还没有连接，完成应用配置后即可建立连接。</div> : null}
      {providerConnections.map((connection) => {
        const pending = changingConnectionId === connection.id
        const acceptancePending = acceptanceConnectionId === connection.id
        const acceptance = acceptanceByConnectionId[connection.id]
        const outlookExecutions = outlookExecutionsByConnectionId[connection.id] || []
        const outlookExecutionsPending = loadingOutlookExecutionsConnectionId === connection.id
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
            {connection.provider === 'outlook' ? <button className="ghostButton" disabled={pending || outlookExecutionsPending} onClick={() => void loadOutlookActionExecutions(connection.id)} type="button">{outlookExecutionsPending ? '加载中…' : '待核销写入'}</button> : null}
            <button className="ghostButton" disabled={pending} onClick={() => void handleConnectionRefresh(connection)} type="button">{pending ? '验证中…' : '验证'}</button>
            <button className="ghostButton danger" disabled={pending} onClick={() => void handleConnectionDisconnect(connection)} type="button">断开</button>
          </div>
          {acceptance ? <section className={`marketplaceAcceptanceReport ${acceptance.status}`} aria-label={`${connection.displayName} 租户验收报告`}>
            <header><strong>真实租户验收 · {acceptance.status === 'passed' ? '通过' : '未通过'}</strong><time>{new Date(acceptance.checkedAt).toLocaleString()}</time></header>
            <div>{acceptance.checks.map((check) => <span className={`marketplaceAcceptanceCheck ${check.status}`} key={check.id}><b>{check.status === 'passed' ? '通过' : check.status === 'failed' ? '失败' : '跳过'}</b>{check.label}：{check.message}</span>)}</div>
          </section> : null}
          {outlookExecutions.length ? <section className="marketplaceReconciliationReport" aria-label={`${connection.displayName} 待人工核销写入`}>
            <header><strong>Outlook 待人工核销 · {outlookExecutions.length} 条</strong></header>
            <p>请先人工检查草稿箱或已发送；此处不展示收件人、主题、正文和执行键。</p>
            <div>{outlookExecutions.map((execution) => {
              const actionLabel = execution.actionId === 'outlook.create_draft' ? '创建草稿' : '发送邮件'
              const executionPending = reconcilingOutlookExecutionId === execution.id
              return <article className="marketplaceReconciliationItem" key={execution.id}>
                <div><b>{actionLabel}</b><span>{execution.status === 'uncertain' ? '远端结果不确定' : '执行中断待确认'} · 尝试 {execution.attemptCount} 次</span><time>{new Date(execution.updatedAt).toLocaleString()}</time></div>
                {execution.canReconcile ? <div className="marketplaceReconciliationActions">
                  <button className="ghostButton" disabled={Boolean(reconcilingOutlookExecutionId)} onClick={() => void handleOutlookExecutionReconciliation(connection, execution, true)} type="button">{executionPending ? '提交中…' : '确认已执行'}</button>
                  <button className="ghostButton danger" disabled={Boolean(reconcilingOutlookExecutionId)} onClick={() => void handleOutlookExecutionReconciliation(connection, execution, false)} type="button">确认未执行</button>
                </div> : <small>保护期内不可核销{execution.reconcileAfter ? `，请于 ${new Date(execution.reconcileAfter).toLocaleString()} 后重试` : ''}</small>}
              </article>
            })}</div>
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
                            <span>{plugin.actionCount} 个{plugin.runtimeReady ? '可用' : '规划'}动作</span>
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
                      const provider = plugin.id as IntegrationProvider
                      const config = providerConfigByProvider.get(provider)
                      const setup = setupStatusByPlugin.get(plugin.id)
                      const runtimeReady = setup?.runtimeReady ?? config?.runtimeReady ?? plugin.runtimeReady
                      const nativeProvider = runtimeReady ? provider as NativeIntegrationProvider : null
                      const providerConnections = nativeProvider ? connections.filter((connection) => connection.provider === nativeProvider) : []
                      const activeConnectionCount = setup?.activeConnectionCount ?? providerConnections.filter((connection) => connection.status === 'active').length
                      const reauthConnectionCount = setup?.reauthConnectionCount ?? providerConnections.filter((connection) => connection.status === 'reauth_required').length
                      const configured = setup?.configured ?? config?.configured ?? false
                      return (
                        <article className="marketplaceInstallation" key={installation.id}>
                           <span className={`marketplacePluginIcon icon-${plugin.id}`}><IntegrationBrandIcon iconKey={plugin.iconKey} pluginId={plugin.id} size={32} /></span>
                          <div className="marketplaceInstallationCopy">
                            <h2>{plugin.name}</h2>
                            <div className="marketplaceSetupChecklist" aria-label={`${plugin.name} 配置进度`}>
                              <span className="done">✓ 安装</span>
                              <span className={configured ? 'done' : 'pending'}>{configured ? '✓ 应用已配置' : '应用待配置'}</span>
                              <span className={runtimeReady && activeConnectionCount ? 'done' : 'pending'}>
                                {runtimeReady
                                  ? activeConnectionCount
                                    ? `✓ 已连接 ${activeConnectionCount}`
                                    : reauthConnectionCount
                                      ? `${reauthConnectionCount} 个连接需重连`
                                      : '账号待连接'
                                  : '运行连接待接入'}
                              </span>
                            </div>
                            <p>
                              {installation.updateAvailable
                                ? `v${installation.version} → v${installation.latestVersion} · 有可用更新`
                                : installation.enabled
                                  ? `v${installation.version} · 官方插件已安装`
                                  : `v${installation.version} · 插件已停用`}
                              {' · '}
                              {installation.releaseSignatureStatus === 'verified' ? '发布签名已验证' : '发布签名异常'}
                            </p>
                          </div>
                          <span className={`marketplaceStatus ${installation.status}`}>{installationStatusLabels[installation.status]}</span>
                            <div className="marketplaceInstallationActions">
                              <button className="ghostButton primaryAction" disabled={pending} onClick={() => openPluginSetup(plugin)} type="button">
                                {configured ? '应用设置' : '配置应用'}
                              </button>
                              <div className="marketplaceInstallationLifecycle">
                                {installation.updateAvailable ? (
                                  <button className="ghostButton marketplaceUpgradeButton" disabled={pending} onClick={() => void handleOpenUpgrade(installation)} type="button">
                                    升级至 v{installation.latestVersion}
                                  </button>
                                ) : null}
                                {installation.rollbackAvailable && installation.rollbackTargetVersion ? (
                                  <button className="ghostButton" disabled={pending} onClick={() => void handleOpenRollback(installation)} type="button">
                                    回滚至 v{installation.rollbackTargetVersion}
                                  </button>
                                ) : null}
                                <button className="ghostButton" disabled={pending} onClick={() => void handleToggleReleaseOperations(installation.id)} type="button">
                                  {expandedReleaseOperationsId === installation.id ? '收起发布记录' : '发布记录'}
                                </button>
                                <button className="ghostButton" disabled={pending} onClick={() => handleInstallationEnabled(installation, !installation.enabled)} type="button">
                                  {installation.enabled ? '停用' : '启用'}
                                </button>
                                <button className="ghostButton danger" disabled={pending} onClick={() => handleUninstall(installation)} type="button">卸载</button>
                              </div>
                            </div>
                            {expandedReleaseOperationsId === installation.id ? (
                              <section aria-label="发布操作记录" aria-live="polite" className="marketplaceReleaseOperations">
                                <div className="marketplaceReleaseOperationsHeader">
                                  <div>
                                    <strong>发布操作记录</strong>
                                    <span>仅展示版本、状态和脱敏恢复原因</span>
                                  </div>
                                  <button className="ghostButton" disabled={loadingReleaseOperationsId === installation.id} onClick={() => void refreshReleaseOperations(installation.id)} type="button">
                                    {loadingReleaseOperationsId === installation.id ? '刷新中…' : '刷新'}
                                  </button>
                                </div>
                                {loadingReleaseOperationsId === installation.id && !releaseOperationsByInstallationId[installation.id] ? (
                                  <p className="marketplaceReleaseOperationsEmpty">正在读取发布记录…</p>
                                ) : (releaseOperationsByInstallationId[installation.id] || []).length ? (
                                  <ul className="marketplaceReleaseOperationsList">
                                    {(releaseOperationsByInstallationId[installation.id] || []).map((operation) => {
                                      const presentation = releaseOperationStatus(operation)
                                      return (
                                        <li key={operation.id}>
                                          <div className="marketplaceReleaseOperationSummary">
                                            <div>
                                              <strong>{operation.operationType === 'upgrade' ? '升级' : '回滚'} v{operation.fromVersion} → v{operation.targetVersion}</strong>
                                              <span>{new Date(operation.createdAt).toLocaleString('zh-CN')}</span>
                                            </div>
                                            <span className={`marketplaceReleaseOperationStatus ${presentation.tone}`}>{presentation.label}</span>
                                          </div>
                                          {operation.errorCode ? (
                                            <p>{releaseOperationErrorLabels[operation.errorCode] || '操作失败，请重新审阅后重试'}</p>
                                          ) : presentation.label === '执行中断待复核' ? (
                                            <p>服务中断或执行超时，请先核对当前安装版本，再重新获取预览。</p>
                                          ) : null}
                                        </li>
                                      )
                                    })}
                                  </ul>
                                ) : (
                                  <p className="marketplaceReleaseOperationsEmpty">暂无升级或回滚操作记录。</p>
                                )}
                              </section>
                            ) : null}
                            {nativeProvider ? (
                              <div className="marketplaceInstallationConnections">
                                <div className="marketplaceInstallationConnectionSummary">
                                  <div>
                                    <strong>应用连接</strong>
                                    <span>{configured ? (activeConnectionCount ? `已连接 ${activeConnectionCount} 个账号` : reauthConnectionCount ? `${reauthConnectionCount} 个连接需要重新验证` : '应用已配置，等待建立连接') : '先完成应用配置，再建立账号连接'}</span>
                                  </div>
                                  <div className="marketplaceInstallationConnectionActions">
                                    {nativeProvider === 'gmail' && configured ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={startingGmailAuthorization} onClick={handleGmailAuthorization} type="button">{startingGmailAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 Gmail 账号' : '连接 Gmail'}</button>
                                    ) : null}
                                    {nativeProvider === 'google-calendar' && configured ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={startingGoogleCalendarAuthorization} onClick={handleGoogleCalendarAuthorization} type="button">{startingGoogleCalendarAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加日历账号' : '连接 Google 日历'}</button>
                                    ) : null}
                                    {nativeProvider === 'outlook' && configured ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={startingOutlookAuthorization} onClick={handleOutlookAuthorization} type="button">{startingOutlookAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 Outlook 账号' : '连接 Outlook'}</button>
                                    ) : null}
                                    {nativeProvider === 'github' && configured ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={startingGitHubAuthorization} onClick={handleGitHubAuthorization} type="button">{startingGitHubAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 GitHub 账号' : '连接 GitHub MCP'}</button>
                                    ) : null}
                                    {nativeProvider === 'notion' && configured ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={startingNotionAuthorization} onClick={handleNotionAuthorization} type="button">{startingNotionAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 Notion 工作区' : '连接 Notion MCP'}</button>
                                    ) : null}
                                    {nativeProvider !== 'gmail' && nativeProvider !== 'google-calendar' && nativeProvider !== 'outlook' && nativeProvider !== 'github' && nativeProvider !== 'notion' && configured && !activeConnectionCount ? (
                                      <button className="ghostButton primaryAction marketplaceConnectAction" disabled={Boolean(connectingProvider) || Boolean(acceptanceConnectionId)} onClick={() => void handleWorkspaceConnection(nativeProvider)} type="button">{connectingProvider === nativeProvider ? '正在连接并验收…' : '连接并验收'}</button>
                                    ) : null}
                                    <button aria-expanded={expandedConnectionProvider === nativeProvider} className="ghostButton marketplaceConnectionToggle" onClick={() => setExpandedConnectionProvider(expandedConnectionProvider === nativeProvider ? null : nativeProvider)} type="button">
                                      {activeConnectionCount ? `管理连接（${activeConnectionCount}）` : '查看连接'} <ChevronDown className={expandedConnectionProvider === provider ? 'rotated' : ''} size={16} />
                                    </button>
                                  </div>
                                </div>
                                {expandedConnectionProvider === nativeProvider ? renderProviderConnections(nativeProvider) : null}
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

        {rollbackPreview ? (
          <div className="marketplaceModalBackdrop" onMouseDown={() => { if (!changingInstallationId) setRollbackPreview(null) }} role="presentation">
            <section aria-label="插件回滚审阅" aria-modal="true" className="marketplaceProviderModal marketplaceUpgradeModal" onMouseDown={(event) => event.stopPropagation()} role="dialog">
              <header className="marketplaceProviderFormHeader">
                <div>
                  <p>签名版本回滚审阅</p>
                  <h2>{catalog?.items.find((item) => item.id === rollbackPreview.pluginId)?.name || rollbackPreview.pluginId}</h2>
                </div>
                <button aria-label="关闭回滚审阅" className="marketplaceCardAction" disabled={Boolean(changingInstallationId)} onClick={() => setRollbackPreview(null)} title="关闭" type="button"><X size={19} /></button>
              </header>
              <div className="marketplaceUpgradeVersions">
                <span><small>当前版本</small><strong>v{rollbackPreview.currentVersion}</strong></span>
                <span aria-hidden="true">→</span>
                <span><small>回滚版本</small><strong>v{rollbackPreview.targetVersion}</strong></span>
              </div>
              <div className="marketplaceUpgradeWarning">回滚会停用目标版本中不存在的动作；已发布工作流不会被自动改写，请审阅受影响资源。</div>
              <section className="marketplaceUpgradeSection">
                <h3>受影响资源</h3>
                <div className="marketplaceUpgradeImpact">
                  <span><b>{rollbackPreview.impact.connectionCount}</b>连接</span>
                  <span><b>{rollbackPreview.impact.enabledActionCount}</b>已启用动作</span>
                  <span><b>{rollbackPreview.impact.workflowCount}</b>工作流</span>
                </div>
                {rollbackPreview.impact.resources.length ? (
                  <ul className="marketplaceUpgradeResourceList">
                    {rollbackPreview.impact.resources.slice(0, 6).map((resource) => <li key={`${resource.resourceType}:${resource.resourceId}`}><strong>{resource.name}</strong><span>{resource.detail}</span></li>)}
                    {rollbackPreview.impact.resources.length > 6 ? <li>另有 {rollbackPreview.impact.resources.length - 6} 项资源</li> : null}
                  </ul>
                ) : <p>当前未发现依赖此插件的连接、动作或工作流。</p>}
              </section>
              <section className="marketplaceUpgradeSection">
                <h3>回滚差异</h3>
                <div className="marketplaceUpgradeDiffGrid">
                  <div><strong>将停用动作</strong><span>{rollbackPreview.diff.removedActions.join('、') || '无'}</span></div>
                  <div><strong>移除权限</strong><span>{rollbackPreview.diff.removedPermissions.join('、') || '无'}</span></div>
                  <div><strong>移除数据范围</strong><span>{rollbackPreview.diff.removedDataClassifications.join('、') || '无'}</span></div>
                  <div><strong>签名校验</strong><span>当前版本与目标版本均已通过 Ed25519 验证</span></div>
                </div>
              </section>
              <div className="marketplaceProviderFormActions">
                <button className="ghostButton" disabled={Boolean(changingInstallationId)} onClick={() => setRollbackPreview(null)} type="button">取消</button>
                <button className="marketplaceInstallButton" disabled={!rollbackPreview.rollbackAvailable || Boolean(changingInstallationId)} onClick={() => void handleConfirmRollback()} type="button">{changingInstallationId ? '回滚中…' : '确认回滚'}</button>
              </div>
            </section>
          </div>
        ) : null}
        {upgradePreview ? (
          <div className="marketplaceModalBackdrop" onMouseDown={() => { if (!changingInstallationId) setUpgradePreview(null) }} role="presentation">
            <section aria-label="插件升级审阅" aria-modal="true" className="marketplaceProviderModal marketplaceUpgradeModal" onMouseDown={(event) => event.stopPropagation()} role="dialog">
              <header className="marketplaceProviderFormHeader">
                <div>
                  <p>升级前审阅</p>
                  <h2>{catalog?.items.find((item) => item.id === upgradePreview.pluginId)?.name || upgradePreview.pluginId}</h2>
                </div>
                <button aria-label="关闭升级审阅" className="marketplaceCardAction" disabled={Boolean(changingInstallationId)} onClick={() => setUpgradePreview(null)} title="关闭" type="button"><X size={19} /></button>
              </header>
              <div className="marketplaceUpgradeVersions">
                <span><small>当前版本</small><strong>v{upgradePreview.currentVersion}</strong></span>
                <span aria-hidden="true">→</span>
                <span><small>目标版本</small><strong>v{upgradePreview.targetVersion}</strong></span>
              </div>
              {!upgradePreview.diff.baselineAvailable ? <div className="marketplaceUpgradeWarning">当前版本缺少可信发布快照，无法完整计算差异，本次升级按高风险处理。</div> : null}
              {upgradePreview.diff.riskLevel === 'high' ? <div className="marketplaceUpgradeWarning">新版本新增动作、权限或数据访问范围，请确认后再升级。</div> : null}
              <section className="marketplaceUpgradeSection">
                <h3>受影响资源</h3>
                <div className="marketplaceUpgradeImpact">
                  <span><b>{upgradePreview.impact.connectionCount}</b>连接</span>
                  <span><b>{upgradePreview.impact.enabledActionCount}</b>已启用动作</span>
                  <span><b>{upgradePreview.impact.workflowCount}</b>工作流</span>
                </div>
                {upgradePreview.impact.resources.length ? (
                  <ul className="marketplaceUpgradeResourceList">
                    {upgradePreview.impact.resources.slice(0, 6).map((resource) => <li key={`${resource.resourceType}:${resource.resourceId}`}><strong>{resource.name}</strong><span>{resource.detail}</span></li>)}
                    {upgradePreview.impact.resources.length > 6 ? <li>另有 {upgradePreview.impact.resources.length - 6} 项资源</li> : null}
                  </ul>
                ) : <p>当前未发现依赖此插件的连接、动作或工作流。</p>}
              </section>
              <section className="marketplaceUpgradeSection">
                <h3>版本差异</h3>
                <div className="marketplaceUpgradeDiffGrid">
                  <div><strong>新增动作</strong><span>{upgradePreview.diff.addedActions.length ? upgradePreview.diff.addedActions.join('、') : '无'}</span></div>
                  <div><strong>新增权限</strong><span>{upgradePreview.diff.addedPermissions.length ? upgradePreview.diff.addedPermissions.join('、') : '无'}</span></div>
                  <div><strong>新增数据范围</strong><span>{upgradePreview.diff.addedDataClassifications.length ? upgradePreview.diff.addedDataClassifications.join('、') : '无'}</span></div>
                  <div><strong>移除内容</strong><span>{[...upgradePreview.diff.removedActions, ...upgradePreview.diff.removedPermissions, ...upgradePreview.diff.removedDataClassifications].join('、') || '无'}</span></div>
                </div>
              </section>
              {upgradePreview.diff.releaseNotes.length ? <section className="marketplaceUpgradeSection"><h3>发布说明</h3><ul>{upgradePreview.diff.releaseNotes.map((note) => <li key={note}>{note}</li>)}</ul></section> : null}
              {!upgradePreview.updateAvailable ? <div className="marketplaceUpgradeCurrent">当前已是目录中的最新版本。</div> : null}
              <div className="marketplaceProviderFormActions">
                <button className="ghostButton" disabled={Boolean(changingInstallationId)} onClick={() => setUpgradePreview(null)} type="button">取消</button>
                <button className="marketplaceInstallButton" disabled={!upgradePreview.updateAvailable || Boolean(changingInstallationId)} onClick={() => void handleConfirmUpgrade()} type="button">{changingInstallationId ? '升级中…' : '确认升级'}</button>
              </div>
            </section>
          </div>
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
              {activeProviderConfig ? (
                <>
                  <section className="marketplaceProviderGuide">
                    <strong>配置前准备</strong>
                    <p>{activeProviderConfig.summary}</p>
                    <div className="marketplaceProviderGuideFields">
                      需要填写：{activeProviderConfig.credentialFields.map((field) => field.label).join('、')}
                    </div>
                    <ol>{activeProviderConfig.setupSteps.map((step) => <li key={step}>{step}</li>)}</ol>
                    {configuringProvider === 'gmail' || configuringProvider === 'google-calendar' ? <p className="marketplaceCallbackHint">Google OAuth 回调地址：<code>{typeof window !== 'undefined' ? `${window.location.origin}/api/v1/integrations/oauth/${configuringProvider}/callback` : `/api/v1/integrations/oauth/${configuringProvider}/callback`}</code></p> : null}
                    {configuringProvider === 'outlook' ? <p className="marketplaceCallbackHint">Microsoft OAuth 回调地址：<code>{typeof window !== 'undefined' ? `${window.location.origin}/api/v1/integrations/oauth/outlook/callback` : '/api/v1/integrations/oauth/outlook/callback'}</code></p> : null}
                    {configuringProvider === 'github' ? <p className="marketplaceCallbackHint">GitHub OAuth 回调地址：<code>{typeof window !== 'undefined' ? `${window.location.origin}/api/v1/integrations/oauth/github/callback` : '/api/v1/integrations/oauth/github/callback'}</code></p> : null}
                  </section>
                  {activeProviderConfig.credentialFields.map((field) => (
                    <label key={field.key}>
                      <span>{field.label}</span>
                      <input
                        autoComplete={field.secret ? 'new-password' : 'off'}
                        onChange={(event) => setProviderForm((current) => ({
                          ...current,
                          credentials: { ...current.credentials, [field.key]: event.target.value },
                        }))}
                        placeholder={activeProviderConfig.configured ? '留空则保留已保存值' : field.placeholder}
                        required={field.required && !activeProviderConfig.configured}
                        type={field.secret ? 'password' : 'text'}
                        value={providerForm.credentials[field.key] || ''}
                      />
                    </label>
                  ))}
                  <label>
                    <span>授权模式</span>
                    <select disabled value={providerForm.authorizationMode}>
                      <option value={activeProviderConfig.authorizationMode}>{authorizationModeLabels[activeProviderConfig.authorizationMode]}</option>
                    </select>
                  </label>
                  {!activeProviderConfig.runtimeReady ? (
                    <div className="marketplaceDetailNotice">
                      <Clock3 size={16} /> 本次仅加密保存应用配置；运行连接和动作将在对应 MCP / Connector 接入后开放。
                    </div>
                  ) : null}
                </>
              ) : <div className="marketplaceProviderGuide">正在读取配置字段…</div>}
              {providerConfigsError ? <div className="marketplaceInlineError" role="alert">{providerConfigsError}</div> : null}
              <div className="marketplaceProviderFormActions">
                <button className="ghostButton" onClick={() => setConfiguringProvider(null)} type="button">取消</button>
                <button className="marketplaceInstallButton" disabled={savingProvider || !activeProviderConfig} type="submit">{savingProvider ? '保存中…' : '保存配置'}</button>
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
                <div><strong>{selectedPlugin.actionCount}</strong><span>{selectedPlugin.runtimeReady ? '可用动作' : '规划动作'}</span></div>
                <div><strong>{riskLabels[selectedPlugin.riskLevel]}</strong><span>安全策略</span></div>
              </div>
              {selectedPlugin.features.length ? <section className="marketplaceDetailSectionChinese"><h3>你可以用它</h3><ul>{selectedPlugin.features.map((feature) => <li key={feature}>{feature}</li>)}</ul></section> : null}
              {selectedPlugin.requirements.length ? <section className="marketplaceDetailSectionChinese"><h3>配置前准备</h3><ul>{selectedPlugin.requirements.map((requirement) => <li key={requirement}>{requirement}</li>)}</ul></section> : null}
              {selectedPlugin.setupSteps.length ? <section className="marketplaceDetailSectionChinese"><h3>安装与配置</h3><ol>{selectedPlugin.setupSteps.map((step) => <li key={step}>{step}</li>)}</ol></section> : null}
              {!selectedPlugin.runtimeReady ? (
                <div className="marketplaceDetailNotice"><Clock3 size={16} /> 当前支持安全保存应用配置；运行连接和动作仍待 MCP / Connector 接入。</div>
              ) : null}
              {installationByPlugin.get(selectedPlugin.id as IntegrationInstallation['pluginId']) ? (
                <div className="marketplaceDetailActions">
                  <div className="marketplaceDetailNotice"><ShieldCheck size={16} /> 已安装。应用凭据只在服务端加密保存，不返回明文。</div>
                  <button className="marketplaceInstallButton" onClick={() => openPluginSetup(selectedPlugin)} type="button">配置应用</button>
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
