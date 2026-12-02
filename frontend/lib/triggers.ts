import { apiDelete, apiGet, apiPatch, apiPost } from '@/lib/api'

// 常驻任务与事件触发（模块 17）：后端序列化为 camelCase（agent_trigger.serialize_trigger）。
export type TriggerType = 'cron' | 'webhook' | 'event'
export type TriggerTargetType = 'agent' | 'workflow'

export interface TriggerBudget {
  maxSteps: number
  maxTokens: number
  maxDurationSeconds: number
  maxToolCalls: number
  monthlyBudgetRuns?: number
}

export interface AgentTrigger {
  id: string
  workspaceId: string
  name: string
  triggerType: TriggerType
  enabled: boolean
  status: 'active' | 'paused' | 'circuit_open'
  pausedReason: string
  scheduleType?: 'interval' | 'daily' | 'weekly'
  intervalMinutes?: number
  timeOfDay?: string
  weekdays: number[]
  timezone: string
  nextRunAt?: string
  lastRunAt?: string
  lastRunId?: string
  lastStatus?: string
  lastError: string
  eventType?: string
  eventFilter: Record<string, unknown>
  targetType: TriggerTargetType
  targetId: string
  inputMapping: Record<string, unknown>
  budget: Record<string, number>
  minIntervalSeconds: number
  maxConcurrency: number
  idempotencyWindowSeconds: number
  consecutiveFailures: number
  circuitPausedAt?: string
  circuitLastError: string
  filteredCount?: number
  hasWebhookSecret: boolean
  createdAt?: string
  updatedAt?: string
  /** 仅创建/轮换响应中出现一次 */
  webhookSecret?: string
}

export interface TriggerRun {
  id: string
  triggerId: string
  triggerType: TriggerType
  eventType?: string
  eventSummary: string
  inputSnapshot: Record<string, unknown>
  runRefType?: 'agent_session' | 'workflow_run'
  runRefId?: string
  /** FR-11 接管入口：agent 目标的会话 ID */
  conversationId?: string | null
  status: string
  terminalReason: string
  cost: Record<string, number>
  startedAt?: string
  finishedAt?: string
  createdAt?: string
}

export interface TriggerStats {
  month: string
  runs: number
  byStatus: Record<string, number>
  budget: {
    monthlyBudgetRuns: number
    used: number
    usedRatio?: number
    alerts: { at80: boolean; at100: boolean }
  }
}

export const listTriggers = () =>
  apiGet<{ items: AgentTrigger[]; total: number }>('/agent-triggers')

export const createTrigger = (
  body: Record<string, unknown>,
): Promise<AgentTrigger & { webhookSecret?: string }> =>
  apiPost('/agent-triggers', body)

export const updateTrigger = (id: string, body: Record<string, unknown>) =>
  apiPatch<AgentTrigger>(`/agent-triggers/${id}`, body)

export const deleteTrigger = (id: string) => apiDelete<{ ok: boolean }>(`/agent-triggers/${id}`)

export const enableTrigger = (id: string) => apiPost<AgentTrigger>(`/agent-triggers/${id}/enable`)

export const disableTrigger = (id: string) => apiPost<AgentTrigger>(`/agent-triggers/${id}/disable`)

export const rotateWebhookSecret = (id: string) =>
  apiPost<AgentTrigger & { webhookSecret: string }>(`/agent-triggers/${id}/rotate-secret`)

/** FR-15：立即运行（manual 源，不走去重） */
export const fireTriggerNow = (id: string) =>
  apiPost<{ status: string; runId?: string; result?: string }>(`/agent-triggers/${id}/fire`)

/** FR-15：一键回放（以历史运行的输入快照再跑一次） */
export const replayTriggerRun = (id: string, runId: string) =>
  apiPost<{ status: string; runId?: string; result?: string }>(
    `/agent-triggers/${id}/runs/${runId}/replay`,
  )

export const cancelTriggerRun = (id: string, runId: string) =>
  apiPost<TriggerRun>(`/agent-triggers/${id}/runs/${runId}/cancel`)

export const listTriggerRuns = (id: string) =>
  apiGet<{ items: TriggerRun[]; total: number }>(`/agent-triggers/${id}/runs`)

export const getTriggerStats = (id: string) => apiGet<TriggerStats>(`/agent-triggers/${id}/stats`)
