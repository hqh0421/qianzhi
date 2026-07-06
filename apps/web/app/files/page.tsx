'use client'

import Link from 'next/link'
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Files,
  Upload,
  FolderPlus,
  FilePlus,
  Trash2,
  Search,
  ArrowLeft,
  FileText,
  File,
  Image,
  FileCode,
  Loader2,
} from 'lucide-react'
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
    if (['md', 'markdown'].includes(ext)) return <FileText size={18} style={{ color: '#6366f1' }} />
    if (['js', 'ts', 'tsx', 'jsx', 'py', 'go', 'rs', 'java', 'c', 'cpp', 'h'].includes(ext)) return <FileCode size={18} style={{ color: '#10b981' }} />
    if (['json', 'yaml', 'yml', 'xml', 'csv'].includes(ext)) return <FileCode size={18} style={{ color: '#f59e0b' }} />
    return <File size={18} style={{ color: '#6b7280' }} />
  }
  if (mimeType.startsWith('image/')) return <Image size={18} style={{ color: '#8b5cf6' }} />
  if (mimeType === 'application/pdf') return <FileText size={18} style={{ color: '#ef4444' }} />
  if (mimeType.includes('markdown') || mimeType.includes('md')) return <FileText size={18} style={{ color: '#6366f1' }} />
  if (mimeType.startsWith('text/')) return <FileText size={18} style={{ color: '#6b7280' }} />
  if (mimeType.includes('json') || mimeType.includes('xml') || mimeType.includes('csv')) return <FileCode size={18} style={{ color: '#f59e0b' }} />
  if (mimeType.includes('javascript') || mimeType.includes('typescript') || mimeType.includes('python')) return <FileCode size={18} style={{ color: '#10b981' }} />
  return <File size={18} style={{ color: '#6b7280' }} />
}

export default function FilesPage() {
  const [files, setFiles] = useState<FileItem[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [uploading, setUploading] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const searchTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    loadFiles()
  }, [])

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
      const res = await fetch('/api/v1/files/workspace/list')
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
      const res = await fetch('/api/v1/files/workspace/upload', { method: 'POST', body: formData })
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
  }, [])

  async function handleNewFile() {
    const name = prompt('请输入文件名（如 notes.txt）：')
    if (!name) return
    try {
      const res = await fetch('/api/v1/files/workspace/create', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, content: '' }),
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
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name }),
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
      const res = await fetch(`/api/v1/files/workspace/${id}`, { method: 'DELETE' })
      if (!res.ok) {
        alert('删除失败')
        return
      }
      await loadFiles()
    } catch {
      alert('删除失败，请重试')
    }
  }

  const filtered = files.filter(f =>
    f.name.toLowerCase().includes(debouncedSearch.toLowerCase())
  )

  return (
    <div className="filesPage">
      <div className="filesShell">
        <div className="filesBreadcrumb">
          <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
          <span>/</span>
          <span className="current">文件库</span>
        </div>

        <div className="filesHeader">
          <div className="filesHeaderLeft">
            <div className="filesHeaderIcon"><Files size={20} /></div>
            <div>
              <h1 className="filesHeaderTitle">文件库</h1>
              <p className="filesHeaderDesc">管理你的工作区文件</p>
            </div>
          </div>
          <div className="filesHeaderActions">
            <input
              ref={fileInputRef}
              type="file"
              style={{ display: 'none' }}
              onChange={handleUpload}
            />
            <button className="filesBtnSecondary" onClick={() => fileInputRef.current?.click()} disabled={uploading}>
              {uploading ? <Loader2 size={16} className="spin" /> : <Upload size={16} />}
              上传文件
            </button>
            <button className="filesBtnSecondary" onClick={handleNewFolder}>
              <FolderPlus size={16} />
              新建文件夹
            </button>
            <button className="filesBtnPrimary" onClick={handleNewFile}>
              <FilePlus size={16} />
              新建文件
            </button>
          </div>
        </div>

        <div className="filesSearch">
          <Search className="filesSearchIcon" size={16} />
          <input
            type="text"
            placeholder="搜索文件..."
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>

        {loading ? (
          <div className="filesLoader">
            <Loader2 size={28} className="spin" />
          </div>
        ) : filtered.length === 0 ? (
          <div className="filesEmpty">
            <Files size={40} />
            <p>{search ? '没有匹配的文件' : '还没有文件'}</p>
            {!search && (
              <div className="filesEmptyActions">
                <button className="filesBtnPrimary" onClick={() => fileInputRef.current?.click()}>
                  <Upload size={16} /> 上传第一个文件
                </button>
                <button className="filesBtnSecondary" onClick={handleNewFile}>
                  <FilePlus size={16} /> 新建文件
                </button>
              </div>
            )}
          </div>
        ) : (
          <div className="filesTableWrap">
            <table className="filesTable">
              <thead>
                <tr>
                  <th className="filesThName">名称</th>
                  <th className="filesThSize">大小</th>
                  <th className="filesThType">类型</th>
                  <th className="filesThDate">创建时间</th>
                  <th className="filesThActions"></th>
                </tr>
              </thead>
              <tbody>
                {filtered.map(file => {
                  const typeInfo = getFileTypeInfo(file.mime_type, file.name)
                  return (
                    <tr key={file.id} className="filesTr">
                      <td className="filesTdName">
                        <div className="filesNameCell">
                          {getFileIcon(file.mime_type, file.name)}
                          <span className="filesNameText">{file.name}</span>
                        </div>
                      </td>
                      <td className="filesTdSize">{formatFileSize(file.size)}</td>
                      <td className="filesTdType">
                        <span className="filesTypeLabel" style={{ color: typeInfo.color, background: typeInfo.color + '14' }}>
                          {typeInfo.label}
                        </span>
                      </td>
                      <td className="filesTdDate">{formatDate(file.created_at)}</td>
                      <td className="filesTdActions">
                        <button
                          className="filesDeleteBtn"
                          onClick={() => handleDelete(file.id, file.name)}
                          title="删除"
                        >
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <div className="filesTableFooter">
              共 {filtered.length} 个文件
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
