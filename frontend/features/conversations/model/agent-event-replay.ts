import { apiGet } from '@/lib/api'
import type { ConversationSnapshot, GenerationActivity, GenerationStep } from '@/stores/conversation'

export interface PersistedAgentEvent {
  id: number
  runId: string
  sequence: number
  type: 'run' | 'model' | 'tool' | 'approval'
  phase: string
  status: string
  name?: string | null
  detail?: Record<string, unknown>
  createdAt?: string
}

interface AgentEventPage {
  events: PersistedAgentEvent[]
  nextCursor: number | null
  hasMore: boolean
}

export interface AgentReplayProjection {
  steps: GenerationStep[]
  activities: Array<Omit<GenerationActivity, 'id'>>
  terminalStatus?: string
}

const PAGE_SIZE = 100
const MAX_PAGES = 20

function cursorKey(conversationId: string) {
  const workspaceId = typeof window === 'undefined'
    ? 'default'
    : localStorage.getItem('qianzhi_workspace_id') || 'default'
  return `qianzhi_agent_event_cursor:${workspaceId}:${conversationId}`
}

export function canApplyAgentReplay(
  snapshot: ConversationSnapshot,
  conversationId: string,
) {
  return snapshot.conversationId === conversationId && snapshot.isGenerating
}

export function projectLatestAgentRun(events: PersistedAgentEvent[]): AgentReplayProjection {
  if (!events.length) return { steps: [], activities: [] }
  const uniqueEvents = [...new Map(events.map((event) => [event.id, event])).values()]
    .sort((left, right) => left.id - right.id)
  const latestRunId = uniqueEvents[uniqueEvents.length - 1].runId
  const latest = uniqueEvents.filter((event) => event.runId === latestRunId)
  const steps = new Map<string, GenerationStep>()
  const activities: Array<Omit<GenerationActivity, 'id'>> = []
  let terminalStatus: string | undefined

  const upsertStep = (step: GenerationStep) => {
    const current = steps.get(step.stepId)
    steps.set(step.stepId, {
      ...current,
      ...step,
      label: step.label || current?.label || '',
      description: step.description || current?.description || '',
    })
  }

  for (const event of latest) {
    const timestamp = event.createdAt ? Date.parse(event.createdAt) : Date.now()
    if (event.type === 'model') {
      const completed = event.phase === 'completed'
      upsertStep({
        stepId: 'analyzing',
        label: '分析问题',
        description: '理解当前请求并规划动作',
        status: completed ? (event.status === 'failed' ? 'error' : 'completed') : 'running',
        detail: completed ? '模型分析已完成' : '模型正在分析并规划',
      })
    } else if (event.type === 'tool') {
      const failed = event.status === 'failed'
      upsertStep({
        stepId: 'executing',
        label: '执行操作',
        description: '按需调用工具或子智能体',
        status: failed ? 'error' : event.phase === 'completed' ? 'completed' : 'running',
        detail: `${event.name || '工具'}${event.phase === 'completed' ? ' 已返回结果' : ' 执行中'}`,
      })
      activities.push({
        title: `${event.name || '工具'}${failed ? ' 失败' : event.phase === 'completed' ? ' 完成' : ' 执行中'}`,
        detail: event.phase === 'completed' ? '已从持久事件恢复执行状态' : '正在执行工具',
        kind: failed ? 'error' : event.phase === 'completed' ? 'success' : 'tool',
        stepId: 'executing',
        timestamp,
      })
    } else if (event.type === 'approval') {
      upsertStep({
        stepId: 'executing',
        label: '执行操作',
        description: '按需调用工具或子智能体',
        status: 'running',
        detail: '等待用户审批',
      })
      activities.push({
        title: '等待审批',
        detail: `${event.name || '工具'}需要确认后继续`,
        kind: 'info',
        stepId: 'executing',
        timestamp,
      })
    } else if (event.type === 'run' && event.phase === 'completed') {
      terminalStatus = event.status
    }
  }

  return { steps: [...steps.values()], activities, terminalStatus }
}

export async function replayAgentEvents(conversationId: string) {
  const key = cursorKey(conversationId)
  let cursor = Number(localStorage.getItem(key) || 0)
  if (!Number.isSafeInteger(cursor) || cursor < 0) cursor = 0
  const events: PersistedAgentEvent[] = []

  for (let pageIndex = 0; pageIndex < MAX_PAGES; pageIndex += 1) {
    const page = await apiGet<AgentEventPage>(
      `/agents/events?conversationId=${encodeURIComponent(conversationId)}&after=${cursor}&limit=${PAGE_SIZE}`,
    )
    events.push(...page.events)
    if (page.nextCursor !== null) cursor = page.nextCursor
    if (!page.hasMore) {
      localStorage.setItem(key, String(cursor))
      return projectLatestAgentRun(events)
    }
  }
  throw new Error('Agent 事件积压超过单次恢复上限，请刷新会话历史')
}
