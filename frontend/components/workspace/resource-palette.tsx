'use client'

/**
 * 浮动资源面板。
 * 点击输入框的 "+" 按钮弹出，按 Sim 的级联资源菜单选择工作流、文件、知识库等资源。
 */

import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Check, ChevronRight, Database, File, FileText, Folder, FolderGit2, Loader2, Logs, MessageSquare, Search, Table } from 'lucide-react'
import type { WorkflowDefinition } from '@/lib/workflows'
import type { AgentResourceRef } from '@/hooks/use-agent-chat'
import { apiGet } from '@/lib/api'

interface ResourcePaletteProps {
  open: boolean
  onClose: () => void
  workflows: WorkflowDefinition[]
  selectedRefs?: AgentResourceRef[]
  onSelectResource?: (ref: AgentResourceRef) => void
  onDeselectResource?: (refId: string) => void
  onSelectWorkflow?: (workflow: WorkflowDefinition) => void
}

interface ResourceCategory {
  id: string
  label: string
  icon: ReactNode
  items: ResourceItem[]
}

interface ResourceItem {
  id: string
  label: string
  description?: string
  type: string
  selected: boolean
  icon: ReactNode
  onClick: () => void
}

type KnowledgeBaseResource = {
  id: string
  name: string
  description?: string
  document_count?: number
}

type FileResource = {
  id: string
  name: string
  size?: number
  mime_type?: string
  metadata?: Record<string, unknown>
}

type ConversationResource = {
  id: string
  title?: string
  surface?: string
  updatedAt?: string
}

type WorkflowRunResource = {
  id: string
  workflowName?: string
  status?: string
  createdAt?: string
}

type TableResource = {
  id: string
  name: string
  rowCount?: number
  schema?: { columns?: Array<{ name?: string; type?: string }> }
}

type ActiveFileFolder = {
  file: FileResource
  rowIndex: number
}

function resourceKey(ref: Pick<AgentResourceRef, 'type' | 'id'>) {
  return `${ref.type}:${ref.id}`
}

function formatSize(bytes?: number) {
  const value = Number(bytes || 0)
  if (!value) return '0 B'
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / (1024 * 1024)).toFixed(1)} MB`
}

function isFolder(file: FileResource) {
  return !file.mime_type || file.mime_type === 'folder'
}

export function ResourcePalette({
  open,
  onClose,
  workflows,
  selectedRefs = [],
  onSelectResource,
  onDeselectResource,
}: ResourcePaletteProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [activeCategoryId, setActiveCategoryId] = useState('chats')
  const [searchQuery, setSearchQuery] = useState('')
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBaseResource[]>([])
  const [files, setFiles] = useState<FileResource[]>([])
  const [folderChildren, setFolderChildren] = useState<Record<string, FileResource[]>>({})
  const [activeFileFolders, setActiveFileFolders] = useState<ActiveFileFolder[]>([])
  const [conversations, setConversations] = useState<ConversationResource[]>([])
  const [runs, setRuns] = useState<WorkflowRunResource[]>([])
  const [tables, setTables] = useState<TableResource[]>([])
  const [loadingResources, setLoadingResources] = useState(false)
  const [loadingFolderId, setLoadingFolderId] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    function handleClick(e: MouseEvent) {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        onClose()
      }
    }
    function handleEsc(e: KeyboardEvent) {
      if (e.key !== 'Escape') return
      if (panelRef.current?.contains(document.activeElement)) e.preventDefault()
      onClose()
    }
    document.addEventListener('mousedown', handleClick)
    document.addEventListener('keydown', handleEsc)
    return () => {
      document.removeEventListener('mousedown', handleClick)
      document.removeEventListener('keydown', handleEsc)
    }
  }, [open, onClose])

  useEffect(() => {
    if (!open) return
    setActiveCategoryId('chats')
    setActiveFileFolders([])
    let cancelled = false
    async function loadResources() {
      setLoadingResources(true)
      try {
        const [kbData, fileData, conversationData, runData, tableData] = await Promise.allSettled([
          apiGet<{ items?: KnowledgeBaseResource[] }>('/knowledge-bases?page=1&page_size=30'),
          apiGet<{ files?: FileResource[] }>('/files/workspace/list?limit=60'),
          apiGet<{ conversations?: ConversationResource[] }>('/conversations/conversations?surface=workspace_agent&limit=30'),
          apiGet<{ runs?: WorkflowRunResource[] }>('/workflows/runs?limit=30'),
          apiGet<{ tables?: TableResource[] }>('/tables?limit=60'),
        ])
        if (cancelled) return
        setKnowledgeBases(kbData.status === 'fulfilled' ? kbData.value.items || [] : [])
        setFiles(fileData.status === 'fulfilled' ? fileData.value.files || [] : [])
        setConversations(conversationData.status === 'fulfilled' ? conversationData.value.conversations || [] : [])
        setRuns(runData.status === 'fulfilled' ? runData.value.runs || [] : [])
        setTables(tableData.status === 'fulfilled' ? tableData.value.tables || [] : [])
      } finally {
        if (!cancelled) setLoadingResources(false)
      }
    }
    void loadResources()
    return () => {
      cancelled = true
    }
  }, [open])

  if (!open) return null

  const selectedIds = new Set(selectedRefs.map((r) => resourceKey(r)))

  function toggleRef(ref: AgentResourceRef) {
    if (selectedIds.has(resourceKey(ref))) {
      onDeselectResource?.(ref.id)
    } else {
      onSelectResource?.(ref)
    }
  }

  async function ensureFolderChildren(folderId: string) {
    if (folderChildren[folderId]) return
    setLoadingFolderId(folderId)
    try {
      const data = await apiGet<{ files?: FileResource[] }>(`/files/workspace/list?limit=60&folder_id=${encodeURIComponent(folderId)}`)
      setFolderChildren((current) => ({ ...current, [folderId]: data.files || [] }))
    } finally {
      setLoadingFolderId((current) => (current === folderId ? null : current))
    }
  }

  function openFolder(folder: FileResource, depth: number, rowIndex: number) {
    setActiveFileFolders((current) => [...current.slice(0, depth), { file: folder, rowIndex }])
    void ensureFolderChildren(folder.id)
  }

  function resetFileFolders() {
    setActiveFileFolders([])
  }

  const categories: ResourceCategory[] = [
    {
      id: 'chats',
      label: '对话',
      icon: <img className="resourceDesignIcon" src="/home-ui/agent.png" alt="" />,
      items: conversations.map((conversation) => ({
        id: conversation.id,
        label: conversation.title || '未命名对话',
        description: conversation.surface || 'workspace_agent',
        type: 'chat',
        icon: <img className="resourceDesignItemIcon" src="/home-ui/conversation.png" alt="" />,
        selected: selectedIds.has(resourceKey({ type: 'chat', id: conversation.id })),
        onClick: () => toggleRef({ type: 'chat', id: conversation.id, title: conversation.title || '未命名对话', active: true }),
      })),
    },
    {
      id: 'workflows',
      label: '流程应用',
      icon: <img className="resourceDesignIcon" src="/home-ui/new-chat.png" alt="" />,
      items: workflows.map((wf) => ({
        id: wf.id,
        label: wf.name,
        description: wf.description || undefined,
        type: 'workflow',
        icon: <img className="resourceDesignItemIcon" src="/home-ui/workflow-apps.png" alt="" />,
        selected: selectedIds.has(resourceKey({ type: 'workflow', id: wf.id })),
        onClick: () => toggleRef({ type: 'workflow', id: wf.id, title: wf.name, active: true }),
      })),
    },
    {
      id: 'tables',
      label: '数据表',
      icon: <img className="resourceDesignIcon" src="/home-ui/table.png" alt="" />,
      items: tables.map((table) => ({
        id: table.id,
        label: table.name,
        description: `${table.rowCount || 0} 行 · ${table.schema?.columns?.length || 0} 列`,
        type: 'table',
        icon: <img className="resourceDesignItemIcon" src="/home-ui/table.png" alt="" />,
        selected: selectedIds.has(resourceKey({ type: 'table', id: table.id })),
        onClick: () => toggleRef({ type: 'table', id: table.id, title: table.name, active: true }),
      })),
    },
    {
      id: 'files',
      label: '文件库',
      icon: <img className="resourceDesignIcon" src="/home-ui/files.png" alt="" />,
      items: [],
    },
    {
      id: 'knowledge',
      label: '知识库',
      icon: <img className="resourceDesignIcon" src="/home-ui/knowledge.png" alt="" />,
      items: knowledgeBases.map((kb) => ({
        id: kb.id,
        label: kb.name,
        description: `${kb.document_count || 0} 个文档${kb.description ? ` · ${kb.description}` : ''}`,
        type: 'knowledgebase',
        icon: <img className="resourceDesignItemIcon" src="/home-ui/knowledge.png" alt="" />,
        selected: selectedIds.has(resourceKey({ type: 'knowledgebase', id: kb.id })),
        onClick: () => toggleRef({ type: 'knowledgebase', id: kb.id, title: kb.name, active: true }),
      })),
    },
    {
      id: 'integrations',
      label: '集成插件',
      icon: <img className="resourceDesignIcon" src="/home-ui/integrations.png" alt="" />,
      items: [],
    },
    {
      id: 'logs',
      label: '运行日志',
      icon: <img className="resourceDesignIcon" src="/home-ui/logs.png" alt="" />,
      items: runs.map((run) => ({
        id: run.id,
        label: run.workflowName || run.id,
        description: [run.status || 'unknown', run.createdAt || ''].filter(Boolean).join(' · '),
        type: 'log',
        icon: <img className="resourceDesignItemIcon" src="/home-ui/logs.png" alt="" />,
        selected: selectedIds.has(resourceKey({ type: 'log', id: run.id })),
        onClick: () => toggleRef({ type: 'log', id: run.id, title: run.workflowName || run.id, active: true }),
      })),
    },
  ]

  const query = searchQuery.trim().toLowerCase()
  const searchableItems = [
    ...categories.flatMap((category) => category.items),
    ...files.filter((file) => !isFolder(file)).map((file) => ({
      id: file.id,
      label: file.name,
      description: `${formatSize(file.size)}${file.metadata?.source === 'chat_attachment' ? ' · 会话上传' : ''}`,
      type: 'file',
      icon: <File size={15} />,
      selected: selectedIds.has(resourceKey({ type: 'file', id: file.id })),
      onClick: () => toggleRef({ type: 'file', id: file.id, title: file.name, active: true }),
    })),
  ].filter((item) => item.label.toLowerCase().includes(query) || item.description?.toLowerCase().includes(query))

  const activeCategory = categories.find((category) => category.id === activeCategoryId) || categories[0]

  function renderResourceItem(item: ResourceItem) {
    return (
      <button
        key={`${item.type}:${item.id}`}
        className={`resourceItem ${item.selected ? 'selected' : ''}`}
        onClick={item.onClick}
        type="button"
      >
        <span className="resourceItemIcon">{item.icon}</span>
        <span className="resourceItemLabel">{item.label}</span>
        {item.selected ? <Check size={14} className="resourceItemCheck" /> : null}
      </button>
    )
  }

  function renderFileItems(items: FileResource[], depth: number) {
    if (!items.length) {
      return <div className="resourceEmptyItem">暂无文件</div>
    }
    return items.map((file, index) => {
      const folder = isFolder(file)
      const selected = selectedIds.has(resourceKey({ type: 'file', id: file.id }))
      const activeFolder = folder && activeFileFolders[depth]?.file.id === file.id
      return (
        <div key={file.id} className="resourceRowWrap">
          <button
            className={`resourceItem ${selected || activeFolder ? 'selected' : ''}`}
            onClick={() => {
              if (folder) {
                openFolder(file, depth, index)
              } else {
                toggleRef({ type: 'file', id: file.id, title: file.name, active: true })
              }
            }}
            onMouseEnter={() => {
              if (folder) openFolder(file, depth, index)
            }}
            type="button"
          >
            <span className="resourceItemIcon">{folder ? <Folder size={15} /> : <File size={15} />}</span>
            <span className="resourceItemLabel">{file.name}</span>
            {folder ? (
              loadingFolderId === file.id ? <Loader2 size={13} className="resourceItemSpinner spin" /> : <ChevronRight size={14} className="resourceItemChevron" />
            ) : selected ? (
              <Check size={14} className="resourceItemCheck" />
            ) : null}
          </button>
          {activeFolder ? (
            <div className="resourcePaletteColumn resourceSubmenu resourceNestedSubmenu">
              {renderFileItems(folderChildren[file.id] || [], depth + 1)}
            </div>
          ) : null}
        </div>
      )
    })
  }

  function renderSubmenuContent() {
    if (query) {
      return searchableItems.length ? searchableItems.map(renderResourceItem) : <div className="resourceEmptyItem">未找到相关资源</div>
    }
    if (activeCategoryId === 'files') {
      return renderFileItems(files, 0)
    }
    return activeCategory.items.length ? activeCategory.items.map(renderResourceItem) : <div className="resourceEmptyItem">暂无资源</div>
  }

  return (
    <div
      className="resourcePalette"
      ref={panelRef}
      onMouseDown={(event) => event.stopPropagation()}
      onClick={(event) => event.stopPropagation()}
    >
      <div className="resourcePaletteColumn resourcePalettePrimary">
        <label className="resourcePaletteSearch">
          <Search size={16} />
          <input
            type="text"
            aria-label="搜索可用资源"
            placeholder="搜索资源"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            autoFocus
          />
        </label>

        {loadingResources ? (
          <div className="resourcePaletteLoading">
            <Loader2 size={15} className="spin" />
            <span>正在加载资源...</span>
          </div>
        ) : null}

        <div className="resourcePaletteBody">
          {categories.map((category) => (
            <div key={category.id} className="resourceRowWrap">
              <button
                className={`resourceCategoryHeader ${activeCategoryId === category.id ? 'active' : ''}`}
                aria-expanded={!query && activeCategoryId === category.id}
                onClick={() => {
                  setActiveCategoryId(category.id)
                  if (category.id !== 'files') resetFileFolders()
                }}
                onMouseEnter={() => {
                  setActiveCategoryId(category.id)
                  if (category.id !== 'files') resetFileFolders()
                }}
                type="button"
              >
                <span className="resourceCategoryIcon">{category.icon}</span>
                <span className="resourceCategoryLabel">{category.label}</span>
                <ChevronRight size={15} className="resourceCategoryArrow" />
              </button>
              {!query && activeCategoryId === category.id ? (
                <div className="resourcePaletteColumn resourceSubmenu resourceNestedSubmenu">
                  {renderSubmenuContent()}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </div>

      {query ? (
        <div className="resourcePaletteColumn resourceSubmenu resourceSearchSubmenu">
          {renderSubmenuContent()}
        </div>
      ) : null}
    </div>
  )
}
