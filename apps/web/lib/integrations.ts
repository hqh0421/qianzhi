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
  status: IntegrationInstallationStatus
  enabled: boolean
  installedBy: string | null
  createdAt: string
  updatedAt: string
}

export type IntegrationProvider = 'gmail' | 'feishu' | 'dingtalk'
export type IntegrationAuthorizationMode = 'user_oauth' | 'workspace_app'

export interface IntegrationProviderConfigOverview {
  provider: IntegrationProvider
  name: string
  configured: boolean
  authorizationMode: IntegrationAuthorizationMode
  enabled: boolean
}

export type IntegrationSetupStatus = 'not_installed' | 'disabled' | 'ready' | 'needs_configuration' | 'needs_connection' | 'reauth_required' | 'connected'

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
}

export interface IntegrationConnection {
  id: string
  provider: IntegrationProvider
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
  provider: IntegrationProvider
  status: 'passed' | 'failed'
  checkedAt: string
  checks: IntegrationAcceptanceCheck[]
}

export type IntegrationActionId =
  | 'gmail.search_messages'
  | 'gmail.read_message'
  | 'gmail.create_draft'
  | 'gmail.send_message'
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

export function uninstallIntegration(installationId: string) {
  return apiDelete<{ ok: boolean; id: string }>(`/integrations/installations/${installationId}`)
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
    clientId: string
    clientSecret?: string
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

export function connectWorkspaceIntegration(provider: Exclude<IntegrationProvider, 'gmail'>, displayName = '') {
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

export function runIntegrationAcceptance(connectionId: string) {
  return apiPost<IntegrationAcceptanceResponse>(`/integrations/connections/${connectionId}/acceptance`)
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
