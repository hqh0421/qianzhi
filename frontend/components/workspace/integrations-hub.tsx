'use client'

import { type FormEvent, useEffect, useState } from 'react'
import {
  BookOpenText,
  BriefcaseBusiness,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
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
import { IntegrationsHeader } from '@/features/integrations/components/integrations-header'
import { PluginSubnav } from '@/features/integrations/components/plugin-subnav'
import { IntegrationBrandIcon, PluginCatalog } from '@/features/integrations/components/plugin-catalog'
import { PluginMineHeader } from '@/features/integrations/components/plugin-mine-header'
import { PluginMineEmpty, PluginMineNoMatches, PluginMineNotices } from '@/features/integrations/components/plugin-mine-feedback'
import { PluginInstallationSummary } from '@/features/integrations/components/plugin-installation-summary'
import { PluginReleaseOperations } from '@/features/integrations/components/plugin-release-operations'
import { PluginConnectionSummary } from '@/features/integrations/components/plugin-connection-summary'
import { PluginConnectionRows } from '@/features/integrations/components/plugin-connection-rows'
import { GmailMailboxDrawer } from '@/features/integrations/components/gmail-mailbox-drawer'
import { ProviderConfigModal } from '@/features/integrations/components/provider-config-modal'
import { useIntegrationsController } from '@/features/integrations/hooks/use-integrations-controller'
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
export function IntegrationsHub({ workspaceId = 'default' }: { workspaceId?: string }) {
  const {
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
  } = useIntegrationsController(workspaceId)

  return (
    <div className="integrationsRoutePage">
      <div className="integrationsShell">
        <IntegrationsHeader primaryTab={primaryTab} onPrimaryTabChange={setPrimaryTab} />

        {primaryTab === 'plugins' ? (
          <section className="marketplaceSection">
            <PluginSubnav
              category={category}
              categories={catalog?.categories || []}
              mineQuery={mineQuery}
              onCategoryChange={setCategory}
              onMarketplace={() => setPluginView('marketplace')}
              onMine={() => { setQuery(''); setCategory(''); setPluginView('mine') }}
              onMineQueryChange={setMineQuery}
              onQueryChange={setQuery}
              pluginView={pluginView}
              query={query}
            />

            <div className="marketplaceMain">
            {pluginView === 'marketplace' ? (
              <PluginCatalog
                catalog={catalog}
                catalogError={catalogError}
                installationByPlugin={installationByPlugin}
                loadingCatalog={loadingCatalog}
                onOpen={setSelectedPlugin}
                onRetry={() => setCatalogReload((value) => value + 1)}
              />
            ) : (
              <div className="marketplaceMine">
                <PluginMineHeader
                  connectedCount={connections.filter((item) => item.status === 'active').length}
                  disabledCount={installations.filter((item) => !item.enabled).length}
                  filter={mineFilter}
                  installedCount={installations.length}
                  onFilterChange={setMineFilter}
                />                <PluginMineNotices installationsError={installationsError} oauthFeedback={oauthFeedback} providerConfigsError={providerConfigsError} />
                {installations.length === 0 ? (
                  <PluginMineEmpty onBrowse={() => setPluginView('marketplace')} />

                ) : (
                  <div className="marketplaceInstallationList">
                    {filteredMineInstallations.length === 0 ? <PluginMineNoMatches /> : null}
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
                          <PluginInstallationSummary
                            activeConnectionCount={activeConnectionCount}
                            configured={configured}
                            installation={installation}
                            onConfigure={() => openPluginSetup(plugin)}
                            onRollback={() => void handleOpenRollback(installation)}
                            onToggleEnabled={() => handleInstallationEnabled(installation, !installation.enabled)}
                            onToggleReleaseOperations={() => void handleToggleReleaseOperations(installation.id)}
                            onUninstall={() => handleUninstall(installation)}
                            onUpgrade={() => void handleOpenUpgrade(installation)}
                            pending={pending}
                            plugin={plugin}
                            reauthConnectionCount={reauthConnectionCount}
                            releaseOperationsExpanded={expandedReleaseOperationsId === installation.id}
                            runtimeReady={runtimeReady}
                          />
                            {expandedReleaseOperationsId === installation.id ? (
                              <PluginReleaseOperations
                                loading={loadingReleaseOperationsId === installation.id}
                                onRefresh={() => void refreshReleaseOperations(installation.id)}
                                records={releaseOperationsByInstallationId[installation.id]}
                              />
                            ) : null}
                            {nativeProvider ? (
                              <PluginConnectionSummary
                                acceptancePending={Boolean(acceptanceConnectionId)}
                                activeConnectionCount={activeConnectionCount}
                                configured={configured}
                                connectingProvider={connectingProvider}
                                expanded={expandedConnectionProvider === nativeProvider}
                                onGmailAuthorization={handleGmailAuthorization}
                                onGitHubAuthorization={handleGitHubAuthorization}
                                onGoogleCalendarAuthorization={handleGoogleCalendarAuthorization}
                                onNotionAuthorization={handleNotionAuthorization}
                                onOutlookAuthorization={handleOutlookAuthorization}
                                onToggle={() => setExpandedConnectionProvider(expandedConnectionProvider === nativeProvider ? null : nativeProvider)}
                                onWorkspaceConnection={() => void handleWorkspaceConnection(nativeProvider as Exclude<NativeIntegrationProvider, 'gmail' | 'google-calendar' | 'outlook' | 'github' | 'notion'>)}
                                provider={nativeProvider}
                                reauthConnectionCount={reauthConnectionCount}
                                startingGmailAuthorization={startingGmailAuthorization}
                                startingGitHubAuthorization={startingGitHubAuthorization}
                                startingGoogleCalendarAuthorization={startingGoogleCalendarAuthorization}
                                startingNotionAuthorization={startingNotionAuthorization}
                                startingOutlookAuthorization={startingOutlookAuthorization}
                              >
                                {expandedConnectionProvider === nativeProvider ? (
                                  <PluginConnectionRows
                                    acceptanceByConnectionId={acceptanceByConnectionId}
                                    acceptanceConnectionId={acceptanceConnectionId}
                                    actionBindings={actionBindings}
                                    changingConnectionId={changingConnectionId}
                                    connectionFeedback={connectionFeedback}
                                    connections={connections}
                                    loadingOutlookExecutionsConnectionId={loadingOutlookExecutionsConnectionId}
                                    onAcceptance={(connection) => void handleConnectionAcceptance(connection)}
                                    onActionBinding={(connection, actionId) => void handleActionBinding(connection, actionId)}
                                    onDisconnect={(connection) => void handleConnectionDisconnect(connection)}
                                    onLoadOutlookExecutions={(connectionId) => void loadOutlookActionExecutions(connectionId)}
                                    onOpenMailbox={(connectionId) => void loadMailbox(connectionId)}
                                    onReconcile={(connection, execution, succeeded) => void handleOutlookExecutionReconciliation(connection, execution, succeeded)}
                                    onRefresh={(connection) => void handleConnectionRefresh(connection)}
                                    outlookExecutionsByConnectionId={outlookExecutionsByConnectionId}
                                    provider={nativeProvider}
                                    reconcilingOutlookExecutionId={reconcilingOutlookExecutionId}
                                  />
                                ) : null}
                              </PluginConnectionSummary>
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
              <GmailMailboxDrawer
                error={mailboxError}
                loading={loadingMailbox}
                loadingMessage={loadingMailboxMessage}
                messageDetail={mailboxMessageDetail}
                messages={mailboxMessages}
                onClose={() => { setMailboxConnectionId(''); setMailboxMessages([]); setMailboxMessageDetail(null); setMailboxError('') }}
                onQueryChange={setMailboxQuery}
                onSearch={handleMailboxSearch}
                onSelectMessage={(messageId) => void loadMailboxMessage(messageId)}
                query={mailboxQuery}
              />
            ) : null}          </>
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
          <ProviderConfigModal
            authorizationMode={providerForm.authorizationMode}
            config={activeProviderConfig || null}
            credentials={providerForm.credentials}
            error={providerConfigsError}
            onClose={() => setConfiguringProvider(null)}
            onCredentialChange={(key, value) => setProviderForm((current) => ({ ...current, credentials: { ...current.credentials, [key]: value } }))}
            onSubmit={handleProviderConfigSave}
            provider={configuringProvider}
            saving={savingProvider}
          />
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
