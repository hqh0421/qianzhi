import { apiGet, apiPost } from '@/lib/api'
import type {
  BuiltinSubAgent,
  GeneratedAgentDraft,
  WorkspaceAgent,
  WorkspaceAgentBinding,
  WorkspaceAgentDraftInput,
  WorkspaceAgentRunResult,
} from '@/features/agents/model/agents'

export const agentPaths = {
  builtin: '/agents/registry/builtin-subagents',
  workspace: '/agents/registry/workspace-agents',
  generate: '/agents/registry/workspace-agents/generate',
  bindings: '/agents/registry/workspace-agent-bindings',
  publish: (agentId: string) => `/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/publish`,
  disable: (agentId: string) => `/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/disable`,
  restore: (agentId: string) => `/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/restore`,
  binding: (agentId: string) => `/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/binding`,
  run: (agentId: string) => `/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/run`,
  trialRun: (agentId: string) => `/agents/registry/workspace-agents/${encodeURIComponent(agentId)}/trial-run`,
}

export function createAgentGenerationPayload(requirement: string, options?: {
  currentDraft?: Record<string, unknown>
  requirementHistory?: string[]
}) {
  return {
    requirement,
    currentDraft: options?.currentDraft,
    requirementHistory: options?.requirementHistory || [],
  }
}

export function listBuiltinSubAgents() {
  return apiGet<BuiltinSubAgent[]>(agentPaths.builtin)
}

export function listWorkspaceAgents() {
  return apiGet<WorkspaceAgent[]>(agentPaths.workspace)
}

export function saveWorkspaceAgentDraft(payload: WorkspaceAgentDraftInput) {
  return apiPost<WorkspaceAgent>(agentPaths.workspace, payload)
}

export function generateWorkspaceAgentDraft(requirement: string, options?: {
  currentDraft?: Record<string, unknown>
  requirementHistory?: string[]
}) {
  return apiPost<GeneratedAgentDraft & { schemaVersion: '1'; runtimeMode: 'react' }>(
    agentPaths.generate,
    createAgentGenerationPayload(requirement, options),
  )
}

export function publishWorkspaceAgent(agentId: string) {
  return apiPost<WorkspaceAgent>(agentPaths.publish(agentId), {})
}

export function disableWorkspaceAgent(agentId: string, reason = '') {
  return apiPost<WorkspaceAgent>(agentPaths.disable(agentId), { reason })
}

export function restoreWorkspaceAgentDraft(agentId: string) {
  return apiPost<WorkspaceAgent>(agentPaths.restore(agentId), {})
}

export function listWorkspaceAgentBindings() {
  return apiGet<WorkspaceAgentBinding[]>(agentPaths.bindings)
}

export function updateWorkspaceAgentBinding(agentId: string, enabled: boolean) {
  return apiPost<WorkspaceAgentBinding>(agentPaths.binding(agentId), { enabled })
}

export type WorkspaceAgentRunPayload = {
  prompt: string
  conversationId?: string
  approvedToolCallKeys?: string[]
  resumeSnapshot?: Record<string, unknown> | null
}

export function runWorkspaceAgent(agentId: string, payload: WorkspaceAgentRunPayload) {
  return apiPost<WorkspaceAgentRunResult>(agentPaths.run(agentId), payload)
}

export function trialRunWorkspaceAgent(agentId: string, payload: WorkspaceAgentRunPayload) {
  return apiPost<WorkspaceAgentRunResult>(agentPaths.trialRun(agentId), payload)
}
