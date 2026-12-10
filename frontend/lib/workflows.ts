import { apiPost, apiGet } from '@/lib/api'

export type WorkflowNodeType =
  | 'start'
  | 'end'
  | 'llm'
  | 'agent'
  | 'condition'
  | 'code'
  | 'api'
  | 'webhook'
  | 'schedule_trigger'
  | 'template'
  | 'variable'
  | 'loop'
  | 'iteration'
  | 'router'
  | 'wait'
  | 'human_approval'
  | 'search'
  | 'translate'
  | 'evaluator'
  | 'datetime'
  | 'knowledge'
  | 'table'
  | 'file'
  | 'classifier'
  | 'var-agg'
  | 'param-extract'
  | 'calculator'
  | 'tool'
  | 'json'
  | 'list'
  | 'file_parser'

export type WorkflowNode = {
  id: string
  type: WorkflowNodeType
  title: string
  description: string
  config: {
    prompt?: string
    outputKey?: string
    template?: string
    [key: string]: unknown
  }
  position: {
    x: number
    y: number
  }
  enabled?: boolean
  outputs?: Record<string, unknown>
  data?: Record<string, unknown>
  dataBindings?: Array<{
    sourceNodeId: string
    sourceOutput?: string
    targetField: string
  }>
}

export type WorkflowStarterVariable = {
  id: string
  type: string
  label: string
  required?: boolean
  defaultValue?: string
  options?: string[]
}

export type WorkflowEdge = {
  id: string
  source: string
  target: string
  sourceHandle?: string | null
  targetHandle?: string | null
}

export type WorkflowSettings = {
  manualReviewRequired?: boolean
}

export type WorkflowDefinition = {
  id: string
  name: string
  description: string
  prompt: string
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
  settings?: WorkflowSettings
  pinned?: boolean
  pinnedAt?: string | null
  createdAt: string
  updatedAt: string
}

export type WorkflowRun = {
  id: string
  workflowId: string
  workflowName: string
  invocationSource?: 'platform' | 'external_api' | 'workflow_tool' | string
  status: 'succeeded' | 'failed' | 'cancelled' | 'running' | 'pending' | 'waiting_approval' | 'queued' | 'paused'
  input: string
  output: string
  artifacts?: {
    files: Array<{ id: string; name: string; mimeType: string; size?: number | null }>
    structuredOutputs: Record<string, unknown>
  }
  steps: Array<{
    nodeId: string
    title: string
    type: WorkflowNodeType
    status: 'succeeded' | 'failed' | 'cancelled' | 'skipped' | 'running' | 'pending'
    output: string
    inputs?: Record<string, unknown>
    outputs?: Record<string, unknown>
    error?: string
    durationMs?: number
    tokens?: number
    inputTokens?: number
    outputTokens?: number
    startedAt?: string
    executionOrder?: number
  }>
  currentStep?: string | null
  progress?: {
    total: number
    succeeded: number
    failed: number
    skipped: number
  }
  model: string
  tokens: number
  durationMs: number
  createdAt: string
  traceSpans?: WorkflowTraceSpan[]
  traceSummary?: {
    spanCount: number
    hasErrors: boolean
  }
  approvalId?: string | null
  approvalStatus?: 'pending' | 'approved' | 'rejected' | 'expired' | null
  approvalRequest?: {
    approvalId: string
    nodeId?: string
    tool: string
    title: string
    description?: string
    arguments?: Record<string, unknown>
    expiresAt?: string
  } | null
}

export type WorkflowRunStepDetail = WorkflowRun['steps'][number] & {
  id: string
  runId: string
  workflowId: string
  input: string
  data?: Record<string, unknown>
  createdAt: string
}

export type WorkflowRunDetail = {
  run: Omit<WorkflowRun, 'steps'>
  steps: WorkflowRunStepDetail[]
}

export type WorkflowCheckpoint = {
  id: string
  workflowId: string
  conversationId?: string | null
  messageId?: string | null
  label: string
  createdAt?: string | null
}

export type WorkflowTraceSpan = {
  id: string
  name: string
  type: string
  duration: number
  startTime: string
  endTime: string
  children?: WorkflowTraceSpan[]
  status?: 'success' | 'error'
  tokens?: { input?: number; output?: number; total?: number }
  blockId?: string
  executionOrder?: number
  input?: Record<string, unknown>
  output?: Record<string, unknown>
  model?: string
  provider?: string
  finishReason?: string
  modelToolCalls?: Array<{ id: string; name: string; arguments: Record<string, unknown> | string }>
  toolCallId?: string
  errorType?: string
  errorMessage?: string | null
}

export type WorkflowCopilotToolCall = {
  name: string
  arguments: Record<string, unknown>
  result: {
    ok?: boolean
    summary?: string
    data?: Record<string, unknown>
    workflowDiff?: WorkflowDiff
    errors?: string[]
  }
}

export type WorkflowDiff = {
  workflowId?: string
  addedNodes?: WorkflowNode[]
  updatedNodes?: Array<{ before: WorkflowNode; after: WorkflowNode }>
  removedNodeIds?: string[]
  addedEdges?: WorkflowEdge[]
  updatedEdges?: Array<{ before: WorkflowEdge; after: WorkflowEdge }>
  removedEdgeIds?: string[]
}

export type WorkflowCopilotEditResult = {
  workflowId: string
  conversationId: string
  content: string
  status: 'succeeded' | 'failed'
  toolCalls: WorkflowCopilotToolCall[]
  workflowDiff: WorkflowDiff
  workflow?: WorkflowDefinition
  workflowPreviewId?: string | null
  workflowPreview?: {
    id: string
    workflowId: string
    conversationId?: string | null
    baseHash?: string
    status?: string
    createdAt?: string
    expiresAt?: string
  } | null
  errors: string[]
}

export type WorkflowPreviewConfirmResult = {
  workflowId: string
  conversationId?: string | null
  workflow: WorkflowDefinition
  workflowDiff: WorkflowDiff
  toolCalls: WorkflowCopilotToolCall[]
  preview: WorkflowCopilotEditResult['workflowPreview']
  status: 'confirmed'
}

export type ConversationRecord = {
  id: string
  workflowId: string
  workspaceId?: string | null
  userId?: string | null
  key: string
  title: string
  summary: string
  memory: Record<string, unknown>
  createdAt: string
  updatedAt: string
}

export type ConversationMessageRecord = {
  id: string
  conversationId: string
  workflowId: string
  role: 'user' | 'assistant' | 'system'
  content: string
  toolCalls: WorkflowCopilotToolCall[]
  workflowDiff: WorkflowDiff
  metadata: Record<string, unknown>
  createdAt: string
}

export async function editWorkflowWithCopilot(
  workflowId: string,
  prompt: string,
  options: { conversationId?: string | null; apply?: boolean; dryRun?: boolean; maxSteps?: number } = {}
): Promise<WorkflowCopilotEditResult> {
  const data = await apiPost<{ result?: WorkflowCopilotEditResult; error?: string; detail?: string; message?: string }>(
    `/workflows/${workflowId}/copilot/edit`,
    {
      prompt,
      conversationId: options.conversationId || undefined,
      apply: options.apply ?? true,
      dryRun: options.dryRun ?? false,
      maxSteps: options.maxSteps ?? 5,
    },
  )
  if (!data.result) throw new Error(data.error || data.detail || data.message || 'Copilot 修改工作流失败')
  return data.result
}

export async function confirmWorkflowPreview(
  workflowId: string,
  previewId: string,
  conversationId?: string | null,
  fallback?: {
    workflow: WorkflowDefinition
    workflowDiff?: WorkflowDiff
    toolCalls?: WorkflowCopilotToolCall[]
    baseHash?: string
  },
): Promise<WorkflowPreviewConfirmResult> {
  return apiPost<WorkflowPreviewConfirmResult>(`/workflows/${workflowId}/copilot/preview/confirm`, {
    previewId,
    conversationId: conversationId || undefined,
    fallbackWorkflow: fallback?.workflow,
    fallbackWorkflowDiff: fallback?.workflowDiff,
    fallbackToolCalls: fallback?.toolCalls,
    fallbackBaseHash: fallback?.baseHash,
  })
}

export async function cancelWorkflowPreview(
  workflowId: string,
  previewId: string,
  conversationId?: string | null,
): Promise<{ status: 'cancelled' }> {
  return apiPost<{ status: 'cancelled' }>(`/workflows/${workflowId}/copilot/preview/cancel`, {
    previewId,
    conversationId: conversationId || undefined,
  })
}

export async function getOrCreateDefaultConversation(workflowId: string): Promise<ConversationRecord> {
  const data = await apiPost<{ conversation?: ConversationRecord }>(`/conversations/workflows/${workflowId}/conversations/default`, {
    workflowId,
  })
  if (!data.conversation) throw new Error('获取默认会话失败')
  return data.conversation
}

export async function createConversation(workflowId: string, title = '新对话'): Promise<ConversationRecord> {
  const data = await apiPost<{ conversation?: ConversationRecord }>(`/conversations/workflows/${workflowId}/conversations`, {
    workflowId,
    title,
  })
  if (!data.conversation) throw new Error('创建会话失败')
  return data.conversation
}

export async function fetchConversationMessages(conversationId: string, limit = 50): Promise<ConversationMessageRecord[]> {
  const data = await apiGet<{ messages?: ConversationMessageRecord[] }>(`/conversations/conversations/${conversationId}/messages?limit=${limit}`)
  return data.messages || []
}

export async function fetchWorkflowRuns(workflowId: string, limit = 20): Promise<WorkflowRun[]> {
  const data = await apiGet<{ runs?: WorkflowRun[] }>(`/workflows/${workflowId}/runs?limit=${limit}`)
  return data.runs || []
}

export async function fetchAllWorkflowRuns(options: {
  limit?: number
  workflowId?: string | null
  status?: string
  search?: string
  sort?: string
  order?: 'asc' | 'desc'
} = {}): Promise<WorkflowRun[]> {
  const params = new URLSearchParams()
  params.set('limit', String(options.limit ?? 50))
  if (options.workflowId) params.set('workflow_id', options.workflowId)
  if (options.status && options.status !== 'all') params.set('status', options.status)
  if (options.search?.trim()) params.set('search', options.search.trim())
  if (options.sort) params.set('sort', options.sort)
  if (options.order) params.set('order', options.order)
  const data = await apiGet<{ runs?: WorkflowRun[] }>(`/workflows/runs?${params.toString()}`)
  return data.runs || []
}

export async function fetchWorkflowRunDetail(runId: string): Promise<WorkflowRunDetail> {
  const data = await apiGet<WorkflowRunDetail>(`/workflows/runs/${runId}/steps`)
  return data
}

export async function resolveWorkflowRunApproval(
  runId: string,
  approvalId: string,
  decision: 'approve' | 'reject',
): Promise<{ run: WorkflowRun }> {
  return apiPost<{ run: WorkflowRun }>(`/workflows/runs/${encodeURIComponent(runId)}/approval`, {
    approvalId,
    decision,
  })
}

export async function cancelWorkflowRun(runId: string): Promise<{ ok: boolean; runId: string; status: 'cancelling' }> {
  return apiPost(`/workflows/runs/${encodeURIComponent(runId)}/cancel`, {})
}

/** 暂停运行（queued 直暂停 / leased 安全点协作暂停，03-4） */
export async function pauseWorkflowRun(runId: string): Promise<{ run: WorkflowRun }> {
  return apiPost<{ run: WorkflowRun }>(`/workflows/runs/${encodeURIComponent(runId)}/pause`, {})
}

/** 恢复运行（paused → queued 重新入队，已完成步骤不重跑） */
export async function resumeWorkflowRun(runId: string): Promise<{ run: WorkflowRun }> {
  return apiPost<{ run: WorkflowRun }>(`/workflows/runs/${encodeURIComponent(runId)}/resume`, {})
}

export async function retryWorkflowRun(runId: string): Promise<{ run: WorkflowRun }> {
  return apiPost<{ run: WorkflowRun }>(`/workflows/runs/${encodeURIComponent(runId)}/retry`, {})
}

export async function fetchWorkflowCheckpoints(workflowId: string): Promise<WorkflowCheckpoint[]> {
  const params = new URLSearchParams({ workflow_id: workflowId, limit: '20' })
  return apiGet<WorkflowCheckpoint[]>(`/workflows/checkpoints?${params.toString()}`)
}

export async function revertWorkflowCheckpoint(checkpointId: string): Promise<{
  workflowId: string
  checkpointId: string
  revertedAt: string
  nodeCount: number
  edgeCount: number
}> {
  return apiPost(`/workflows/checkpoints/${encodeURIComponent(checkpointId)}/revert`, {})
}

export function createFallbackWorkflow(prompt: string): WorkflowDefinition {
  const now = new Date().toISOString()
  const id = `wf_${Date.now()}`
  const topic = prompt.trim() || '智能体任务'

  return {
    id,
    name: inferWorkflowName(topic),
    description: `根据自然语言需求生成的初版工作流：${topic}`,
    prompt: topic,
    createdAt: now,
    updatedAt: now,
    nodes: [
      {
        id: 'schedule',
        type: 'start',
        title: '计划触发',
        description: '按计划或手动触发工作流。',
        config: {},
        position: { x: 60, y: 160 }
      },
      {
        id: 'input',
        type: 'variable',
        title: '整理输入',
        description: '提取目标、背景、约束和期望输出。',
        config: {
          outputKey: 'brief'
        },
        position: { x: 300, y: 160 }
      },
      {
        id: 'llm_plan',
        type: 'llm',
        title: '生成方案',
        description: '调用模型生成结构化方案。',
        config: {
          systemPrompt: `你是千智工作流节点。请根据用户输入完成任务：${topic}。先给出清晰结构，再给出可直接使用的结果。`
        },
        position: { x: 540, y: 160 }
      },
      {
        id: 'output',
        type: 'end',
        title: '输出结果',
        description: '汇总前序节点结果，返回给用户。',
        config: {
          template: '输出最终可用结果，并列出下一步建议。'
        },
        position: { x: 780, y: 160 }
      }
    ],
    edges: [
      { id: 'e_schedule_input', source: 'schedule', target: 'input' },
      { id: 'e_input_llm_plan', source: 'input', target: 'llm_plan' },
      { id: 'e_llm_plan_output', source: 'llm_plan', target: 'output' }
    ]
  }
}

function inferWorkflowName(prompt: string) {
  if (prompt.includes('小红书') || prompt.includes('抖音')) return '内容种草生成工作流'
  if (prompt.includes('会议')) return '会议纪要整理工作流'
  if (prompt.includes('简历')) return '简历优化工作流'
  if (prompt.includes('客服') || prompt.includes('回复')) return '客户自动回复工作流'
  if (prompt.includes('知识库') || prompt.includes('文档')) return '知识库问答工作流'
  if (prompt.includes('股票') || prompt.includes('监控')) return '业务监控提醒工作流'
  return '智能任务执行工作流'
}

export function toWorkflowSavePayload(workflow: WorkflowDefinition) {
  const { pinned: _pinned, pinnedAt: _pinnedAt, ...payload } = workflow
  return payload
}

export function createBlankWorkflow(name = '空白工作流'): WorkflowDefinition {
  const now = new Date().toISOString()
  return {
    id: `wf_${Date.now()}`,
    name,
    description: '手动创建的空白画布。',
    prompt: '',
    nodes: [
      {
        id: 'start',
        type: 'start',
        title: '开始',
        description: '工作流入口，定义用户输入变量。',
        config: { variables: [] },
        position: { x: 60, y: 160 },
        enabled: true,
        outputs: {},
        data: { category: 'trigger' },
      },
      {
        id: 'end',
        type: 'end',
        title: '结束',
        description: '工作流出口，定义最终输出。',
        config: { outputs: [{ variable: 'result', value: '{{start.output}}' }] },
        position: { x: 540, y: 160 },
        enabled: true,
        outputs: {},
        data: { category: 'output' },
      },
    ],
    edges: [{ id: 'e_start_end', source: 'start', target: 'end' }],
    createdAt: now,
    updatedAt: now,
  }
}
