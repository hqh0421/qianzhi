'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  FileText,
  Loader2,
  Save,
  Trash2,
  X,
} from 'lucide-react'
import {
  createWorkspaceFile,
  deleteWorkspaceFile,
  listWorkspaceFiles,
  readWorkspaceFileContent,
  saveWorkspaceFileContent,
  uploadWorkspaceFile,
} from '@/features/files/api/files'
import { FilesList } from '@/features/files/components/files-list'
import { FilesOptions } from '@/features/files/components/files-options'
import { FilesPageHeader } from '@/features/files/components/files-page-header'
import {
  getDisplayFileItems,
  getFileStats,
  isFolder,
  type FileItem,
  type FileScopeFilter,
  type SortField,
  type SortOrder,
} from '@/features/files/model/files'
import './page.css'

export default function FilesPage() {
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
  const [createScope, setCreateScope] = useState<'team' | 'personal'>('team')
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

  const handleUpload = useCallback(async (event: React.ChangeEvent<HTMLInputElement>) => {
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
    setCreateScope('team')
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
    setCreateScope('team')
    setCreateKind('folder')
  }

  async function handleDelete(item: FileItem) {
    try {
      const res = await deleteWorkspaceFile(item.id)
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

  return (
    <div className="filesPage">
      <div className="filesShell">
        <FilesPageHeader
          fileInputRef={fileInputRef}
          onNewFile={() => void handleNewFile()}
          onNewFolder={() => void handleNewFolder()}
          onUpload={handleUpload}
          stats={stats}
          uploading={uploading}
        />

        <div className="filesPanel">
          <FilesOptions
            currentFolderId={currentFolderId}
            currentFolderName={currentFolderName}
            folderStack={folderStack}
            onBreadcrumbClick={handleBreadcrumbClick}
            onScopeFilterChange={setScopeFilter}
            onSearchChange={setSearch}
            onSortFieldChange={setSortField}
            onToggleSortOrder={() => setSortOrder((value) => value === 'asc' ? 'desc' : 'asc')}
            onTypeFilterChange={setTypeFilter}
            scopeFilter={scopeFilter}
            search={search}
            sortField={sortField}
            sortOrder={sortOrder}
            typeFilter={typeFilter}
          />

          <FilesList
            items={displayItems}
            loading={loading}
            onDelete={setDeleteTarget}
            onNewFolder={() => void handleNewFolder()}
            onOpenEditor={(item) => void handleOpenEditor(item)}
            onOpenFolder={handleFolderClick}
            onUpload={() => fileInputRef.current?.click()}
            search={search}
            typeFilter={typeFilter}
          />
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
