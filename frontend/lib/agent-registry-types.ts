export type AgentExecutionStrategy = 'auto' | 'react' | 'plan_and_execute'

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
  executionStrategy: AgentExecutionStrategy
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
    executionStrategy?: AgentExecutionStrategy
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
  executionStrategy?: AgentExecutionStrategy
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

export interface GeneratedAgentDraft {
  name: string
  description: string
  category: string
  instructions: string
  toolNames: string[]
  workflowRefs: string[]
  maxSteps: number
  executionStrategy: AgentExecutionStrategy
}

export type WorkspaceAgentRunPayload = {
  prompt: string
  conversationId?: string
  approvedToolCallKeys?: string[]
  resumeSnapshot?: Record<string, unknown> | null
}
