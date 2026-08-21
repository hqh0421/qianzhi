'use client'

import { type FormEvent, useEffect, useState } from 'react'
import type { WorkspaceMcpServer } from '@/lib/agent-registry'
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
  type IntegrationCatalogItem,
  type IntegrationAuthorizationMode,
  type IntegrationReleaseOperation,
  type IntegrationActionId,
  type IntegrationInstallation,
  type IntegrationProvider,
  type NativeIntegrationProvider,
  type IntegrationUpgradePreview,
  type IntegrationRollbackPreview,
  type IntegrationProviderConfigOverview,
  type IntegrationSetupStatusItem,
  type IntegrationCatalogResponse,
  type IntegrationActionBinding,
  type IntegrationConnection,
  type IntegrationAcceptanceResponse,
  type IntegrationActionExecution,
  type GmailMessageSummary,
  type GmailMessageDetail,
} from '@/features/integrations/api/integrations'
import {
  authorizationModeLabels,
  availabilityLabels,
  componentTypeLabels,
  filterMineInstallations,
  installationStatusLabels,
  providerNames,
  riskLabels,
  type MineFilter,
  type PluginView,
  type PrimaryTab,
} from '@/features/integrations/model/integrations'

export function useIntegrationsController(workspaceId: string) {
  const [servers, setServers] = useState<WorkspaceMcpServer[]>([])
  const [primaryTab, setPrimaryTab] = useState<PrimaryTab>('plugins')
  const [pluginView, setPluginView] = useState<PluginView>('marketplace')
  const [mineQuery, setMineQuery] = useState('')
  const [mineFilter, setMineFilter] = useState<MineFilter>('all')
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
  const filteredMineInstallations = filterMineInstallations({
    installations,
    plugins: catalog?.items || [],
    setupStatuses,
    providerConfigs,
    connections,
    filter: mineFilter,
    query: mineQuery,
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


  return {
    servers,
    setServers,
    primaryTab,
    setPrimaryTab,
    pluginView,
    setPluginView,
    mineQuery,
    setMineQuery,
    mineFilter,
    setMineFilter,
    catalog,
    setCatalog,
    catalogError,
    setCatalogError,
    installations,
    setInstallations,
    installationsError,
    setInstallationsError,
    providerConfigs,
    setProviderConfigs,
    setupStatuses,
    setSetupStatuses,
    connections,
    setConnections,
    actionBindings,
    setActionBindings,
    providerConfigsError,
    setProviderConfigsError,
    loadingCatalog,
    setLoadingCatalog,
    query,
    setQuery,
    category,
    setCategory,
    selectedPlugin,
    setSelectedPlugin,
    catalogReload,
    setCatalogReload,
    changingInstallationId,
    setChangingInstallationId,
    configuringProvider,
    setConfiguringProvider,
    providerForm,
    setProviderForm,
    savingProvider,
    setSavingProvider,
    startingGmailAuthorization,
    setStartingGmailAuthorization,
    startingGoogleCalendarAuthorization,
    setStartingGoogleCalendarAuthorization,
    startingOutlookAuthorization,
    setStartingOutlookAuthorization,
    startingGitHubAuthorization,
    setStartingGitHubAuthorization,
    startingNotionAuthorization,
    setStartingNotionAuthorization,
    connectingProvider,
    setConnectingProvider,
    changingConnectionId,
    setChangingConnectionId,
    connectionFeedback,
    setConnectionFeedback,
    acceptanceByConnectionId,
    setAcceptanceByConnectionId,
    outlookExecutionsByConnectionId,
    setOutlookExecutionsByConnectionId,
    loadingOutlookExecutionsConnectionId,
    setLoadingOutlookExecutionsConnectionId,
    reconcilingOutlookExecutionId,
    setReconcilingOutlookExecutionId,
    acceptanceConnectionId,
    setAcceptanceConnectionId,
    expandedConnectionProvider,
    setExpandedConnectionProvider,
    mailboxConnectionId,
    setMailboxConnectionId,
    mailboxQuery,
    setMailboxQuery,
    mailboxMessages,
    setMailboxMessages,
    mailboxMessageDetail,
    setMailboxMessageDetail,
    loadingMailboxMessage,
    setLoadingMailboxMessage,
    loadingMailbox,
    setLoadingMailbox,
    mailboxError,
    setMailboxError,
    oauthFeedback,
    setOauthFeedback,
    upgradePreview,
    setUpgradePreview,
    rollbackPreview,
    setRollbackPreview,
    releaseOperationsByInstallationId,
    setReleaseOperationsByInstallationId,
    expandedReleaseOperationsId,
    setExpandedReleaseOperationsId,
    loadingReleaseOperationsId,
    setLoadingReleaseOperationsId,
    installationByPlugin,
    setupStatusByPlugin,
    providerConfigByProvider,
    bindingByConnectionAction,
    activeProviderConfig,
    filteredMineInstallations,
    refreshSetupStatus,
    handleInstall,
    handleInstallationEnabled,
    handleOpenUpgrade,
    handleConfirmUpgrade,
    handleOpenRollback,
    handleConfirmRollback,
    refreshReleaseOperations,
    handleToggleReleaseOperations,
    handleUninstall,
    openProviderConfig,
    openPluginSetup,
    handleProviderConfigSave,
    handleGmailAuthorization,
    handleGoogleCalendarAuthorization,
    handleOutlookAuthorization,
    handleGitHubAuthorization,
    handleNotionAuthorization,
    handleActionBinding,
    handleWorkspaceConnection,
    handleConnectionRefresh,
    handleConnectionAcceptance,
    handleConnectionDisconnect,
    loadOutlookActionExecutions,
    handleOutlookExecutionReconciliation,
    loadMailbox,
    loadMailboxMessage,
    handleMailboxSearch,
  }
}