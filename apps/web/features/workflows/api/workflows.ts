import { apiDelete, apiGet, apiPatch, apiPut } from '@/lib/api'
import type { WorkflowDefinition } from '@/lib/workflows'

export const workflowPaths = {
  collection: '/workflows',
  nodeSchemas: '/workflows/node-schemas',
  detail: (workflowId: string) => `/workflows/${workflowId}`,
  encodedDetail: (workflowId: string) => `/workflows/${encodeURIComponent(workflowId)}`,
  state: (workflowId: string) => `/workflows/${workflowId}/state`,
}

export function getWorkflowNodeSchemas<T>() {
  return apiGet<{ nodes?: T }>(workflowPaths.nodeSchemas)
}

export function listWorkflows() {
  return apiGet<{ workflows?: WorkflowDefinition[] }>(workflowPaths.collection)
}

export function getWorkflow(workflowId: string) {
  return apiGet<WorkflowDefinition & { error?: string }>(workflowPaths.encodedDetail(workflowId))
}

export function saveWorkflowState(workflowId: string, payload: Omit<WorkflowDefinition, 'pinned' | 'pinnedAt'>) {
  return apiPut<{ workflow?: WorkflowDefinition }>(workflowPaths.state(workflowId), payload)
}

export function patchWorkflow(workflowId: string, patch: { name?: string; pinned?: boolean }) {
  return apiPatch<{ workflow?: WorkflowDefinition }>(workflowPaths.detail(workflowId), patch)
}

export function patchWorkflowRequired(workflowId: string, patch: { name?: string; pinned?: boolean }) {
  return apiPatch<{ workflow: WorkflowDefinition }>(workflowPaths.detail(workflowId), patch)
}

export function deleteWorkflowRequest(workflowId: string) {
  return apiDelete(workflowPaths.detail(workflowId))
}
