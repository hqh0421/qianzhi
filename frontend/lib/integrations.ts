import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'

export type IntegrationCatalogSource = 'official' | 'verified' | 'community' | 'workspace'
export type IntegrationCatalogAvailability = 'available' | 'planned'

export interface IntegrationCatalogItem {
  id: string
  version: string
  name: string
  publisher: string
  description: string
  category: string
  source: IntegrationCatalogSource
  iconKey: string
  componentTypes: Array<'connector' | 'mcp' | 'skill'>
  actionCount: number
  availability: IntegrationCatalogAvailability
  riskLevel: 'read' | 'write' | 'external'
  detailUrl: string
  tags: string[]
  installCount: number
  requirements: string[]
  features: string[]
  setupSteps: string[]
  deprecated: boolean
  configurationAvailable: boolean
  runtimeReady: boolean
}

export interface IntegrationCatalogResponse {
  items: IntegrationCatalogItem[]
  totalCount: number
  categories: string[]
  sources: IntegrationCatalogSource[]
}

export type IntegrationInstallationStatus = 'configuration_required' | 'disabled'

export interface IntegrationInstallation {
  id: string
  workspaceId: string
  pluginId: string
  version: string
  latestVersion: string
  updateAvailable: boolean
  rollbackAvailable: boolean
  rollbackTargetVersion: string | null
  releaseSignatureStatus: 'verified' | 'invalid'
  releaseManifestSha256: string | null
  status: IntegrationInstallationStatus
  enabled: boolean
  installedBy: string | null
  createdAt: string
  updatedAt: string
}

export interface IntegrationAffectedResource {
  resourceType: 'connection' | 'action_binding' | 'workflow'
  resourceId: string
  name: string
  detail: string
}

export interface IntegrationInstallationImpact {
  installationId: string
  pluginId: string
  connectionCount: number
  enabledActionCount: number
  workflowCount: number
  resources: IntegrationAffectedResource[]
  impactHash: string
}

export interface IntegrationUpgradePreview {
  installationId: string
  pluginId: string
  currentVersion: string
  targetVersion: string
  updateAvailable: boolean
  diff: {
    baselineAvailable: boolean
    addedActions: string[]
    removedActions: string[]
    addedPermissions: string[]
    removedPermissions: string[]
    addedDataClassifications: string[]
    removedDataClassifications: string[]
    releaseNotes: string[]
    riskLevel: 'none' | 'low' | 'high'
    reviewRequired: boolean
  }
  impact: IntegrationInstallationImpact
}

export interface IntegrationRollbackPreview {
  installationId: string
  pluginId: string
  currentVersion: string
  targetVersion: string
  rollbackAvailable: boolean
  diff: IntegrationUpgradePreview['diff']
  impact: IntegrationInstallationImpact
}

export interface IntegrationReleaseOperation {
  id: string
  installationId: string
  pluginId: string
  operationType: 'upgrade' | 'rollback'
  status: 'in_progress' | 'succeeded' | 'failed'
  fromVersion: string
  targetVersion: string
  impactHash: string
  errorCode: string
  recoveryAction: 'wait' | 'none' | 'review_and_retry'
  createdAt: string
  updatedAt: string
}
export type NativeIntegrationProvider = 'gmail' | 'google-calendar' | 'outlook' | 'github' | 'notion' | 'feishu' | 'dingtalk'
export type IntegrationProvider =
  | NativeIntegrationProvider
  | 'wecom'
  | 'wechat'
  | 'slack'
  | 'microsoft-teams'
export type IntegrationAuthorizationMode = 'user_oauth' | 'workspace_app' | 'api_key' | 'webhook'

export interface IntegrationCredentialField {
  key: string
  label: string
  secret: boolean
  required: boolean
  placeholder: string
}
export interface IntegrationActionTrace {
  id: string
  connectionId: string
  actorUserId: string | null
  provider: string
  actionId: string
  toolName: string
  status: 'succeeded' | 'failed'
  durationMs: number
  errorCode: string
  version: string
  source: string
  summary: string
  createdAt: string
}

export interface IntegrationActionTraceResponse {
  items: IntegrationActionTrace[]
  summary: { total: number; succeeded: number; failed: number; successRate: number; averageDurationMs: number }
}

export interface IntegrationProviderConfigOverview {
  provider: IntegrationProvider
  name: string
  configured: boolean
  authorizationMode: IntegrationAuthorizationMode
  enabled: boolean
  credentialFields: IntegrationCredentialField[]
  summary: string
  setupSteps: string[]
  runtimeReady: boolean
  runtimeKind: 'native_connector' | 'configuration_only'
}

export type IntegrationSetupStatus = 'not_installed' | 'disabled' | 'ready' | 'needs_configuration' | 'needs_connection' | 'reauth_required' | 'connected' | 'configuration_saved'

export interface IntegrationSetupStatusItem {
  pluginId: string
  installed: boolean
  enabled: boolean
  version: string | null
  configured: boolean
  connectionCount: number
  activeConnectionCount: number
  reauthConnectionCount: number
  status: IntegrationSetupStatus
  runtimeReady: boolean
  runtimeKind: 'native_connector' | 'configuration_only'
}

export interface IntegrationConnection {
  id: string
  provider: NativeIntegrationProvider
  authMode: IntegrationAuthorizationMode
  displayName: string
  status: 'active' | 'reauth_required' | 'revoked'
  grantedScopes: string[]
  expiresAt: string | null
  lastVerifiedAt: string | null
  createdAt: string
  updatedAt: string
}

export interface IntegrationAcceptanceCheck {
  id: string
  label: string
  status: 'passed' | 'failed' | 'skipped'
  message: string
}

export interface IntegrationAcceptanceResponse {
  connectionId: string
  provider: NativeIntegrationProvider
  status: 'passed' | 'failed'
  checkedAt: string
  checks: IntegrationAcceptanceCheck[]
}

export interface IntegrationActionExecution {
  id: string
  connectionId: string
  actionId: 'outlook.create_draft' | 'outlook.send_message'
  status: 'in_progress' | 'uncertain' | 'succeeded' | 'failed'
  attemptCount: number
  errorCode: string
  canReconcile: boolean
  reconcileAfter: string | null
  createdAt: string
  updatedAt: string
}

export type IntegrationActionId =
  | 'gmail.search_messages'
  | 'gmail.read_message'
  | 'gmail.create_draft'
  | 'gmail.send_message'
  | 'google-calendar.list_events'
  | 'google-calendar.find_free_time'
  | 'google-calendar.create_event'
  | 'google-calendar.update_event'
  | 'outlook.search_messages'
  | 'outlook.read_message'
  | 'outlook.create_draft'
  | 'outlook.send_message'
  | 'github.get_me'
  | 'github.search_repositories'
  | 'github.get_file_contents'
  | 'github.list_issues'
  | 'notion.get_self'
  | 'notion.search'
  | 'notion.fetch'
  | 'feishu.send_message'
  | 'feishu.bitable.list_records'
  | 'feishu.bitable.create_record'
  | 'feishu.bitable.update_record'
  | 'feishu.docs.read'
  | 'dingtalk.send_group_message'
  | 'dingtalk.create_todo'

export interface IntegrationActionBinding {
  id: string
  connectionId: string
  actionId: IntegrationActionId
  enabled: boolean
  exposed: boolean
  approvalMode: 'not_required' | 'always'
  createdAt: string
  updatedAt: string
}

export interface GmailMessageSummary {
  id: string
  threadId: string
  from: string
  to: string
  subject: string
  date: string
  snippet: string
  labelIds: string[]
}

export interface GmailMessageListResponse {
  messages: GmailMessageSummary[]
  nextPageToken: string | null
  resultSizeEstimate: number
}

export interface GmailMessageDetail extends GmailMessageSummary {
  bodyText: string
  bodyTruncated: boolean
}

export function listIntegrationCatalog(params: {
  query?: string
  category?: string
  source?: IntegrationCatalogSource
} = {}) {
  const searchParams = new URLSearchParams()
  if (params.query) searchParams.set('query', params.query)
  if (params.category) searchParams.set('category', params.category)
  if (params.source) searchParams.set('source', params.source)
  const suffix = searchParams.size ? `?${searchParams.toString()}` : ''
  return apiGet<IntegrationCatalogResponse>(`/integrations/catalog${suffix}`)
}

export function listIntegrationInstallations() {
  return apiGet<IntegrationInstallation[]>('/integrations/installations')
}

export function installIntegration(pluginId: string) {
  return apiPost<IntegrationInstallation>('/integrations/installations', { pluginId })
}

export function updateIntegrationInstallation(installationId: string, enabled: boolean) {
  return apiPatch<IntegrationInstallation>(`/integrations/installations/${installationId}`, { enabled })
}

export function getIntegrationInstallationImpact(installationId: string) {
  return apiGet<IntegrationInstallationImpact>(`/integrations/installations/${installationId}/impact`)
}

export function getIntegrationUpgradePreview(installationId: string) {
  return apiGet<IntegrationUpgradePreview>(`/integrations/installations/${installationId}/upgrade-preview`)
}

export function upgradeIntegration(installationId: string, preview: IntegrationUpgradePreview) {
  return apiPost<IntegrationInstallation>(`/integrations/installations/${installationId}/upgrade`, {
    expectedCurrentVersion: preview.currentVersion,
    targetVersion: preview.targetVersion,
    expectedImpactHash: preview.impact.impactHash,
    confirmed: true,
  })
}

export function getIntegrationRollbackPreview(installationId: string, targetVersion?: string) {
  const suffix = targetVersion ? `?targetVersion=${encodeURIComponent(targetVersion)}` : ''
  return apiGet<IntegrationRollbackPreview>(`/integrations/installations/${installationId}/rollback-preview${suffix}`)
}

export function rollbackIntegration(installationId: string, preview: IntegrationRollbackPreview) {
  return apiPost<IntegrationInstallation>(`/integrations/installations/${installationId}/rollback`, {
    expectedCurrentVersion: preview.currentVersion,
    targetVersion: preview.targetVersion,
    expectedImpactHash: preview.impact.impactHash,
    confirmed: true,
  })
}


export function listIntegrationReleaseOperations(installationId: string, limit = 20) {
  const boundedLimit = Math.max(1, Math.min(limit, 50))
  return apiGet<IntegrationReleaseOperation[]>(
    `/integrations/installations/${installationId}/release-operations?limit=${boundedLimit}`,
  )
}
export function uninstallIntegration(installationId: string, impactHash?: string) {
  const searchParams = new URLSearchParams()
  if (impactHash) {
    searchParams.set('confirmImpact', 'true')
    searchParams.set('expectedImpactHash', impactHash)
  }
  const suffix = searchParams.size ? `?${searchParams.toString()}` : ''
  return apiDelete<{ ok: boolean; id: string }>(`/integrations/installations/${installationId}${suffix}`)
}
export function listIntegrationActionTraces(filters: { search?: string; provider?: string; status?: string } = {}) {
  const params = new URLSearchParams()
  if (filters.search) params.set('search', filters.search)
  if (filters.provider) params.set('provider', filters.provider)
  if (filters.status) params.set('status', filters.status)
  return apiGet<IntegrationActionTraceResponse>(`/integrations/action-traces${params.size ? `?${params}` : ''}`)
}

export function listIntegrationProviderConfigs() {
  return apiGet<IntegrationProviderConfigOverview[]>('/integrations/provider-configs')
}

export function listIntegrationSetupStatus() {
  return apiGet<{ items: IntegrationSetupStatusItem[] }>('/integrations/setup-status')
}

export function saveIntegrationProviderConfig(
  provider: IntegrationProvider,
  body: {
    clientId?: string
    clientSecret?: string
    credentials?: Record<string, string>
    authorizationMode: IntegrationAuthorizationMode
    enabled: boolean
  },
) {
  return apiPut<IntegrationProviderConfigOverview>(`/integrations/provider-configs/${provider}`, body)
}

export function listIntegrationConnections() {
  return apiGet<IntegrationConnection[]>('/integrations/connections')
}

export function startGmailAuthorization(displayName = '我的 Gmail') {
  return apiPost<{ authorizationUrl: string }>('/integrations/connections/gmail/authorize', { displayName })
}
export function startGoogleCalendarAuthorization(displayName = '我的 Google 日历') {
  return apiPost<{ authorizationUrl: string }>('/integrations/connections/google-calendar/authorize', { displayName })
}
export function startOutlookAuthorization(displayName = '我的 Outlook') {
  return apiPost<{ authorizationUrl: string }>('/integrations/connections/outlook/authorize', { displayName })
}
export function startGitHubAuthorization(displayName = '我的 GitHub') {
  return apiPost<{ authorizationUrl: string }>('/integrations/connections/github/authorize', { displayName })
}
export function startNotionAuthorization(displayName = '我的 Notion') {
  return apiPost<{ authorizationUrl: string }>('/integrations/connections/notion/authorize', { displayName })
}

export function connectWorkspaceIntegration(provider: Exclude<NativeIntegrationProvider, 'gmail' | 'google-calendar' | 'outlook' | 'github' | 'notion'>, displayName = '') {
  return apiPost<IntegrationConnection>(`/integrations/connections/${provider}/workspace`, { displayName })
}

export function listIntegrationActionBindings() {
  return apiGet<IntegrationActionBinding[]>('/integrations/action-bindings')
}

export function setIntegrationActionBinding(connectionId: string, actionId: IntegrationActionId, enabled: boolean) {
  return apiPut<IntegrationActionBinding>(
    `/integrations/connections/${connectionId}/actions/${actionId}`,
    { enabled },
  )
}

export function setGmailSearchMessagesBinding(connectionId: string, enabled: boolean) {
  return setIntegrationActionBinding(connectionId, 'gmail.search_messages', enabled)
}

export function setGmailReadMessageBinding(connectionId: string, enabled: boolean) {
  return setIntegrationActionBinding(connectionId, 'gmail.read_message', enabled)
}

export function refreshIntegrationConnection(connectionId: string) {
  return apiPost<IntegrationConnection>(`/integrations/connections/${connectionId}/refresh`)
}

export interface IntegrationAcceptanceProbe {
  repositoryOwner?: string
  repositoryName?: string
  repositorySearchQuery?: string
  testFilePath?: string
  ensureActionBindings?: boolean
}

export function runIntegrationAcceptance(connectionId: string, probe: IntegrationAcceptanceProbe = {}) {
  return apiPost<IntegrationAcceptanceResponse>(`/integrations/connections/${connectionId}/acceptance`, probe)
}

export function listOutlookActionExecutions(connectionId: string) {
  return apiGet<IntegrationActionExecution[]>(`/integrations/connections/${connectionId}/outlook/action-executions`)
}

export function reconcileOutlookActionExecution(
  connectionId: string,
  executionId: string,
  resolution: 'confirmed_succeeded' | 'confirmed_not_applied',
  verification: 'draft_found' | 'sent_item_found' | 'not_found',
) {
  return apiPatch<IntegrationActionExecution>(
    `/integrations/connections/${connectionId}/outlook/action-executions/${executionId}`,
    { resolution, verification },
  )
}

export function disconnectIntegrationConnection(connectionId: string) {
  return apiDelete<{ ok: boolean; id: string }>(`/integrations/connections/${connectionId}`)
}

export function listGmailMessages(connectionId: string, params: { query?: string; maxResults?: number } = {}) {
  const searchParams = new URLSearchParams()
  if (params.query) searchParams.set('query', params.query)
  if (params.maxResults) searchParams.set('maxResults', String(params.maxResults))
  const suffix = searchParams.size ? `?${searchParams.toString()}` : ''
  return apiGet<GmailMessageListResponse>(`/integrations/connections/${connectionId}/gmail/messages${suffix}`)
}

export function getGmailMessage(connectionId: string, messageId: string) {
  return apiGet<GmailMessageDetail>(`/integrations/connections/${connectionId}/gmail/messages/${encodeURIComponent(messageId)}`)
}
