import { apiGet, apiPost } from '@/lib/api'

/** 一键优化（FR-18）。后端把任务集、模型、判定全部收起来，请求体通常为空。 */
export interface OptimizationStartRequest {
  subagentId?: string
  focus?: string
  budgetTokens?: number
  maxCandidates?: number
  modelConfigId?: string
}

export interface OptimizationStartResult {
  id: string
  subagentId: string
  status: string
  phase: string
  dispatched: boolean
  message: string
}

export interface OptimizationProgress {
  percent: number
  stage: string
  stageLabel: string
  baseline?: Record<string, number | string | boolean>
  candidates?: Record<string, number | string | boolean>
}

export interface OptimizationDetail {
  id: string
  subagentId: string
  status: string
  phase: string
  focus: string
  budgetTokens: number
  baselineExperimentId: string | null
  candidateExperimentId: string | null
  progress: OptimizationProgress
  recommendation: string
  recommendationLabel: string
  eligibleCandidateIds: string[]
  errorCode: string
  errorMessage: string
  createdAt: string | null
  updatedAt: string | null
}

export interface HarnessRelease {
  id: string
  subagentId: string
  revision: number
  status: string
}

const RSI = '/agents/registry/rsi'

export function startOptimization(body: OptimizationStartRequest = {}) {
  return apiPost<OptimizationStartResult>(`${RSI}/optimizations`, body)
}

export function getOptimization(id: string) {
  return apiGet<OptimizationDetail>(`${RSI}/optimizations/${id}`)
}

export function listOptimizations(limit = 10) {
  return apiGet<OptimizationDetail[]>(`${RSI}/optimizations?limit=${limit}`)
}

/** 采纳永远由人点按钮触发（FR-14），服务端会回表复核门禁结论。 */
export function adoptCandidate(experimentId: string, candidateId: string) {
  return apiPost<HarnessRelease>(`${RSI}/experiments/${experimentId}/adopt`, { candidateId })
}

export function rollbackRelease(subagentId: string) {
  return apiPost<HarnessRelease>(`${RSI}/subagents/${subagentId}/rollback`, { reason: '面板一键回滚' })
}

export function listReleases(subagentId: string) {
  return apiGet<HarnessRelease[]>(`${RSI}/subagents/${subagentId}/releases`)
}
