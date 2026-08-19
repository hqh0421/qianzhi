import { apiDelete, apiGet, apiPatch, apiPost, csrfHeaders } from '@/lib/api'
import { publicApiUrl } from '@/lib/api-config'

export type TableColumnType = 'text' | 'number' | 'boolean' | 'date' | 'json'
export type SortDirection = 'asc' | 'desc'

export interface TableColumn {
  id: string
  name: string
  type: TableColumnType
  required?: boolean
  unique?: boolean
  workflowGroupId?: string
}

export interface TableMetadata {
  columnWidths?: Record<string, number>
  columnOrder?: string[]
  pinnedColumns?: string[]
  [key: string]: unknown
}

export interface DataTable {
  id: string
  workspaceId: string
  name: string
  description: string
  schema: { columns: TableColumn[]; workflowGroups?: Record<string, unknown>[] }
  metadata: TableMetadata
  rowCount: number
  maxRows: number
  createdBy?: string | null
  resourceScope?: 'team' | 'personal'
  archivedAt?: string | null
  createdAt?: string | null
  updatedAt?: string | null
}

export interface DataTableRow {
  id: string
  tableId: string
  data: Record<string, unknown>
  position: number
  orderKey: string
  isDraft?: boolean
  createdAt?: string | null
  updatedAt?: string | null
}

export interface TableListResponse {
  tables: DataTable[]
  totalCount: number
}

export interface RowQueryResponse {
  rows: DataTableRow[]
  rowCount: number
  totalCount: number | null
  limit: number
  offset: number
}

function enc(value: string) {
  return encodeURIComponent(value)
}

function authHeaders() {
  const headers = new Headers()
  const token = typeof window !== 'undefined' ? localStorage.getItem('qianzhi_auth_token') : ''
  const workspaceId = typeof window !== 'undefined' ? localStorage.getItem('qianzhi_workspace_id') : ''
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (workspaceId) headers.set('X-Workspace-ID', workspaceId)
  const csrf = csrfHeaders()['X-CSRF-Token']
  if (csrf) headers.set('X-CSRF-Token', csrf)
  return headers
}

export function listTables(search = '') {
  const params = new URLSearchParams()
  if (search.trim()) params.set('search', search.trim())
  params.set('limit', '500')
  return apiGet<TableListResponse>(`/tables?${params.toString()}`)
}

export function getTable(tableId: string) {
  return apiGet<DataTable>(`/tables/${enc(tableId)}`)
}

export function createTable(body: {
  name: string
  description?: string
  schema: { columns: Array<Pick<TableColumn, 'name' | 'type' | 'required' | 'unique'>> }
  metadata?: TableMetadata
  initialRowCount?: number
  resourceScope?: 'team' | 'personal'
}) {
  return apiPost<DataTable>('/tables', body)
}

export function updateTable(
  tableId: string,
  body: { name?: string; description?: string; metadata?: TableMetadata },
) {
  return apiPatch<DataTable>(`/tables/${enc(tableId)}`, body)
}

export function deleteTable(tableId: string) {
  return apiDelete<{ ok: boolean }>(`/tables/${enc(tableId)}`)
}

export function queryRows(
  tableId: string,
  body: {
    filter?: Record<string, unknown>
    sort?: Record<string, SortDirection>
    limit?: number
    offset?: number
    includeTotal?: boolean
  },
) {
  return apiPost<RowQueryResponse>(`/tables/${enc(tableId)}/rows/query`, {
    includeTotal: true,
    limit: 1000,
    offset: 0,
    ...body,
  })
}

export function insertRow(tableId: string, data: Record<string, unknown>, position?: number, allowDraft = false) {
  return apiPost<{ row: DataTableRow }>(`/tables/${enc(tableId)}/rows`, { data, position, allowDraft })
}

export function batchInsertRows(tableId: string, rows: Record<string, unknown>[]) {
  return apiPost<{ rows: DataTableRow[]; insertedCount: number }>(`/tables/${enc(tableId)}/rows/batch`, { rows })
}

export function updateRow(tableId: string, rowId: string, data: Record<string, unknown>) {
  return apiPatch<{ row: DataTableRow }>(`/tables/${enc(tableId)}/rows/${enc(rowId)}`, { data })
}

export function batchUpdateRows(tableId: string, updates: Array<{ rowId: string; data: Record<string, unknown> }>) {
  return apiPatch<{ updatedCount: number; updatedRowIds: string[] }>(`/tables/${enc(tableId)}/rows`, { updates })
}

export function deleteRow(tableId: string, rowId: string) {
  return apiDelete<{ deletedCount: number }>(`/tables/${enc(tableId)}/rows/${enc(rowId)}`)
}

export function deleteRowsByFilter(tableId: string, body: { filter?: Record<string, unknown>; rowIds?: string[]; limit?: number }) {
  return apiPost<{ deletedCount: number; deletedRowIds: string[] }>(`/tables/${enc(tableId)}/rows/delete-by-filter`, {
    filter: body.filter || {},
    rowIds: body.rowIds,
    limit: body.limit,
  })
}

export function addColumn(
  tableId: string,
  column: Pick<TableColumn, 'name' | 'type' | 'required' | 'unique'>,
  position?: number,
) {
  return apiPost<DataTable>(`/tables/${enc(tableId)}/columns`, { column, position })
}

export function updateColumn(
  tableId: string,
  columnId: string,
  updates: Partial<Pick<TableColumn, 'name' | 'type' | 'required' | 'unique'>>,
) {
  return apiPatch<DataTable>(`/tables/${enc(tableId)}/columns`, { columnId, updates })
}

export function deleteColumn(tableId: string, columnId: string) {
  return apiPost<DataTable>(`/tables/${enc(tableId)}/columns/delete`, { columnId })
}

export async function importCsvTable(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  const response = await fetch(publicApiUrl('/tables/import-csv'), {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
    credentials: 'include',
  })
  const payload = await response.json().catch(() => undefined)
  if (!response.ok) throw new Error(payload?.detail || payload?.message || 'CSV 导入失败')
  return payload as DataTable
}

export async function importCsvIntoTable(tableId: string, file: File) {
  const formData = new FormData()
  formData.append('file', file)
  const response = await fetch(publicApiUrl(`/tables/${enc(tableId)}/import-csv`), {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
    credentials: 'include',
  })
  const payload = await response.json().catch(() => undefined)
  if (!response.ok) throw new Error(payload?.detail || payload?.message || 'CSV 导入失败')
  return payload as { table: DataTable; insertedCount: number }
}

export async function downloadTableCsv(tableId: string, fileName = 'table.csv') {
  const response = await fetch(publicApiUrl(`/tables/${enc(tableId)}/export.csv`), {
    method: 'GET',
    headers: authHeaders(),
    credentials: 'include',
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => undefined)
    throw new Error(payload?.detail || payload?.message || 'CSV 导出失败')
  }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName.endsWith('.csv') ? fileName : `${fileName}.csv`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
