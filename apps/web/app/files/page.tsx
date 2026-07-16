'use client'

import Link from 'next/link'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Files,
  Upload,
  FolderPlus,
  FilePlus,
  Trash2,
  Search,
  ArrowLeft,
  ChevronRight,
  Folder,
  FileText,
  File,
  Image,
  FileCode,
  Loader2,
  X,
  Save,
} from 'lucide-react'
import { formatDate } from '@/lib/datetime'
import { csrfHeaders } from '@/lib/api'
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
}

interface FileListResponse {
  files: FileItem[]
  total: number
}

function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  if (bytes < 1024 * 1024 * 1024) return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
  return (bytes / (1024 * 1024 * 1024)).toFixed(1) + ' GB'
}

function getFileTypeInfo(mimeType: string, name: string): { label: string; color: string } {
  if (!mimeType) {
    const ext = name.split('.').pop()?.toLowerCase() || ''
    if (['md', 'markdown'].includes(ext)) return { label: 'Markdown', color: '#6366f1' }
    if (['pdf'].includes(ext)) return { label: 'PDF', color: '#ef4444' }
    if (['txt'].includes(ext)) return { label: '文本', color: '#6b7280' }
    if (['json', 'yaml', 'yml', 'xml', 'csv'].includes(ext)) return { label: '数据', color: '#f59e0b' }
    if (['js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h'].includes(ext)) return { label: '代码', color: '#10b981' }
    return { label: '文件', color: '#6b7280' }
  }
  if (mimeType.startsWith('image/')) return { label: '图片', color: '#8b5cf6' }
  if (mimeType === 'application/pdf') return { label: 'PDF', color: '#ef4444' }
  if (mimeType.includes('markdown') || mimeType.includes('md')) return { label: 'Markdown', color: '#6366f1' }
  if (mimeType.startsWith('text/')) return { label: '文本', color: '#6b7280' }
  if (mimeType.includes('json') || mimeType.includes('xml') || mimeType.includes('csv')) return { label: '数据', color: '#f59e0b' }
  if (mimeType.includes('javascript') || mimeType.includes('typescript') || mimeType.includes('python')) return { label: '代码', color: '#10b981' }
  return { label: mimeType.split('/').pop() || '文件', color: '#6b7280' }
}

function getFileIcon(mimeType: string, name: string) {
  if (!mimeType) {
    const ext = name.split('.').pop()?.toLowerCase() || ''
    if (['md', 'markdown'].includes(ext)) return <FileText size={16} style={{ color: '#6366f1' }} />
    if (['js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h'].includes(ext)) return <FileCode size={16} style={{ color: '#10b981' }} />
    if (['json', 'yaml', 'yml', 'xml', 'csv'].includes(ext)) return <FileCode size={16} style={{ color: '#f59e0b' }} />
    return <File size={16} style={{ color: '#6b7280' }} />
  }
  if (mimeType.startsWith('image/')) return <Image size={16} style={{ color: '#8b5cf6' }} />
  if (mimeType === 'application/pdf') return <FileText size={16} style={{ color: '#ef4444' }} />
  if (mimeType.includes('markdown') || mimeType.includes('md')) return <FileText size={16} style={{ color: '#6366f1' }} />
  if (mimeType.startsWith('text/')) return <FileText size={16} style={{ color: '#6b7280' }} />
  if (mimeType.includes('json') || mimeType.includes('xml') || mimeType.includes('csv')) return <FileCode size={16} style={{ color: '#f59e0b' }} />
  if (mimeType.includes('javascript') || mimeType.includes('typescript') || mimeType.includes('python')) return <FileCode size={16} style={{ color: '#10b981' }} />
  return <File size={16} style={{ color: '#6b7280' }} />
}

/** 判断文件是否可编辑（文本类文件） */
function isEditable(mimeType: string, name: string): boolean {
  const editableTypes = ['text/', 'json', 'xml', 'csv', 'markdown', 'javascript', 'typescript', 'python', 'yaml', 'yml']
  if (editableTypes.some(t => (mimeType || '').includes(t))) return true
  const ext = name.split('.').pop()?.toLowerCase() || ''
  return ['txt', 'md', 'json', 'yaml', 'yml', 'xml', 'csv', 'js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h', 'html', 'css', 'sql', 'sh', 'env', 'toml', 'ini', 'cfg'].includes(ext)
}

/** Grid column template matching sim's Resource pattern */
const GRID_TEMPLATE = '1.15fr 0.85fr 1fr 1fr 80px'

export default function FilesPage() {
  const [files, setFiles] = useState<FileItem[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [uploading, setUploading] = useState(false)
  const [currentFolderId, setCurrentFolderId] = useState<string | null>(null)
  const [currentFolderName, setCurrentFolderName] = useState<string>('')
  const [folderStack, setFolderStack] = useState<{ id: string | null; name: string }[]>([])
  const fileInputRef = useRef<HTMLInputElement>(null)
  const searchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // 编辑器状态
  const [editorOpen, setEditorOpen] = useState(false)
  const [editorFileId, setEditorFileId] = useState('')
  const [editorFileName, setEditorFileName] = useState('')
  const [editorContent, setEditorContent] = useState('')
  const [editorSaving, setEditorSaving] = useState(false)

  useEffect(() => {
    loadFiles()
  }, [currentFolderId])

  useEffect(() => {
    if (searchTimerRef.current) clearTimeout(searchTimerRef.current)
    searchTimerRef.current = setTimeout(() => {
      setDebouncedSearch(search)
    }, 300)
    return () => {
      if (searchTimerRef.current) clearTimeout(searchTimerRef.current)
    }
  }, [search])

  async function loadFiles() {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (currentFolderId) params.set('folder_id', currentFolderId)
      const res = await fetch(`/api/v1/files/workspace/list?${params.toString()}`)
      const data: FileListResponse = await res.json()
      setFiles(data.files || [])
    } catch {
      // ignore
    } finally {
      setLoading(false)
    }
  }

  const handleUpload = useCallback(async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const params = new URLSearchParams()
      if (currentFolderId) params.set('folder_id', currentFolderId)
      const url = `/api/v1/files/workspace/upload${params.toString() ? '?' + params.toString() : ''}`
      const res = await fetch(url, { method: 'POST', headers: csrfHeaders(), body: formData })
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: '上传失败' }))
        alert(err.detail || '上传失败')
        return
      }
      await loadFiles()
    } catch {
      alert('上传失败，请重试')
    } finally {
      setUploading(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }, [currentFolderId])

  async function handleNewFile() {
    const name = prompt('请输入文件名（如 notes.txt）：')
    if (!name) return
    try {
      const res = await fetch('/api/v1/files/workspace/create', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
        body: JSON.stringify({ name, content: '', folder_id: currentFolderId }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: '创建失败' }))
        alert(err.detail || '创建失败')
        return
      }
      await loadFiles()
    } catch {
      alert('创建失败，请重试')
    }
  }

  async function handleNewFolder() {
    const name = prompt('请输入文件夹名称：')
    if (!name) return
    try {
      const res = await fetch('/api/v1/files/workspace/folder', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
        body: JSON.stringify({ name, folder_id: currentFolderId }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: '创建失败' }))
        alert(err.detail || '创建失败')
        return
      }
      await loadFiles()
    } catch {
      alert('创建失败，请重试')
    }
  }

  async function handleDelete(id: string, name: string) {
    if (!confirm(`确定要删除「${name}」吗？`)) return
    try {
      const res = await fetch(`/api/v1/files/workspace/${id}`, { method: 'DELETE', headers: csrfHeaders() })
      if (!res.ok) {
        alert('删除失败')
        return
      }
      await loadFiles()
    } catch {
      alert('删除失败，请重试')
    }
  }

  /** 点击文件夹进入 */
  function handleFolderClick(folder: FileItem) {
    setFolderStack(prev => [...prev, { id: currentFolderId, name: currentFolderName }])
    setCurrentFolderId(folder.id)
    setCurrentFolderName(folder.name)
    setSearch('')
    setDebouncedSearch('')
  }

  /** 点击面包屑导航 */
  function handleBreadcrumbClick(index: number) {
    if (index < 0) {
      setCurrentFolderId(null)
      setCurrentFolderName('')
      setFolderStack([])
    } else {
      const target = folderStack[index]
      setCurrentFolderId(target.id)
      setCurrentFolderName(target.name)
      setFolderStack(prev => prev.slice(0, index))
    }
    setSearch('')
    setDebouncedSearch('')
  }

  /** 打开文件编辑器 */
  async function handleOpenEditor(file: FileItem) {
    try {
      const res = await fetch(`/api/v1/files/workspace/${file.id}/content`)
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

  /** 保存文件编辑 */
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

  const filtered = files.filter(f =>
    f.name.toLowerCase().includes(debouncedSearch.toLowerCase())
  )

  // 分离文件夹和文件
  const folders = filtered.filter(f => !f.mime_type || f.mime_type === 'folder')
  const regularFiles = filtered.filter(f => f.mime_type && f.mime_type !== 'folder')
  const displayItems = [...folders, ...regularFiles]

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
              <p className="filesHeaderDesc">统一管理工作区文件和会话上传文档</p>
            </div>
            </div>
          <div className="filesHeaderActions">
            <input
              ref={fileInputRef}
              type="file"
              style={{ display: 'none' }}
              onChange={handleUpload}
            />
            <button className="filesChip" onClick={handleNewFile}>
              <FilePlus size={14} />
              新建文件
            </button>
            <button className="filesChip" onClick={handleNewFolder}>
              <FolderPlus size={14} />
              新建文件夹
            </button>
            <button className="filesChip filesChipPrimary" onClick={() => fileInputRef.current?.click()} disabled={uploading}>
              {uploading ? <Loader2 size={14} className="spin" /> : <Upload size={14} />}
              上传文件
            </button>
          </div>
        </div>

        <div className="filesPanel">
          <div className="filesOptions">
            <div className="filesBreadcrumb">
              <span
                className={currentFolderId ? 'filesBreadcrumbItem' : 'filesBreadcrumbCurrent'}
                onClick={() => handleBreadcrumbClick(-1)}
              >
                <Files size={14} />
                全部文件
              </span>
              {folderStack.map((item, i) => (
                <span key={i} style={{ display: 'contents' }}>
                  <ChevronRight size={12} className="filesBreadcrumbSep" />
                  <span className="filesBreadcrumbItem" onClick={() => handleBreadcrumbClick(i)}>
                    {item.name}
                  </span>
                </span>
              ))}
              {currentFolderId && (
                <>
                  <ChevronRight size={12} className="filesBreadcrumbSep" />
                  <span className="filesBreadcrumbCurrent">{currentFolderName}</span>
                </>
              )}
            </div>
            <div className="filesSearch">
              <Search className="filesSearchIcon" size={14} />
              <input
                type="text"
                placeholder="搜索文件..."
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
            </div>
          </div>

          {/* Content: Grid table or empty/loading */}
          {loading ? (
            <div className="filesLoader">
              <Loader2 size={24} className="spin" />
            </div>
          ) : displayItems.length === 0 ? (
            <div className="filesEmpty">
              <Files size={36} />
              <p>{search ? '没有匹配的文件' : '这里还没有文件'}</p>
              {!search && (
                <div className="filesEmptyActions">
                  <button className="filesChip filesChipPrimary" onClick={() => fileInputRef.current?.click()}>
                    <Upload size={14} /> 上传文件
                  </button>
                  <button className="filesChip" onClick={handleNewFolder}>
                    <FolderPlus size={14} /> 新建文件夹
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="filesGrid">
              {/* Grid Header */}
              <div className="filesGridHeader" style={{ gridTemplateColumns: GRID_TEMPLATE }}>
                <div className="filesGridCell filesGridCellHeader">名称</div>
                <div className="filesGridCell filesGridCellHeader">大小</div>
                <div className="filesGridCell filesGridCellHeader">类型</div>
                <div className="filesGridCell filesGridCellHeader">创建时间</div>
                <div className="filesGridCell filesGridCellHeader"></div>
              </div>

              {/* Grid Rows */}
              {displayItems.map(item => {
                const isFolder = !item.mime_type || item.mime_type === 'folder'
                const typeInfo = isFolder ? { label: '文件夹', color: '#f59e0b' } : getFileTypeInfo(item.mime_type, item.name)
                return (
                  <div
                    key={item.id}
                    className={`filesGridRow ${isFolder ? 'filesGridRowFolder' : ''}`}
                    style={{ gridTemplateColumns: GRID_TEMPLATE }}
                    onClick={isFolder ? () => handleFolderClick(item) : undefined}
                  >
                    <div className="filesGridCell">
                      <div className="filesNameCell">
                        {isFolder ? <Folder size={16} style={{ color: '#f59e0b' }} /> : getFileIcon(item.mime_type, item.name)}
                        <span className="filesNameText">{item.name}</span>
                        {item.metadata?.source === 'chat_attachment' && (
                          <span className="filesSourceBadge">会话上传</span>
                        )}
                      </div>
                    </div>
                    <div className="filesGridCell filesSizeCell">
                      {isFolder ? '--' : formatFileSize(item.size)}
                    </div>
                    <div className="filesGridCell">
                      <span
                        className="filesTypeBadge"
                        style={{ color: typeInfo.color, background: typeInfo.color + '14' }}
                      >
                        {typeInfo.label}
                      </span>
                    </div>
                    <div className="filesGridCell filesDateCell">
                      {formatDate(item.created_at)}
                    </div>
                    <div className="filesGridCell">
                      <div className="filesRowActions" onClick={e => e.stopPropagation()}>
                        {!isFolder && isEditable(item.mime_type, item.name) && (
                          <button className="filesActionBtn" onClick={() => handleOpenEditor(item)} title="编辑">
                            <FileText size={14} />
                          </button>
                        )}
                        {!isFolder && (
                          <button className="filesActionBtn filesDeleteBtn" onClick={() => handleDelete(item.id, item.name)} title="删除">
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )
              })}

              <div className="filesGridFooter">
                {folders.length > 0 && `${folders.length} 个文件夹`}
                {folders.length > 0 && regularFiles.length > 0 && '，'}
                {regularFiles.length > 0 && `${regularFiles.length} 个文件`}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 文件编辑弹窗 */}
      {editorOpen && (
        <div className="filesEditorOverlay" onClick={() => setEditorOpen(false)}>
          <div className="filesEditorModal" onClick={e => e.stopPropagation()}>
            <div className="filesEditorHeader">
              <div className="filesEditorTitle">
                <FileText size={16} />
                <span>编辑: {editorFileName}</span>
              </div>
              <div className="filesEditorActions">
                <button className="filesEditorSave" onClick={handleSaveEditor} disabled={editorSaving}>
                  {editorSaving ? <Loader2 size={14} className="spin" /> : <Save size={14} />}
                  保存
                </button>
                <button className="filesEditorClose" onClick={() => setEditorOpen(false)}>
                  <X size={16} />
                </button>
              </div>
            </div>
            <textarea
              className="filesEditorContent"
              value={editorContent}
              onChange={e => setEditorContent(e.target.value)}
              spellCheck={false}
            />
          </div>
        </div>
      )}
    </div>
  )
}
