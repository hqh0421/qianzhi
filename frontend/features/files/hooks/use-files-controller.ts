'use client'

import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent } from 'react'
import {
  createWorkspaceFile,
  deleteWorkspaceFile,
  getWorkspaceFileImpact,
  listWorkspaceFiles,
  readWorkspaceFileContent,
  saveWorkspaceFileContent,
  uploadWorkspaceFile,
} from '@/features/files/api/files'
import {
  getDisplayFileItems,
  getFileStats,
  type FileItem,
  type FileScopeFilter,
  type SortField,
  type SortOrder,
} from '@/features/files/model/files'

export function useFilesController() {
  const [files, setFiles] = useState<FileItem[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('all')
  const [scopeFilter, setScopeFilter] = useState<FileScopeFilter>('all')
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
  const [createScope, setCreateScope] = useState<'team' | 'personal'>('personal')
  const [creating, setCreating] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<FileItem | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const loadFiles = useCallback(async () => {
    setLoading(true)
    try {
      const data = await listWorkspaceFiles(currentFolderId, debouncedSearch)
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
    return getDisplayFileItems(files, { scopeFilter, sortField, sortOrder, typeFilter })
  }, [files, scopeFilter, sortField, sortOrder, typeFilter])

  const stats = useMemo(() => getFileStats(files), [files])

  const handleUpload = useCallback(async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const res = await uploadWorkspaceFile(file, currentFolderId)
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
    setCreateScope('personal')
    setCreateKind('file')
  }

  async function submitCreate() {
    if (!createKind || !createName.trim()) return
    setCreating(true)
    try {
      const res = await createWorkspaceFile(createKind, {
        name: createName.trim(),
        content: '',
        folder_id: currentFolderId,
        resource_scope: createScope,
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
    setCreateScope('personal')
    setCreateKind('folder')
  }

  async function handleDelete(item: FileItem) {
    try {
      const impact = await getWorkspaceFileImpact(item.id)
      if (impact.count) {
        const sample = impact.items.slice(0, 5).map(entry => `• ${entry.name}（${entry.type}）`).join('\n')
        const approved = window.confirm(
          `“${item.name}”正在被 ${impact.count} 个资源引用。删除后知识库文档会标记为失效，其他引用需手工修复。\n\n${sample}${impact.count > 5 ? `\n…另有 ${impact.count - 5} 项` : ''}\n\n确认永久删除？`,
        )
        if (!approved) return
      }
      const res = await deleteWorkspaceFile(item.id, impact.impactHash)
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
      const res = await readWorkspaceFileContent(file.id)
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
      const res = await saveWorkspaceFileContent(editorFileId, editorContent)
      if (!res.ok) throw new Error('保存失败')
      setEditorOpen(false)
      await loadFiles()
    } catch {
      alert('保存失败')
    } finally {
      setEditorSaving(false)
    }
  }

  return {
    createKind, createName, createScope, creating,
    currentFolderId, currentFolderName, deleteTarget, displayItems,
    editorContent, editorFileName, editorOpen, editorSaving,
    fileInputRef, folderStack,
    handleBreadcrumbClick, handleDelete, handleFolderClick,
    handleNewFile, handleNewFolder, handleOpenEditor, handleSaveEditor, handleUpload,
    loading, scopeFilter, search,
    setCreateKind, setCreateName, setCreateScope, setDeleteTarget,
    setEditorContent, setEditorOpen, setScopeFilter, setSearch,
    setSortField, setSortOrder, setTypeFilter,
    sortField, sortOrder, stats, submitCreate, typeFilter, uploading,
  }
}
