import type { Edge, Node } from 'reactflow'
import { getBlock } from '@/blocks/registry'
import type {
  ConversationMessageRecord,
  WorkflowDefinition,
  WorkflowStarterVariable,
} from '@/lib/workflows'

export type { WorkspaceModule } from '@/lib/workspace-route'

export type SidebarDeleteTarget =
  | { kind: 'conversation'; id: string; name: string }
  | { kind: 'workflow'; id: string; name: string }

export const initialWorkflowPrompt = ''

type StarterVariableConfig = {
  key?: string
  id?: string
  // LLM 生成的工作流用 name、Dify 兼容导入用 variable 作键名，读取时统一归一到 id。
  name?: string
  variable?: string
  label?: string
  required?: boolean
  default?: string
  defaultValue?: string
  type?: string
  options?: Array<string | { label?: string, value?: unknown }>
}

type PublishSurface = {
  toolEnabled: boolean
  assistantEnabled: boolean
  apiEnabled: boolean
  assistantWelcomeMessage?: string | null
}

type NodeRunInput = {
  id: string
  title: string
}

type NodeRunBlock = {
  inputs: NodeRunInput[]
  runtimeInputs?: NodeRunInput[]
}

export function defaultPublishSurfaceValues(publication: PublishSurface | null) {
  if (publication) {
    return {
      toolEnabled: publication.toolEnabled,
      assistantEnabled: publication.assistantEnabled,
      apiEnabled: publication.apiEnabled,
      assistantWelcomeMessage: publication.assistantWelcomeMessage || '',
    }
  }
  return {
    toolEnabled: true,
    assistantEnabled: false,
    apiEnabled: false,
    assistantWelcomeMessage: '',
  }
}

function collectTemplateReferences(value: unknown, references: Set<string>) {
  if (typeof value === 'string') {
    for (const match of value.matchAll(/\{\{\s*([A-Za-z_][\w-]*)\.([A-Za-z_][\w-]*)\s*\}\}/g)) {
      references.add(`${match[1]}.${match[2]}`)
    }
    return
  }
  if (Array.isArray(value)) {
    value.forEach((item) => collectTemplateReferences(item, references))
    return
  }
  if (value && typeof value === 'object') {
    Object.values(value as Record<string, unknown>).forEach((item) => collectTemplateReferences(item, references))
  }
}

export function getNodeRunVariables(
  block: NodeRunBlock | null,
  nodeConfig: Record<string, unknown> = {},
  starterVariables: WorkflowStarterVariable[] = [],
): WorkflowStarterVariable[] {
  if (!block) return []
  const references = new Set<string>()
  collectTemplateReferences(nodeConfig, references)
  const referencedStarterKeys = new Set(
    [...references]
      .filter((reference) => reference.startsWith('start.'))
      .map((reference) => reference.slice('start.'.length)),
  )
  const referencedStarterInputs = starterVariables.filter((item) => referencedStarterKeys.has(item.id))
  const specialRuntimeInputs = (block.runtimeInputs ?? block.inputs).map((input) => ({
    id: input.id,
    type: 'text',
    label: input.title,
    required: true,
  }))
  const merged = [...referencedStarterInputs, ...specialRuntimeInputs]
  return [...new Map(merged.map((item) => [item.id, item])).values()]
}

export function mergeDefined<T extends Record<string, unknown>>(target: T, source?: Partial<T>): T {
  if (!source) return target
  const next = { ...target }
  for (const [key, value] of Object.entries(source)) {
    if (value !== undefined && value !== null) {
      ;(next as Record<string, unknown>)[key] = value
    }
  }
  return next
}

export function extractWorkflowPreviewId(meta: {
  workflowPreviewId?: string
  workflowPreview?: Record<string, unknown>
}): string | undefined {
  if (meta.workflowPreviewId) return meta.workflowPreviewId
  const previewId = meta.workflowPreview?.id
  return typeof previewId === 'string' && previewId ? previewId : undefined
}

export function hasWorkflowContentChanged(current: WorkflowDefinition, next: WorkflowDefinition): boolean {
  return current.name !== next.name
    || current.description !== next.description
    || current.prompt !== next.prompt
    || JSON.stringify(current.nodes) !== JSON.stringify(next.nodes)
    || JSON.stringify(current.edges) !== JSON.stringify(next.edges)
    || JSON.stringify(current.settings ?? {}) !== JSON.stringify(next.settings ?? {})
}

export function normalizeStarterVariables(value: unknown): WorkflowStarterVariable[] {
  const variables = Array.isArray(value) ? value as StarterVariableConfig[] : []
  return variables
    .filter((item): item is StarterVariableConfig => !!item && typeof item === 'object')
    .map((item) => {
      const id = item.key || item.id || item.name || item.variable || ''
      // 后端/LLM 常写 JSON Schema 风格的 'string'，对齐为前端类型 'text'。
      const type = item.type === 'string' ? 'text' : (item.type || 'text')
      return { item, id, type }
    })
    .filter((entry): entry is { item: StarterVariableConfig, id: string, type: string } => Boolean(entry.id))
    .map(({ item, id, type }) => ({
      id,
      label: item.label || id,
      type,
      required: item.required !== false,
      defaultValue: item.default ?? item.defaultValue ?? '',
      options: Array.isArray(item.options)
        ? item.options.map((option) => typeof option === 'string' ? option : String(option.value ?? ''))
        : [],
    }))
}

export function getStarterVariables(workflow: WorkflowDefinition | null): WorkflowStarterVariable[] {
  if (!workflow) return []
  const starterNode = workflow.nodes.find((node) => node.type === 'start' || node.type === 'webhook')
  if (!starterNode) return []
  return normalizeStarterVariables(starterNode.config?.variables)
}

export function getCanvasStarterVariables(nodes: Node[]): WorkflowStarterVariable[] {
  const starterNode = nodes.find((node) => {
    const data = node.data as { blockType?: string }
    return data.blockType === 'start' || data.blockType === 'webhook' || node.type === 'start'
  })
  const data = starterNode?.data as { subBlockValues?: Record<string, unknown> } | undefined
  return normalizeStarterVariables(data?.subBlockValues?.variables)
}

export function serializeStarterVariableInputs(variables: WorkflowStarterVariable[], input: Record<string, string>) {
  return Object.fromEntries(variables.map((item) => [item.id, (input[item.id] || '').trim()]))
}

export function syncWorkflowInputs(workflow: WorkflowDefinition | null, current: Record<string, string>) {
  const starterVariables = getStarterVariables(workflow)
  if (!starterVariables.length) return {}
  const next: Record<string, string> = {}
  for (const item of starterVariables) {
    // 如果是文件类型且 defaultValue 有值，优先使用 defaultValue（支持重新上传）
    if (item.type === 'file' && item.defaultValue) {
      next[item.id] = item.defaultValue
    } else {
      next[item.id] = item.defaultValue || current[item.id] || ''
    }
  }
  return next
}

export function toConversationStoreMessages(messages: ConversationMessageRecord[]) {
  return messages
    .filter((message) => message.role === 'user' || message.role === 'assistant' || message.role === 'system')
    .map((message) => ({
      id: message.id,
      role: message.role,
      content: message.content || '',
      timestamp: message.createdAt ? new Date(message.createdAt).getTime() : Date.now(),
      toolCalls: message.toolCalls || [],
      workflowDiff: message.workflowDiff || {},
      metadata: message.metadata || {},
    }))
}

type RuntimeDetailMessage = {
  role: string
  metadata?: Record<string, unknown>
}

/** 保留本轮 SSE 产生、但服务端历史尚未持久化的运行详情。 */
export function preserveConversationRuntimeDetails<T extends RuntimeDetailMessage>(
  persistedMessages: T[],
  currentMessages: RuntimeDetailMessage[],
): T[] {
  const runtimeDetails = currentMessages
    .filter((message) => message.role === 'assistant')
    .map((message) => ({
      generationSteps: message.metadata?.generationSteps,
      generationActivities: message.metadata?.generationActivities,
    }))
  let assistantIndex = 0

  return persistedMessages.map((message) => {
    if (message.role !== 'assistant') return message
    const runtime = runtimeDetails[assistantIndex++]
    if (!runtime) return message
    const generationSteps = Array.isArray(message.metadata?.generationSteps)
      ? message.metadata.generationSteps
      : runtime.generationSteps
    const generationActivities = Array.isArray(message.metadata?.generationActivities)
      ? message.metadata.generationActivities
      : runtime.generationActivities
    if (!Array.isArray(generationSteps) && !Array.isArray(generationActivities)) return message
    return {
      ...message,
      metadata: {
        ...message.metadata,
        ...(Array.isArray(generationSteps) ? { generationSteps } : {}),
        ...(Array.isArray(generationActivities) ? { generationActivities } : {}),
      },
    }
  })
}

export function getConversationStorageKey(workflowId: string) {
  return `qianzhi_conversationId:${workflowId}`
}

export function normalizeBlockType(type: string) {
  return type === 'input' ? 'start' : type
}

export function toCanvasSnapshot(workflow: WorkflowDefinition) {
  const nodes: Node[] = workflow.nodes.map((node) => {
    const blockType = normalizeBlockType(node.type)
    const block = getBlock(blockType)
    return {
      id: node.id,
      type: 'workflow-block',
      position: node.position,
      data: {
        blockType,
        name: node.title,
        color: block?.color ?? '#6366f1',
        icon: block?.icon ?? 'brain',
        subBlockValues: node.config,
        enabled: true,
        stepStatus: null,
      },
    }
  })

  const edges: Edge[] = workflow.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    sourceHandle: edge.sourceHandle || undefined,
    targetHandle: edge.targetHandle || undefined,
    type: 'default',
  }))

  return { nodes, edges }
}
