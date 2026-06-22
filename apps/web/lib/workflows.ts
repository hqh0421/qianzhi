import { publicApiUrl } from '@/lib/api-config'

export type WorkflowNodeType =
  | 'starter'
  | 'end'
  | 'agent'
  | 'api'
  | 'template'
  | 'variable'
  | 'loop'
  | 'iteration'
  | 'classifier'
  | 'parallel'
  | 'var-agg'
  | 'param-extract'
  | 'error'
  | 'slack'
  | 'gmail'
  | 'wecom'
  | 'datetime'
  | 'subflow'
  | 'file-search'
  | 'calculator'
  | 'weather'
  | 'list'
  | 'json'
  | 'discord'
  | 'trigger'
  | 'schedule'
  | 'webhook'
  | 'input'
  | 'llm'
  | 'tool'
  | 'http'
  | 'code'
  | 'knowledge'
  | 'condition'
  | 'email'
  | 'transform'
  | 'output'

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

export type WorkflowDefinition = {
  id: string
  name: string
  description: string
  prompt: string
  nodes: WorkflowNode[]
  edges: WorkflowEdge[]
  createdAt: string
  updatedAt: string
}

export type WorkflowRun = {
  id: string
  workflowId: string
  workflowName: string
  status: 'succeeded' | 'failed' | 'running' | 'pending'
  input: string
  output: string
  steps: Array<{
    nodeId: string
    title: string
    type: WorkflowNodeType
    status: 'succeeded' | 'failed' | 'skipped'
    output: string
    inputs?: Record<string, unknown>
    outputs?: Record<string, unknown>
    error?: string
    durationMs?: number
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
  errors: string[]
}

export async function editWorkflowWithCopilot(
  workflowId: string,
  prompt: string,
  options: { conversationId?: string | null; apply?: boolean; maxSteps?: number } = {}
): Promise<WorkflowCopilotEditResult> {
  const res = await fetch(publicApiUrl(`/workflows/${workflowId}/copilot/edit`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      prompt,
      conversationId: options.conversationId || undefined,
      apply: options.apply ?? true,
      maxSteps: options.maxSteps ?? 5,
    }),
  })
  const data = (await res.json()) as { result?: WorkflowCopilotEditResult; error?: string; detail?: string; message?: string }
  if (!res.ok || !data.result) throw new Error(data.error || data.detail || data.message || 'Copilot 修改工作流失败')
  return data.result
}

export async function fetchWorkflowRuns(workflowId: string, limit = 20): Promise<WorkflowRun[]> {
  const res = await fetch(publicApiUrl(`/workflows/${workflowId}/runs?limit=${limit}`), { cache: 'no-store' })
  const data = (await res.json()) as { runs?: WorkflowRun[]; error?: string }
  if (!res.ok) throw new Error(data.error || '获取运行记录失败')
  return data.runs || []
}

export async function fetchWorkflowRunDetail(runId: string): Promise<WorkflowRunDetail> {
  const res = await fetch(publicApiUrl(`/workflows/runs/${runId}/steps`), { cache: 'no-store' })
  const data = (await res.json()) as WorkflowRunDetail & { error?: string }
  if (!res.ok || data.error) throw new Error(data.error || '获取运行详情失败')
  return data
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
        type: 'schedule',
        title: '计划触发',
        description: '按计划或手动触发工作流。',
        config: {},
        position: { x: 60, y: 160 }
      },
      {
        id: 'input',
        type: 'input',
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
          prompt: `你是千智工作流节点。请根据用户输入完成任务：${topic}。先给出清晰结构，再给出可直接使用的结果。`
        },
        position: { x: 540, y: 160 }
      },
      {
        id: 'output',
        type: 'output',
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
