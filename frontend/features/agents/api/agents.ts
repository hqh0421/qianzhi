export {
  agentPaths,
  createAgentGenerationPayload,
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
export type { WorkspaceAgentRunPayload } from '@/lib/agent-registry-types'
