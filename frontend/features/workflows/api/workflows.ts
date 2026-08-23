import { apiDelete, apiGet, apiPatch, apiPost, apiPostFormDataResponse, apiPut } from '@/lib/api'
import type { WorkflowDefinition } from '@/lib/workflows'
import type { UploadedRunFile } from '@/features/workflows/model/canvas-editor'

export const workflowPaths = {
  collection: '/workflows',
  runFileUpload: '/files/upload',
  nodeSchemas: '/workflows/node-schemas',
  detail: (workflowId: string) => `/workflows/${workflowId}`,
  encodedDetail: (workflowId: string) => `/workflows/${encodeURIComponent(workflowId)}`,
  state: (workflowId: string) => `/workflows/${workflowId}/state`,
  publication: (workflowId: string) => `/workflows/${workflowId}/tool-publications`,
  publicationPreview: (workflowId: string) => `/workflows/${workflowId}/tool-publications/preview`,
  activatePublicationRevision: (workflowId: string, revisionId: string) => (
    `/workflows/${workflowId}/tool-publications/revisions/${encodeURIComponent(revisionId)}/activate`
  ),
}

export async function uploadWorkflowRunFile(file: File): Promise<UploadedRunFile> {
  const formData = new FormData()
  formData.append('file', file)
  const response = await apiPostFormDataResponse(workflowPaths.runFileUpload, formData)
  const data = await response.json().catch(() => ({})) as {
    detail?: string
    name?: string
    size?: number
    url?: string
  }
  if (!response.ok || !data.url) {
    throw new Error(data.detail || '文件上传失败，请重试。')
  }
  return {
    name: data.name || file.name,
    size: data.size ?? file.size,
    url: data.url,
  }
}

export type WorkflowPublicationPreview = {
  sourceWorkflowHash: string
  nextVersion: number
  currentToolKey?: string | null
  currentDisplayName?: string | null
  currentDescription?: string | null
  warnings?: string[]
}

export type WorkflowPublicationInput = {
  toolKey: string
  displayName: string
  description: string
  version: number
  sourceWorkflowHash: string
  toolEnabled: boolean
  assistantEnabled: boolean
  apiEnabled: boolean
  assistantWelcomeMessage: string
}

export type WorkflowPublicationResult = {
  registryName: string
  revisions: Array<{ version: number; active: boolean }>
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

export function previewWorkflowPublication(workflowId: string) {
  return apiPost<WorkflowPublicationPreview>(workflowPaths.publicationPreview(workflowId), {})
}

export function getWorkflowPublication<T>(workflowId: string) {
  return apiGet<T>(workflowPaths.publication(workflowId))
}

export function publishWorkflow(workflowId: string, input: WorkflowPublicationInput) {
  return apiPost<WorkflowPublicationResult>(workflowPaths.publication(workflowId), input)
}

export function setWorkflowPublicationEnabled<T>(workflowId: string, enabled: boolean) {
  return apiPatch<T>(workflowPaths.publication(workflowId), { enabled })
}

export function activateWorkflowPublicationRevision<T>(workflowId: string, revisionId: string) {
  return apiPost<T>(workflowPaths.activatePublicationRevision(workflowId, revisionId), {})
}

export function deleteWorkflowPublication(workflowId: string) {
  return apiDelete(workflowPaths.publication(workflowId))
}
