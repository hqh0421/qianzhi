import { ApiError, apiDelete, apiGet, apiPost, csrfHeaders } from '@/lib/api'
import { publicApiUrl } from '@/lib/api-config'

export interface BuiltinSubAgent {
  id: string
  displayName: string
  description: string
  category: string
  iconKey: string
  sourceType: 'system'
  kind: 'subagent'
  status: 'published'
  runtimeMode: 'react'
  invocationModes: ['super_agent']
  toolNames: string[]
  maxSteps: number
  maxParallelTools: number
  canRunStandalone: false
  canDelegate: true
}

export interface WorkspaceAgent {
  id: string
  workspaceId: string
  name: string
  description: string
  category: string
  status: 'draft' | 'published' | 'disabled'
  schemaVersion: string
  revision: number
  draftSpec: {
    instructions?: string
    toolNames?: string[]
    workflowRefs?: string[]
    maxSteps?: number
  }
  publishedSnapshot: Record<string, unknown>
  disabledReason: string
  createdAt: string
  updatedAt: string
}

export interface WorkspaceAgentDraftInput {
  id?: string
  name: string
  description: string
  category?: string
  instructions: string
  toolNames?: string[]
  workflowRefs?: string[]
  maxSteps?: number
}

export interface WorkspaceAgentBinding {
  id: string
  workspaceId: string
  agentId: string
  revision: number
  enabled: boolean
  createdAt: string
  updatedAt: string
}

export interface WorkspaceAgentRunResult {
  agentId: string
  revision: number
  conversationId: string
  content: string
  status: 'succeeded' | 'failed' | 'approval_required'
  toolCalls: Record<string, unknown>[]
  errors: string[]
  approvalRequests: Array<{ toolCallKey?: string; [key: string]: unknown }>
  resumeSnapshot?: Record<string, unknown> | null
}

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

export function listBuiltinSubAgents() {
  return apiGet<BuiltinSubAgent[]>('/agents/registry/builtin-subagents')
}

export function listWorkspaceAgents() {
  return apiGet<WorkspaceAgent[]>('/agents/registry/workspace-agents')
}

export function saveWorkspaceAgentDraft(payload: WorkspaceAgentDraftInput) {
  return apiPost<WorkspaceAgent>('/agents/registry/workspace-agents', payload)
}

export function generateWorkspaceAgentDraft(requirement: string, options?: {
  currentDraft?: Record<string, unknown>
  requirementHistory?: string[]
}) {
  return apiPost<{
    schemaVersion: '1'
    name: string
    description: string
    category: string
    instructions: string
    toolNames: string[]
    workflowRefs: string[]
    maxSteps: number
    runtimeMode: 'react'
  }>('/agents/registry/workspace-agents/generate', {
    requirement,
    currentDraft: options?.currentDraft,
    requirementHistory: options?.requirementHistory || [],
  })
}

export function publishWorkspaceAgent(agentId: string) {
  return apiPost<WorkspaceAgent>(`/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/publish`, {})
}

export function disableWorkspaceAgent(agentId: string, reason = '') {
  return apiPost<WorkspaceAgent>(`/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/disable`, { reason })
}

export function restoreWorkspaceAgentDraft(agentId: string) {
  return apiPost<WorkspaceAgent>(`/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/restore`, {})
}

export function listWorkspaceAgentBindings() {
  return apiGet<WorkspaceAgentBinding[]>('/agents/registry/workspace-agent-bindings')
}

export function updateWorkspaceAgentBinding(agentId: string, enabled: boolean) {
  return apiPost<WorkspaceAgentBinding>(`/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/binding`, { enabled })
}

export function runWorkspaceAgent(agentId: string, payload: {
  prompt: string
  conversationId?: string
  approvedToolCallKeys?: string[]
  resumeSnapshot?: Record<string, unknown> | null
}) {
  return apiPost<WorkspaceAgentRunResult>(`/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/run`, payload)
}

export function trialRunWorkspaceAgent(agentId: string, payload: {
  prompt: string
  conversationId?: string
  approvedToolCallKeys?: string[]
  resumeSnapshot?: Record<string, unknown> | null
}) {
  return apiPost<WorkspaceAgentRunResult>(`/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/trial-run`, payload)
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
