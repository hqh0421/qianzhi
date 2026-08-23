export type AgentApprovalRequest = {
  tool: string
  arguments: Record<string, unknown>
  approvalKey: string
  approvalId: string
  approvalKeys: string[]
  subagentName?: string
}

export type AgentApprovalResolution = {
  approvalId: string
  decision: 'approve' | 'reject'
  approvedToolCallKeys?: string[]
  feedback?: string
}

export function getAgentApprovalRequests(message: { metadata?: Record<string, unknown> }): AgentApprovalRequest[] {
  const value = message.metadata?.approvalRequests
  return Array.isArray(value) ? value.filter((item): item is AgentApprovalRequest => (
    Boolean(item)
    && typeof item === 'object'
    && typeof (item as AgentApprovalRequest).approvalKey === 'string'
    && typeof (item as AgentApprovalRequest).approvalId === 'string'
  )) : []
}
