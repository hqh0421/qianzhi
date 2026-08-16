'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Download,
  File,
  FileCode,
  FileText,
  Files,
  Folder,
  FolderPlus,
  Image,
  Loader2,
  Save,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { formatDate } from '@/lib/datetime'
import {
  createWorkspaceFile,
  deleteWorkspaceFile,
  filePaths,
  listWorkspaceFiles,
  readWorkspaceFileContent,
  saveWorkspaceFileContent,
  uploadWorkspaceFile,
} from '@/features/files/api/files'
import { FilesOptions } from '@/features/files/components/files-options'
import { FilesPageHeader } from '@/features/files/components/files-page-header'
import {
  formatFileSize,
  getDisplayFileItems,
  getFileKind,
  getFileStats,
  getTypeInfo,
  isEditable,
  isFolder,
  type FileItem,
  type FileScopeFilter,
  type SortField,
  type SortOrder,
} from '@/features/files/model/files'
import './page.css'

function getFileIcon(item: FileItem) {
  const kind = getFileKind(item)
  if (kind === 'folder') return <Folder size={18} />
  if (kind === 'image') return <Image size={18} />
  if (kind === 'code' || kind === 'data') return <FileCode size={18} />
  if (kind === 'document') return <FileText size={18} />
  return <File size={18} />
}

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
                          <a className="filesActionBtn" href={filePaths.download(item.id)} title="下载">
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
