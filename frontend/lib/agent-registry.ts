import { ApiError, apiDelete, apiGet, apiPost, csrfHeaders } from '@/lib/api'
import { publicApiUrl } from '@/lib/api-config'
export type { BuiltinSubAgent, WorkspaceAgent, WorkspaceAgentBinding, WorkspaceAgentDraftInput, WorkspaceAgentRunResult } from '@/lib/agent-registry-types'
export {
  disableWorkspaceAgent,
  generateWorkspaceAgentDraft,
  listBuiltinSubAgents,
  listWorkspaceAgentBindings,
  listWorkspaceAgents,
  publishWorkspaceAgent,
  restoreWorkspaceAgentDraft,
  runWorkspaceAgent,
  saveWorkspaceAgentDraft,
  trialRunWorkspaceAgent,
  updateWorkspaceAgentBinding,
} from '@/lib/agent-registry-data'

export interface WorkspaceSkill {
  id: string
  workspaceId: string
  name: string
  description: string
  content: string
  sourceType: string
  sourceUrl: string
  sourceRef: string
  sourcePath: string
  version: string
  contentHash: string
  packageManifest: Record<string, unknown>
  packageObjectKey: string
  packageFilename: string
  packageSize: number
  packageMimeType: string
  trustStatus: string
  verifiedAt: string | null
  verifiedBy: string | null
  executable: boolean
  execution: { runtime: string; entrypoint: string; timeoutSeconds: number } | null
  enabled: boolean
}

export interface WorkspaceMcpServer {
  id: string
  workspaceId: string
  name: string
  description: string
  endpoint: string
  headers: Record<string, unknown>
  enabled: boolean
}

export interface WorkspaceMcpTool {
  id: string
  serverId: string
  workspaceId: string
  name: string
  title: string
  description: string
  toolName: string
  inputSchema: Record<string, unknown>
  config: Record<string, unknown>
  enabled: boolean
  exposed: boolean
}

export interface WorkspaceSkillInput {
  id?: string
  workspaceId: string
  name: string
  description?: string
  content: string
  enabled: boolean
}

export interface WorkspaceSkillImportInput {
  workspaceId: string
  sourceType: 'skillhub' | 'github' | 'url'
  registryUrl?: string
  namespace?: string
  slug?: string
  version?: string
  sourceUrl?: string
  sourcePath?: string
  authToken?: string
  enabled: boolean
}

export interface WorkspaceSkillPreview {
  name: string
  description: string
  version: string
  sourcePath: string
  contentHash: string
  packageFilename: string
  packageSize: number
  manifest: Record<string, unknown>
  executable: boolean
  execution: { runtime?: string; entrypoint?: string; timeoutSeconds?: number } | null
  trustStatus: string
}

export interface WorkspaceSkillRegistryResult {
  namespace: string
  slug: string
  name: string
  description: string
  version: string
  sourceUrl: string
}

export interface WorkspaceMcpServerInput {
  id?: string
  workspaceId: string
  name: string
  description?: string
  endpoint: string
  headers?: Record<string, unknown>
  enabled: boolean
}

export interface WorkspaceMcpToolInput {
  id?: string
  serverId: string
  workspaceId: string
  name: string
  title?: string
  description?: string
  toolName: string
  inputSchema?: Record<string, unknown>
  config?: Record<string, unknown>
  enabled: boolean
  exposed: boolean
}

export interface DeleteResponse {
  ok: boolean
  id: string
}

export function listWorkspaceSkills(workspaceId: string) {
  return apiGet<WorkspaceSkill[]>(`/agents/registry/skills?workspaceId=${encodeURIComponent(workspaceId)}`)
}

export function saveWorkspaceSkill(payload: WorkspaceSkillInput) {
  return apiPost<WorkspaceSkill>('/agents/registry/skills', payload)
}

export function importWorkspaceSkill(payload: WorkspaceSkillImportInput) {
  return apiPost<WorkspaceSkill>('/agents/registry/skills/import', payload)
}

export function previewWorkspaceSkill(payload: WorkspaceSkillImportInput) {
  return apiPost<WorkspaceSkillPreview>('/agents/registry/skills/preview', payload)
}

export function searchWorkspaceSkillRegistry(registryUrl: string, query: string) {
  const params = new URLSearchParams({ registryUrl, query })
  return apiGet<WorkspaceSkillRegistryResult[]>(`/agents/registry/skills/registry/search?${params}`)
}

export async function uploadWorkspaceSkillPackage(file: File, enabled = true): Promise<WorkspaceSkill> {
  const form = new FormData()
  form.append('file', file)
  form.append('enabled', String(enabled))
  const headers: Record<string, string> = { ...csrfHeaders() }
  const token = localStorage.getItem('qianzhi_auth_token')
  const workspaceId = localStorage.getItem('qianzhi_workspace_id')
  if (token) headers.Authorization = `Bearer ${token}`
  if (workspaceId) headers['X-Workspace-ID'] = workspaceId
  const response = await fetch(publicApiUrl('/agents/registry/skills/upload'), {
    method: 'POST',
    headers,
    body: form,
    credentials: 'include',
  })
  const body = await response.json().catch(() => undefined) as { detail?: string } | WorkspaceSkill | undefined
  if (!response.ok) {
    throw new ApiError(response.status, body && 'detail' in body && body.detail ? body.detail : `上传失败 (${response.status})`, body)
  }
  return body as WorkspaceSkill
}

export function syncWorkspaceSkill(skillId: string) {
  return apiPost<WorkspaceSkill>(`/agents/registry/skills/${encodeURIComponent(skillId)}/sync`, {})
}

export function updateWorkspaceSkillTrust(skillId: string, status: 'verified' | 'unverified') {
  return apiPost<WorkspaceSkill>(`/agents/registry/skills/${encodeURIComponent(skillId)}/trust`, { status })
}

export function updateWorkspaceSkillEnabled(skillId: string, enabled: boolean) {
  return apiPost<WorkspaceSkill>(`/agents/registry/skills/${encodeURIComponent(skillId)}/enabled`, { enabled })
}

export function deleteWorkspaceSkill(skillId: string, workspaceId: string) {
  return apiDelete<DeleteResponse>(`/agents/registry/skills/${encodeURIComponent(skillId)}?workspaceId=${encodeURIComponent(workspaceId)}`)
}

export function listWorkspaceMcpServers(workspaceId: string) {
  return apiGet<WorkspaceMcpServer[]>(`/agents/registry/mcp/servers?workspaceId=${encodeURIComponent(workspaceId)}`)
}

export function saveWorkspaceMcpServer(payload: WorkspaceMcpServerInput) {
  return apiPost<WorkspaceMcpServer>('/agents/registry/mcp/servers', payload)
}

export function deleteWorkspaceMcpServer(serverId: string, workspaceId: string) {
  return apiDelete<DeleteResponse>(`/agents/registry/mcp/servers/${encodeURIComponent(serverId)}?workspaceId=${encodeURIComponent(workspaceId)}`)
}

export function listWorkspaceMcpTools(workspaceId: string) {
  return apiGet<WorkspaceMcpTool[]>(`/agents/registry/mcp/tools?workspaceId=${encodeURIComponent(workspaceId)}`)
}

export function saveWorkspaceMcpTool(payload: WorkspaceMcpToolInput) {
  return apiPost<WorkspaceMcpTool>('/agents/registry/mcp/tools', payload)
}

export function deleteWorkspaceMcpTool(toolId: string, workspaceId: string) {
  return apiDelete<DeleteResponse>(`/agents/registry/mcp/tools/${encodeURIComponent(toolId)}?workspaceId=${encodeURIComponent(workspaceId)}`)
}

export interface BuiltinMcpPresetAgent {
  key: string
  name: string
  description: string
  category: string
}

export interface BuiltinMcpService {
  key: string
  industry: string
  industryLabel: string
  provider: string
  name: string
  description: string
  endpoint: string
  authType: string
  docsUrl: string
  presetAgent: BuiltinMcpPresetAgent | null
}

export interface BuiltinMcpConnectResult {
  ok: boolean
  server: { id: string; name: string; endpoint: string }
  toolsDiscovered: number
  agent: { status: string; name: string; id?: string } | null
}

export function setWorkspaceMcpServerEnabled(serverId: string, workspaceId: string, enabled: boolean) {
  return apiPost<WorkspaceMcpServer>(`/agents/registry/mcp/servers/${encodeURIComponent(serverId)}/enabled?workspaceId=${encodeURIComponent(workspaceId)}`, { enabled })
}

export function setWorkspaceMcpToolEnabled(toolId: string, workspaceId: string, enabled: boolean) {
  return apiPost<WorkspaceMcpTool>(`/agents/registry/mcp/tools/${encodeURIComponent(toolId)}/enabled?workspaceId=${encodeURIComponent(workspaceId)}`, { enabled })
}

export function fetchBuiltinMcpCatalog() {
  return apiGet<{ ok: boolean; services: BuiltinMcpService[] }>('/agents/registry/mcp/catalog')
}

export function connectBuiltinMcpService(key: string, token: string) {
  return apiPost<BuiltinMcpConnectResult>(`/agents/registry/mcp/catalog/${encodeURIComponent(key)}/connect`, { token })
}
