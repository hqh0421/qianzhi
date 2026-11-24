export interface FileItem {
  id: string
  name: string
  size: number
  mime_type: string
  folder_id: string | null
  created_at: string
  updated_at: string
  metadata: Record<string, any>
  created_by?: string | null
  resource_scope?: 'team' | 'personal'
}

export interface FileListResponse {
  files: FileItem[]
  total: number
}

export type FileKind = 'folder' | 'image' | 'document' | 'data' | 'code' | 'file'
export type FileScopeFilter = 'all' | 'team' | 'personal'
export type SortField = 'name' | 'size' | 'type' | 'created_at' | 'updated_at'
export type SortOrder = 'asc' | 'desc'

export const typeFilters = [
  { value: 'all', label: '全部类型' },
  { value: 'folder', label: '文件夹' },
  { value: 'document', label: '文档' },
  { value: 'image', label: '图片' },
  { value: 'data', label: '数据' },
  { value: 'code', label: '代码' },
  { value: 'chat', label: '会话上传' },
] as const

export function formatFileSize(bytes: number): string {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

export function getFileExtension(name: string) {
  return name.split('.').pop()?.toLowerCase() || ''
}

export function isFolder(item: FileItem) {
  return !item.mime_type || item.mime_type === 'folder'
}

/** Office 二进制文档 mime（Word/PPT/Excel，新旧格式），永不视为可编辑文本或数据。 */
function isOfficeMime(mime: string): boolean {
  return [
    'wordprocessingml', 'presentationml', 'spreadsheetml', 'officedocument',
    'msword', 'ms-powerpoint', 'ms-excel', 'vnd.oasis.opendocument',
  ].some((token) => mime.includes(token))
}

const OFFICE_EXTENSIONS = ['doc', 'docx', 'ppt', 'pptx', 'odp', 'ods', 'odt']

export function getFileKind(item: FileItem): FileKind {
  if (isFolder(item)) return 'folder'
  const mimeType = (item.mime_type || '').toLowerCase()
  const ext = getFileExtension(item.name)
  if (mimeType.startsWith('image/')) return 'image'
  // Office 文档必须先于 data 判定：openxml mime 含子串 'xml'，否则会被误归为数据
  if (isOfficeMime(mimeType) || OFFICE_EXTENSIONS.includes(ext)) return 'document'
  if (['js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h', 'html', 'css', 'sql', 'sh'].includes(ext)) return 'code'
  if (mimeType.includes('json') || mimeType.includes('xml') || mimeType.includes('csv') || ['json', 'yaml', 'yml', 'xml', 'csv', 'xlsx'].includes(ext)) return 'data'
  if (mimeType.startsWith('text/') || mimeType.includes('markdown') || mimeType === 'application/pdf' || ['txt', 'md', 'pdf'].includes(ext)) return 'document'
  return 'file'
}

export function getTypeInfo(item: FileItem): { label: string; color: string } {
  const kind = getFileKind(item)
  if (kind === 'folder') return { label: '文件夹', color: '#d97706' }
  if (kind === 'image') return { label: '图片', color: '#7c3aed' }
  if (kind === 'code') return { label: '代码', color: '#059669' }
  if (kind === 'data') return { label: '数据', color: '#2563eb' }
  if (kind === 'document') {
    const ext = getFileExtension(item.name)
    return { label: ext === 'pdf' ? 'PDF' : '文档', color: ext === 'pdf' ? '#dc2626' : '#4f46e5' }
  }
  return { label: '文件', color: '#64748b' }
}

export function isEditable(item: FileItem): boolean {
  if (isFolder(item)) return false
  const mimeType = (item.mime_type || '').toLowerCase()
  const ext = getFileExtension(item.name)
  // Office 二进制一票否决：openxml 的 'xml' 子串会让下方判断误判可编辑，
  // 点编辑后 content 端点按 utf-8 解码必然失败
  if (isOfficeMime(mimeType) || OFFICE_EXTENSIONS.includes(ext)) return false
  if (mimeType.startsWith('text/') || ['json', 'xml', 'csv', 'markdown', 'javascript', 'typescript', 'python', 'yaml'].some((type) => mimeType.includes(type))) return true
  return ['txt', 'md', 'json', 'yaml', 'yml', 'xml', 'csv', 'js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h', 'html', 'css', 'sql', 'sh', 'env', 'toml', 'ini', 'cfg'].includes(ext)
}

/** 可在弹窗内直接内嵌预览的文件：文本 / 图片 / PDF。
 * Office 二进制不在内嵌范围（走下载引导；PPT 生成物另有 skill 自带预览）。 */
export function isPreviewableFile(item: FileItem): boolean {
  if (isFolder(item)) return false
  const mimeType = (item.mime_type || '').toLowerCase()
  const ext = getFileExtension(item.name)
  if (mimeType.startsWith('text/') || mimeType.startsWith('image/') || mimeType.includes('pdf')) return true
  if (OFFICE_EXTENSIONS.includes(ext)) return false
  return ['md', 'txt', 'csv', 'json', 'yaml', 'yml', 'html', 'pdf'].includes(ext)
}

type FileDisplayOptions = {
  scopeFilter: FileScopeFilter
  typeFilter: string
  sortField: SortField
  sortOrder: SortOrder
}

export function getDisplayFileItems(files: FileItem[], options: FileDisplayOptions) {
  const { scopeFilter, sortField, sortOrder, typeFilter } = options
  const filtered = files.filter((item) => {
    if (scopeFilter !== 'all' && (item.resource_scope || 'team') !== scopeFilter) return false
    if (typeFilter === 'all') return true
    if (typeFilter === 'chat') return item.metadata?.source === 'chat_attachment'
    return getFileKind(item) === typeFilter
  })

  return [...filtered].sort((a, b) => {
    const folderWeight = Number(isFolder(b)) - Number(isFolder(a))
    if (folderWeight !== 0) return folderWeight
    let result = 0
    if (sortField === 'name') result = a.name.localeCompare(b.name, 'zh-Hans-CN')
    if (sortField === 'size') result = (a.size || 0) - (b.size || 0)
    if (sortField === 'type') result = getTypeInfo(a).label.localeCompare(getTypeInfo(b).label, 'zh-Hans-CN')
    if (sortField === 'created_at') result = new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
    if (sortField === 'updated_at') result = new Date(a.updated_at).getTime() - new Date(b.updated_at).getTime()
    return sortOrder === 'asc' ? result : -result
  })
}

export function getFileStats(files: FileItem[]) {
  const folders = files.filter(isFolder).length
  const regularFiles = files.length - folders
  const totalSize = files.filter((item) => !isFolder(item)).reduce((sum, item) => sum + (item.size || 0), 0)
  return { folders, regularFiles, totalSize }
}
