import { apiGet, apiPost } from '@/lib/api'

// 计划一等数据结构（AgentOS 阶段一 v3.0）：计划最小面（只读 + 批准/钉住/退役）。
// 后端序列化为 camelCase（agent_plan_service.serialize_plan / serialize_plan_version / serialize_plan_run）。
// 路由前缀 /api/v1/agent-plans；版本不可变（无 PUT/PATCH——守卫在案）。

export type PlanStatus = 'draft' | 'approved' | 'pinned' | 'retired'

export interface PlanStep {
  step?: string
  content?: string
  activeForm?: string
  status?: string
  [key: string]: unknown
}

export interface PinnedSchedule {
  scheduleType?: 'interval' | 'daily' | 'weekly'
  intervalMinutes?: number
  timeOfDay?: string
  weekdays?: number[]
  timezone?: string
  nextRunAt?: string
  maxSteps?: number
  [key: string]: unknown
}

export interface AgentPlan {
  id: string
  workspaceId: string
  conversationId?: string
  threadId?: string
  sourceRunId?: string
  planRevision: number
  status: PlanStatus
  title: string
  steps: PlanStep[]
  pinnedSchedule?: PinnedSchedule | null
  createdBy?: string
  createdAt?: string
  updatedAt?: string
}

export interface PlanVersion extends AgentPlan {
  contentHash: string
}

export interface PlanRun {
  id: string
  status: string
  triggerType: string
  eventSummary: string
  conversationId?: string
  terminalReason: string
  cost: Record<string, unknown>
  startedAt?: string
  finishedAt?: string
  planRevision: number
  contentHash: string
  delivery?: PlanDelivery | null
}

export type PlanDeliveryDecision = 'accepted' | 'returned'

export interface PlanDelivery {
  state: 'pending' | PlanDeliveryDecision
  content: string
  contentHash: string
  canReview: boolean
  reason: string | null
  reviewedBy: string | null
  reviewedAt: string | null
}

export interface PlanAuditView {
  plan: AgentPlan
  events: Array<Record<string, unknown>>
}

export async function listPlans(params?: { conversationId?: string; status?: PlanStatus; offset?: number; limit?: number }) {
  const search = new URLSearchParams()
  if (params?.conversationId) search.set('conversation_id', params.conversationId)
  if (params?.status) search.set('status', params.status)
  if (params?.offset) search.set('offset', String(params.offset))
  if (params?.limit) search.set('limit', String(params.limit))
  const qs = search.toString()
  const data = await apiGet<{ plans: AgentPlan[]; total: number }>(`/agent-plans${qs ? `?${qs}` : ''}`)
  return data
}

export async function getPlan(planId: string) {
  return apiGet<AgentPlan>(`/agent-plans/${encodeURIComponent(planId)}`)
}

export async function getPlanAudit(planId: string, limit = 200) {
  return apiGet<PlanAuditView>(`/agent-plans/${encodeURIComponent(planId)}/audit?limit=${limit}`)
}

export async function listPlanRuns(planId: string, offset = 0, limit = 50, signal?: AbortSignal) {
  return apiGet<{ runs: PlanRun[]; total: number }>(
    `/agent-plans/${encodeURIComponent(planId)}/runs?offset=${offset}&limit=${limit}`,
    { signal },
  )
}

export async function reviewPlanDelivery(
  planId: string,
  runId: string,
  review: { decision: PlanDeliveryDecision; contentHash: string; reason?: string },
) {
  return apiPost<{ delivery: PlanDelivery }>(
    `/agent-plans/${encodeURIComponent(planId)}/runs/${encodeURIComponent(runId)}/review`,
    review,
  )
}

export async function listPlanVersions(planId: string, offset = 0, limit = 100) {
  return apiGet<{ versions: PlanVersion[]; total: number }>(
    `/agent-plans/${encodeURIComponent(planId)}/versions?offset=${offset}&limit=${limit}`,
  )
}

export async function getPlanVersion(planId: string, revision: number) {
  return apiGet<PlanVersion>(`/agent-plans/${encodeURIComponent(planId)}/versions/${revision}`)
}

/** 批准计划（draft → approved；automation.write + CSRF） */
export async function approvePlan(planId: string) {
  return apiPost<AgentPlan>(`/agent-plans/${encodeURIComponent(planId)}/approve`, {})
}

/** 钉住计划（approved → pinned；绑定调度规格） */
export async function pinPlan(planId: string, schedule: PinnedSchedule) {
  return apiPost<AgentPlan>(`/agent-plans/${encodeURIComponent(planId)}/pin`, { schedule })
}

/** 退役计划（pinned/approved/draft → retired；下线后不再入队） */
export async function retirePlan(planId: string) {
  return apiPost<AgentPlan>(`/agent-plans/${encodeURIComponent(planId)}/retire`, {})
}
