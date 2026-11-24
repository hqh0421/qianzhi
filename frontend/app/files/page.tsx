'use client'

import { useState } from 'react'
import { FilePreviewDialog } from '@/features/files/components/file-preview-dialog'
import { FilesCreateDialog } from '@/features/files/components/files-create-dialog'
import { FilesDeleteDialog } from '@/features/files/components/files-delete-dialog'
import { FilesEditorDialog } from '@/features/files/components/files-editor-dialog'
import { FilesList } from '@/features/files/components/files-list'
import { FilesOptions } from '@/features/files/components/files-options'
import { FilesPageHeader } from '@/features/files/components/files-page-header'
import { useFilesController } from '@/features/files/hooks/use-files-controller'
import type { FileItem } from '@/features/files/model/files'
import './page.css'

export default function FilesPage() {
  const [previewTarget, setPreviewTarget] = useState<FileItem | null>(null)
  const {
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
  } = useFilesController()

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
            onPreview={setPreviewTarget}
            onUpload={() => fileInputRef.current?.click()}
            search={search}
            typeFilter={typeFilter}
          />
        </div>
      </div>

      <FilesEditorDialog
        content={editorContent}
        fileName={editorFileName}
        onClose={() => setEditorOpen(false)}
        onContentChange={setEditorContent}
        onSave={() => void handleSaveEditor()}
        open={editorOpen}
        saving={editorSaving}
      />
      <FilesCreateDialog
        creating={creating}
        kind={createKind}
        name={createName}
        onClose={() => setCreateKind(null)}
        onNameChange={setCreateName}
        onScopeChange={setCreateScope}
        onSubmit={() => void submitCreate()}
        scope={createScope}
      />
      <FilesDeleteDialog
        onClose={() => setDeleteTarget(null)}
        onDelete={(target) => void handleDelete(target)}
        target={deleteTarget}
      />
      <FilePreviewDialog onClose={() => setPreviewTarget(null)} target={previewTarget} />
    </div>
  )
}
