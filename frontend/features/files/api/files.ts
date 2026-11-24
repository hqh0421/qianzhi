import {
  apiDeleteResponse,
  apiGetResponse,
  apiPostFormDataResponse,
  apiPostResponse,
  apiPutResponse,
} from '@/lib/api'
import type { FileListResponse } from '@/features/files/model/files'
import type { ResourceImpact } from '@/lib/model/resource-impact'

export type { ResourceImpact } from '@/lib/model/resource-impact'

export const filePaths = {
  list: (folderId: string | null, search: string) => {
    const params = new URLSearchParams()
    params.set('limit', '300')
    if (folderId) params.set('folder_id', folderId)
    if (search) params.set('search', search)
    return `/api/v1/files/workspace/list?${params.toString()}`
  },
  upload: (folderId: string | null) => {
    const params = new URLSearchParams()
    if (folderId) params.set('folder_id', folderId)
    return `/api/v1/files/workspace/upload${params.toString() ? `?${params.toString()}` : ''}`
  },
  create: '/api/v1/files/workspace/create',
  folder: '/api/v1/files/workspace/folder',
  file: (fileId: string) => `/api/v1/files/workspace/${fileId}`,
  impact: (fileId: string) => `/api/v1/files/workspace/${fileId}/impact`,
  content: (fileId: string) => `/api/v1/files/workspace/${fileId}/content`,
  preview: (fileId: string) => `/api/v1/files/workspace/${fileId}/preview`,
  download: (fileId: string) => `/api/v1/files/workspace/${fileId}/download`,
}

export function listWorkspaceFiles(folderId: string | null, search: string) {
  return apiGetResponse(filePaths.list(folderId, search), { cache: 'no-store' })
    .then(response => response.json() as Promise<FileListResponse>)
}

export function uploadWorkspaceFile(file: File, folderId: string | null) {
  const formData = new FormData()
  formData.append('file', file)
  return apiPostFormDataResponse(filePaths.upload(folderId), formData)
}

type CreateWorkspaceFileInput = {
  name: string
  content: string
  folder_id: string | null
  resource_scope: 'team' | 'personal'
}

export function createWorkspaceFile(kind: 'file' | 'folder', input: CreateWorkspaceFileInput) {
  return apiPostResponse(kind === 'folder' ? filePaths.folder : filePaths.create, input)
}

export function getWorkspaceFileImpact(fileId: string) {
  return apiGetResponse(filePaths.impact(fileId), { cache: 'no-store' }).then(async response => {
    if (!response.ok) throw new Error((await response.json().catch(() => ({ detail: '影响分析失败' }))).detail || '影响分析失败')
    return response.json() as Promise<ResourceImpact>
  })
}

export function deleteWorkspaceFile(fileId: string, impactHash = '') {
  const params = new URLSearchParams()
  if (impactHash) params.set('impactHash', impactHash)
  return apiDeleteResponse(`${filePaths.file(fileId)}${params.toString() ? `?${params}` : ''}`)
}

export function readWorkspaceFileContent(fileId: string) {
  return apiGetResponse(filePaths.content(fileId), { cache: 'no-store' })
}

export function saveWorkspaceFileContent(fileId: string, content: string) {
  return apiPutResponse(filePaths.content(fileId), { content })
}
