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

export interface AgentDraftForm {
  id?: string
  name: string
  description: string
  category: string
  instructions: string
  toolNames: string
  workflowRefs: string
  maxSteps: number
  executionStrategy: AgentExecutionStrategy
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

export type AgentRunMessage = { role: 'user' | 'assistant'; content: string }

export type ScenarioIconKey = 'education' | 'ecommerce' | 'enterprise' | 'marketing' | 'customer-service' | 'data-operations'

export type ScenarioCategory = {
  id: string
  name: string
  description: string
  examples: string[]
  iconKey: ScenarioIconKey
}

export const scenarioCategories: ScenarioCategory[] = [
  { id: 'education', name: '教育', description: '覆盖教学设计、备课、题库、学习辅导和教务运营。', examples: ['课程设计', '备课助教', '学习辅导'], iconKey: 'education' },
  { id: 'ecommerce', name: '电商', description: '覆盖商品运营、内容营销、客服和经营分析。', examples: ['商品运营', '营销内容', '售前客服'], iconKey: 'ecommerce' },
  { id: 'enterprise', name: '企业办公', description: '覆盖项目协作、会议、知识管理和行政事务。', examples: ['项目协作', '会议管理', '企业知识'], iconKey: 'enterprise' },
  { id: 'marketing', name: '市场营销', description: '覆盖品牌策划、活动增长、内容创作和投放复盘。', examples: ['品牌策划', '增长活动', '内容营销'], iconKey: 'marketing' },
  { id: 'customer-service', name: '客户服务', description: '覆盖智能接待、工单处理、客户成功和服务质检。', examples: ['智能接待', '工单处理', '服务质检'], iconKey: 'customer-service' },
  { id: 'data-operations', name: '数据与经营', description: '覆盖数据分析、经营诊断、报告生成和决策支持。', examples: ['数据分析', '经营诊断', '决策报告'], iconKey: 'data-operations' },
]

export function createEmptyAgentDraft(): AgentDraftForm {
  return {
    id: undefined,
    name: '',
    description: '',
    category: '通用',
    instructions: '',
    toolNames: '',
    workflowRefs: '',
    maxSteps: 8,
    executionStrategy: 'auto',
  }
}

function splitCommaValues(value: string) {
  return value.split(',').map((item) => item.trim()).filter(Boolean)
}

export function serializeAgentDraft(draft: AgentDraftForm): WorkspaceAgentDraftInput {
  return { ...draft, toolNames: splitCommaValues(draft.toolNames), workflowRefs: splitCommaValues(draft.workflowRefs) }
}

export function createGenerationDraft(draft: AgentDraftForm) {
  return {
    name: draft.name,
    description: draft.description,
    category: draft.category,
    instructions: draft.instructions,
    toolNames: splitCommaValues(draft.toolNames),
    workflowRefs: splitCommaValues(draft.workflowRefs),
    maxSteps: draft.maxSteps,
    executionStrategy: draft.executionStrategy,
  }
}

export function generatedAgentToDraft(generated: GeneratedAgentDraft): AgentDraftForm {
  return {
    id: undefined,
    name: generated.name,
    description: generated.description,
    category: generated.category,
    instructions: generated.instructions,
    toolNames: generated.toolNames.join(', '),
    workflowRefs: generated.workflowRefs.join(', '),
    maxSteps: generated.maxSteps,
    executionStrategy: generated.executionStrategy || 'auto',
  }
}

export function workspaceAgentToDraft(agent: WorkspaceAgent): AgentDraftForm {
  return {
    id: agent.id,
    name: agent.name,
    description: agent.description,
    category: agent.category,
    instructions: agent.draftSpec.instructions || '',
    toolNames: (agent.draftSpec.toolNames || []).join(', '),
    workflowRefs: (agent.draftSpec.workflowRefs || []).join(', '),
    maxSteps: agent.draftSpec.maxSteps || 8,
    executionStrategy: agent.draftSpec.executionStrategy || 'auto',
  }
}

const generatedFieldLabels: Record<keyof GeneratedAgentDraft, string> = {
  name: '名称', description: '描述', category: '分类', instructions: '指令', toolNames: '工具',
  workflowRefs: 'Workflow Tool', maxSteps: '最大步数', executionStrategy: '执行策略',
}

export function getGeneratedChangeLabels(current: GeneratedAgentDraft, generated: GeneratedAgentDraft) {
  return (Object.keys(generatedFieldLabels) as Array<keyof GeneratedAgentDraft>)
    .filter((key) => JSON.stringify(current[key]) !== JSON.stringify(generated[key]))
    .map((key) => generatedFieldLabels[key])
}

export function appendGenerationRequirement(history: string[], requirement: string) {
  return [...history, requirement.trim()].slice(-10)
}

export function normalizeAgentKeyword(search: string) {
  return search.trim().toLowerCase()
}

export function filterBuiltinAgents(agents: BuiltinSubAgent[], keyword: string) {
  if (!keyword) return agents
  return agents.filter((agent) => [agent.displayName, agent.description, agent.category, ...agent.toolNames]
    .some((value) => value.toLowerCase().includes(keyword)))
}

export function filterScenarioCategories(categories: ScenarioCategory[], keyword: string) {
  if (!keyword) return categories
  return categories.filter((category) => [category.name, category.description, ...category.examples]
    .some((value) => value.toLowerCase().includes(keyword)))
}

export function getAgentRunPrompt(runPrompt: string, messages: AgentRunMessage[], approvalKey?: string) {
  if (!runPrompt.trim() && !approvalKey) return null
  return runPrompt.trim() || messages.filter((item) => item.role === 'user').at(-1)?.content || '继续执行'
}

export function createAgentRunPayload(prompt: string, result: WorkspaceAgentRunResult | null, approvalKey?: string) {
  return {
    prompt,
    conversationId: result?.conversationId,
    approvedToolCallKeys: approvalKey ? [approvalKey] : [],
    resumeSnapshot: approvalKey ? result?.resumeSnapshot : undefined,
  }
}
