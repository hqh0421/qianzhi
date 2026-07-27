'use client'

import Link from 'next/link'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowDownUp,
  ArrowLeft,
  ChevronRight,
  Download,
  File,
  FileCode,
  FilePlus,
  FileText,
  Files,
  Folder,
  FolderPlus,
  Image,
  Loader2,
  Save,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { csrfHeaders } from '@/lib/api'
import { formatDate } from '@/lib/datetime'
import './page.css'

interface FileItem {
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

interface FileListResponse {
  files: FileItem[]
  total: number
}

type SortField = 'name' | 'size' | 'type' | 'created_at' | 'updated_at'
type SortOrder = 'asc' | 'desc'

const typeFilters = [
  { value: 'all', label: '全部类型' },
  { value: 'folder', label: '文件夹' },
  { value: 'document', label: '文档' },
  { value: 'image', label: '图片' },
  { value: 'data', label: '数据' },
  { value: 'code', label: '代码' },
  { value: 'chat', label: '会话上传' },
] as const

function formatFileSize(bytes: number): string {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

function extension(name: string) {
  return name.split('.').pop()?.toLowerCase() || ''
}

function isFolder(item: FileItem) {
  return !item.mime_type || item.mime_type === 'folder'
}

function getFileKind(item: FileItem): 'folder' | 'image' | 'document' | 'data' | 'code' | 'file' {
  if (isFolder(item)) return 'folder'
  const mimeType = item.mime_type || ''
  const ext = extension(item.name)
  if (mimeType.startsWith('image/')) return 'image'
  if (['js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h', 'html', 'css', 'sql', 'sh'].includes(ext)) return 'code'
  if (mimeType.includes('json') || mimeType.includes('xml') || mimeType.includes('csv') || ['json', 'yaml', 'yml', 'xml', 'csv', 'xlsx'].includes(ext)) return 'data'
  if (mimeType.startsWith('text/') || mimeType.includes('markdown') || mimeType === 'application/pdf' || ['txt', 'md', 'pdf', 'doc', 'docx'].includes(ext)) return 'document'
  return 'file'
}

function getTypeInfo(item: FileItem): { label: string; color: string } {
  const kind = getFileKind(item)
  if (kind === 'folder') return { label: '文件夹', color: '#d97706' }
  if (kind === 'image') return { label: '图片', color: '#7c3aed' }
  if (kind === 'code') return { label: '代码', color: '#059669' }
  if (kind === 'data') return { label: '数据', color: '#2563eb' }
  if (kind === 'document') {
    const ext = extension(item.name)
    return { label: ext === 'pdf' ? 'PDF' : '文档', color: ext === 'pdf' ? '#dc2626' : '#4f46e5' }
  }
  return { label: '文件', color: '#64748b' }
}

function getFileIcon(item: FileItem) {
  const kind = getFileKind(item)
  if (kind === 'folder') return <Folder size={18} />
  if (kind === 'image') return <Image size={18} />
  if (kind === 'code' || kind === 'data') return <FileCode size={18} />
  if (kind === 'document') return <FileText size={18} />
  return <File size={18} />
}

function isEditable(item: FileItem): boolean {
  if (isFolder(item)) return false
  const mimeType = item.mime_type || ''
  const ext = extension(item.name)
  if (mimeType.startsWith('text/') || ['json', 'xml', 'csv', 'markdown', 'javascript', 'typescript', 'python', 'yaml'].some((type) => mimeType.includes(type))) return true
  return ['txt', 'md', 'json', 'yaml', 'yml', 'xml', 'csv', 'js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h', 'html', 'css', 'sql', 'sh', 'env', 'toml', 'ini', 'cfg'].includes(ext)
}

export default function FilesPage() {
  const [files, setFiles] = useState<FileItem[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [scopeFilter, setScopeFilter] = useState<'all' | 'team' | 'personal'>('all')
  const [sortField, setSortField] = useState<SortField>('created_at')
  const [sortOrder, setSortOrder] = useState<SortOrder>('desc')
  const [uploading, setUploading] = useState(false)
  const [currentFolderId, setCurrentFolderId] = useState<string | null>(null)
  const [currentFolderName, setCurrentFolderName] = useState('')
  const [folderStack, setFolderStack] = useState<{ id: string | null; name: string }[]>([])
  const [editorOpen, setEditorOpen] = useState(false)
  const [editorFileId, setEditorFileId] = useState('')
  const [editorFileName, setEditorFileName] = useState('')
  const [editorContent, setEditorContent] = useState('')
  const [editorSaving, setEditorSaving] = useState(false)
  const [createKind, setCreateKind] = useState<'file' | 'folder' | null>(null)
  const [createName, setCreateName] = useState('')
  const [createScope, setCreateScope] = useState<'team' | 'personal'>('team')
  const [creating, setCreating] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<FileItem | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const loadFiles = useCallback(async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      params.set('limit', '300')
      if (currentFolderId) params.set('folder_id', currentFolderId)
      if (debouncedSearch) params.set('search', debouncedSearch)
      const res = await fetch(`/api/v1/files/workspace/list?${params.toString()}`, { cache: 'no-store' })
      const data: FileListResponse = await res.json()
      setFiles(data.files || [])
    } catch {
      setFiles([])
    } finally {
      setLoading(false)
    }
  }, [currentFolderId, debouncedSearch])

  useEffect(() => { void loadFiles() }, [loadFiles])

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(search.trim()), 250)
    return () => window.clearTimeout(timer)
  }, [search])

  const displayItems = useMemo(() => {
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
  }, [files, scopeFilter, sortField, sortOrder, typeFilter])

  const stats = useMemo(() => {
    const folders = files.filter(isFolder).length
    const regularFiles = files.length - folders
    const totalSize = files.filter((item) => !isFolder(item)).reduce((sum, item) => sum + (item.size || 0), 0)
    return { folders, regularFiles, totalSize }
  }, [files])

  const handleUpload = useCallback(async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const params = new URLSearchParams()
      if (currentFolderId) params.set('folder_id', currentFolderId)
      const res = await fetch(`/api/v1/files/workspace/upload${params.toString() ? `?${params.toString()}` : ''}`, {
        method: 'POST',
        headers: csrfHeaders(),
        body: formData,
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: '上传失败' }))
        alert(err.detail || '上传失败')
        return
      }
      await loadFiles()
    } catch {
      alert('上传失败，请稍后重试')
    } finally {
      setUploading(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }, [currentFolderId, loadFiles])

  async function handleNewFile() {
    setCreateName('')
    setCreateScope('team')
    setCreateKind('file')
  }

  async function submitCreate() {
    if (!createKind || !createName.trim()) return
    setCreating(true)
    try {
      const isFolder = createKind === 'folder'
      const res = await fetch(isFolder ? '/api/v1/files/workspace/folder' : '/api/v1/files/workspace/create', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
        body: JSON.stringify({ name: createName.trim(), content: '', folder_id: currentFolderId, resource_scope: createScope }),
      })
      if (!res.ok) throw new Error((await res.json().catch(() => ({ detail: '创建失败' }))).detail || '创建失败')
      await loadFiles()
      setCreateKind(null)
    } catch (error) {
      alert(error instanceof Error ? error.message : '创建失败，请稍后重试')
    } finally {
      setCreating(false)
    }
  }

  async function handleNewFolder() {
    setCreateName('')
    setCreateScope('team')
    setCreateKind('folder')
  }

  async function handleDelete(item: FileItem) {
    try {
      const res = await fetch(`/api/v1/files/workspace/${item.id}`, { method: 'DELETE', headers: csrfHeaders() })
      if (!res.ok) throw new Error((await res.json().catch(() => ({ detail: '删除失败' }))).detail || '删除失败')
      await loadFiles()
      setDeleteTarget(null)
    } catch (error) {
      alert(error instanceof Error ? error.message : '删除失败，请稍后重试')
    }
  }

  function handleFolderClick(folder: FileItem) {
    setFolderStack((prev) => [...prev, { id: currentFolderId, name: currentFolderName || '全部文件' }])
    setCurrentFolderId(folder.id)
    setCurrentFolderName(folder.name)
    setSearch('')
    setDebouncedSearch('')
  }

  function handleBreadcrumbClick(index: number) {
    if (index < 0) {
      setCurrentFolderId(null)
      setCurrentFolderName('')
      setFolderStack([])
    } else {
      const target = folderStack[index]
      setCurrentFolderId(target.id)
      setCurrentFolderName(target.id ? target.name : '')
      setFolderStack((prev) => prev.slice(0, index))
    }
    setSearch('')
    setDebouncedSearch('')
  }

  async function handleOpenEditor(file: FileItem) {
    try {
      const res = await fetch(`/api/v1/files/workspace/${file.id}/content`, { cache: 'no-store' })
      if (!res.ok) throw new Error('读取失败')
      const data = await res.json()
      setEditorFileId(file.id)
      setEditorFileName(file.name)
      setEditorContent(data.content || '')
      setEditorOpen(true)
    } catch {
      alert('读取文件内容失败')
    }
  }

  async function handleSaveEditor() {
    setEditorSaving(true)
    try {
      const res = await fetch(`/api/v1/files/workspace/${editorFileId}/content`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
        body: JSON.stringify({ content: editorContent }),
      })
      if (!res.ok) throw new Error('保存失败')
      setEditorOpen(false)
      await loadFiles()
    } catch {
      alert('保存失败')
    } finally {
      setEditorSaving(false)
    }
  }

  return (
    <div className="filesPage">
      <div className="filesShell">
        <div className="filesTopBreadcrumb">
          <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
          <span>/</span>
          <span className="current">文件库</span>
        </div>

        <div className="filesHeader">
          <div className="filesHeaderLeft">
            <div className="filesHeaderIcon"><Files size={20} /></div>
            <div>
              <h1 className="filesHeaderTitle">文件库</h1>
              <p className="filesHeaderDesc">统一管理工作区文件、文件夹和会话上传资产。</p>
            </div>
          </div>
          <div className="filesHeaderActions">
            <input ref={fileInputRef} type="file" hidden onChange={handleUpload} />
            <button className="filesChip" onClick={handleNewFile} type="button"><FilePlus size={14} />新建文件</button>
            <button className="filesChip" onClick={handleNewFolder} type="button"><FolderPlus size={14} />新建文件夹</button>
            <button className="filesChip filesChipPrimary" onClick={() => fileInputRef.current?.click()} disabled={uploading} type="button">
              {uploading ? <Loader2 size={14} className="spin" /> : <Upload size={14} />}
              上传文件
            </button>
          </div>
        </div>

        <div className="filesStatsGrid">
          <div><span>文件</span><strong>{stats.regularFiles}</strong></div>
          <div><span>文件夹</span><strong>{stats.folders}</strong></div>
          <div><span>总大小</span><strong>{formatFileSize(stats.totalSize)}</strong></div>
        </div>

        <div className="filesPanel">
          <div className="filesOptions">
            <div className="filesBreadcrumb">
              <button className={!currentFolderId ? 'filesBreadcrumbCurrent' : 'filesBreadcrumbItem'} onClick={() => handleBreadcrumbClick(-1)} type="button">
                <Files size={14} />
                全部文件
              </button>
              {folderStack.filter((item) => item.id).map((item, index) => (
                <span key={item.id} className="filesBreadcrumbSegment">
                  <ChevronRight size={12} className="filesBreadcrumbSep" />
                  <button className="filesBreadcrumbItem" onClick={() => handleBreadcrumbClick(index)} type="button">{item.name}</button>
                </span>
              ))}
              {currentFolderId ? (
                <span className="filesBreadcrumbSegment">
                  <ChevronRight size={12} className="filesBreadcrumbSep" />
                  <span className="filesBreadcrumbCurrent">{currentFolderName}</span>
                </span>
              ) : null}
            </div>

            <div className="filesControls">
              <label className="filesSearch">
                <Search className="filesSearchIcon" size={14} />
                <input type="text" placeholder="搜索文件..." value={search} onChange={(event) => setSearch(event.target.value)} />
              </label>
              <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
                {typeFilters.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
              <select value={scopeFilter} onChange={(event) => setScopeFilter(event.target.value as typeof scopeFilter)}><option value="all">全部归属</option><option value="team">团队共享</option><option value="personal">个人</option></select>
              <select value={sortField} onChange={(event) => setSortField(event.target.value as SortField)}>
                <option value="created_at">创建时间</option>
                <option value="updated_at">更新时间</option>
                <option value="name">名称</option>
                <option value="size">大小</option>
                <option value="type">类型</option>
              </select>
              <button className="filesSortButton" onClick={() => setSortOrder((value) => value === 'asc' ? 'desc' : 'asc')} title="切换排序方向" type="button">
                <ArrowDownUp size={14} />
                {sortOrder === 'asc' ? '升序' : '降序'}
              </button>
            </div>
          </div>

          {loading ? (
            <div className="filesLoader"><Loader2 size={24} className="spin" /></div>
          ) : displayItems.length === 0 ? (
            <div className="filesEmpty">
              <Files size={38} />
              <p>{search || typeFilter !== 'all' ? '没有匹配的文件' : '这里还没有文件'}</p>
              {!search && typeFilter === 'all' ? (
                <div className="filesEmptyActions">
                  <button className="filesChip filesChipPrimary" onClick={() => fileInputRef.current?.click()} type="button"><Upload size={14} />上传文件</button>
                  <button className="filesChip" onClick={handleNewFolder} type="button"><FolderPlus size={14} />新建文件夹</button>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="filesCards filesList">
              <div className="filesListHeader" role="row">
                <span className="filesListNameHeader">名称</span>
                <span>类型</span>
                <span>大小</span>
                <span>归属</span>
                <span>更新时间</span>
                <span>操作</span>
              </div>
              {displayItems.map((item) => {
                const folder = isFolder(item)
                const typeInfo = getTypeInfo(item)
                return (
                  <div
                    key={item.id}
                    className={`filesCard ${folder ? 'folder' : ''}`}
                    onClick={folder ? () => handleFolderClick(item) : undefined}
                    onKeyDown={(event) => {
                      if (!folder || (event.key !== 'Enter' && event.key !== ' ')) return
                      event.preventDefault()
                      handleFolderClick(item)
                    }}
                    role={folder ? 'button' : undefined}
                    tabIndex={folder ? 0 : undefined}
                  >
                    <div className="filesCardTop">
                      <div className="filesCardIcon" style={{ color: typeInfo.color, background: `${typeInfo.color}12` }}>
                        {getFileIcon(item)}
                      </div>
                      <div className="filesCardActions" onClick={(event) => event.stopPropagation()}>
                        {!folder && (
                          <a className="filesActionBtn" href={`/api/v1/files/workspace/${item.id}/download`} title="下载">
                            <Download size={14} />
                          </a>
                        )}
                        {isEditable(item) ? (
                          <button className="filesActionBtn" onClick={() => handleOpenEditor(item)} title="编辑" type="button">
                            <FileText size={14} />
                          </button>
                        ) : null}
                        <button className="filesActionBtn filesDeleteBtn" onClick={() => setDeleteTarget(item)} title="删除" type="button">
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                    <div className="filesCardName" title={item.name}>{item.name}</div>
                    <div className="filesCardMeta">
                      <span className="filesTypeBadge" style={{ color: typeInfo.color, background: `${typeInfo.color}12` }}>{typeInfo.label}</span>
                      {item.metadata?.source === 'chat_attachment' ? <span className="filesSourceBadge">会话上传</span> : null}
                    </div>
                    <div className="filesCardFooter">
                      <span>{folder ? '—' : formatFileSize(item.size)}</span>
                      <span>{item.resource_scope === 'personal' ? '个人' : '团队'} · {item.created_by || '我'}</span>
                      <span>{formatDate(item.updated_at || item.created_at)}</span>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>

      {editorOpen ? (
        <div className="filesEditorOverlay" onClick={() => setEditorOpen(false)}>
          <div className="filesEditorModal" onClick={(event) => event.stopPropagation()}>
            <div className="filesEditorHeader">
              <div className="filesEditorTitle"><FileText size={16} /><span>编辑：{editorFileName}</span></div>
              <div className="filesEditorActions">
                <button className="filesEditorSave" onClick={handleSaveEditor} disabled={editorSaving} type="button">
                  {editorSaving ? <Loader2 size={14} className="spin" /> : <Save size={14} />}
                  保存
                </button>
                <button className="filesEditorClose" onClick={() => setEditorOpen(false)} type="button"><X size={16} /></button>
              </div>
            </div>
            <textarea className="filesEditorContent" value={editorContent} onChange={(event) => setEditorContent(event.target.value)} spellCheck={false} />
          </div>
        </div>
      ) : null}
      {createKind ? <div className="filesCreateOverlay" onMouseDown={() => !creating && setCreateKind(null)}><section className="filesCreateModal" role="dialog" aria-modal="true" onMouseDown={event => event.stopPropagation()}><div className="filesCreateHeader"><div><h2>新建{createKind === 'folder' ? '文件夹' : '文件'}</h2><p>选择归属后，资源会按工作区权限规则管理。</p></div><button onClick={() => setCreateKind(null)} disabled={creating} type="button"><X size={17} /></button></div><label className="filesCreateField"><span>名称</span><input autoFocus placeholder={createKind === 'folder' ? '例如：项目资料' : '例如：notes.txt'} value={createName} onChange={event => setCreateName(event.target.value)} /></label><fieldset className="filesCreateScope"><legend>资源归属</legend><label className={createScope === 'team' ? 'active' : ''}><input checked={createScope === 'team'} name="file-scope" type="radio" onChange={() => setCreateScope('team')} /><span>工作区团队共享</span><small>管理员与所有者可删除</small></label><label className={createScope === 'personal' ? 'active' : ''}><input checked={createScope === 'personal'} name="file-scope" type="radio" onChange={() => setCreateScope('personal')} /><span>仅当前个人</span><small>仅在你的个人资源中使用</small></label></fieldset><div className="filesCreateActions"><button className="filesChip" disabled={creating} onClick={() => setCreateKind(null)} type="button">取消</button><button className="filesChip filesChipPrimary" disabled={creating || !createName.trim()} onClick={() => void submitCreate()} type="button">{creating ? '创建中...' : '创建'}</button></div></section></div> : null}
      {deleteTarget ? <div className="filesCreateOverlay" onMouseDown={() => setDeleteTarget(null)}><section className="filesDeleteModal" role="alertdialog" aria-modal="true" onMouseDown={event => event.stopPropagation()}><div className="filesDeleteIcon"><Trash2 size={19} /></div><div><h2>删除{isFolder(deleteTarget) ? '文件夹' : '文件'}？</h2><p>“{deleteTarget.name}”将被永久删除，无法恢复。</p></div><div className="filesCreateActions"><button className="filesChip" onClick={() => setDeleteTarget(null)} type="button">取消</button><button className="filesDeleteButton" onClick={() => void handleDelete(deleteTarget)} type="button">删除</button></div></section></div> : null}
    </div>
  )
}
