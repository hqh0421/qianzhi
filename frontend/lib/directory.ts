import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '@/lib/api'

// 企业组织目录（模块 01 §9 · 01/FR-V2-3）：目录事实源在 Casdoor，
// 千智为只读消费 + 薄管理代理（写路径转发 Casdoor Admin API）。

export interface DirectoryGroup {
  name: string
  displayName: string
  parentId?: string
  [key: string]: unknown
}

export interface DirectoryTree {
  enabled: boolean
  stale?: boolean
  reason?: string
  error?: string
  org?: string
  orgDisplayName?: string
  groups: DirectoryGroup[]
}

export interface DirectoryBinding {
  bound: boolean
  casdoorOrgName?: string
  enabled?: boolean
}

export const getDirectoryTree = (forceRefresh = false) =>
  apiGet<DirectoryTree>(`/directory/tree${forceRefresh ? '?forceRefresh=true' : ''}`)

export const refreshDirectory = () => apiPost<DirectoryTree>('/directory/refresh')

export const getBinding = () => apiGet<DirectoryBinding>('/directory/binding')

export const setBinding = (casdoorOrgName: string) =>
  apiPut<{ bound: boolean; casdoorOrgName: string }>('/directory/binding', { casdoorOrgName })

export interface GroupWriteBody {
  name: string
  displayName: string
  parentId?: string
}

export const createGroup = (body: GroupWriteBody) => apiPost<{ ok: boolean }>('/directory/groups', body)

export const updateGroup = (body: GroupWriteBody) => apiPatch<{ ok: boolean }>('/directory/groups', body)

export const deleteGroup = (name: string) =>
  apiDelete<{ ok: boolean }>(`/directory/groups?name=${encodeURIComponent(name)}`)

export const setMemberGroup = (userName: string, group: string) =>
  apiPost<{ ok: boolean }>('/directory/groups/member', { userName, group })
