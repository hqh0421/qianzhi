'use client'

/**
 * 浮动资源面板。
 * 点击输入框的 "+" 按钮弹出，展示可添加的资源：工作流、文件、知识库等。
 * 选中资源后返回 resourceRef 格式 { type, id, title, active }。
 */

import { useEffect, useRef, useState } from 'react'
import { Check, ChevronRight, Database, FileText, FolderGit2, Logs, MessageSquare, Table, X } from 'lucide-react'
import type { WorkflowDefinition } from '@/lib/workflows'
import type { AgentResourceRef } from '@/hooks/use-agent-chat'
import { csrfHeaders } from '@/lib/api'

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
  icon: React.ReactNode
  items: ResourceItem[]
}

interface ResourceItem {
  id: string
  label: string
  description?: string
  type: string
  selected: boolean
  onClick: () => void
}

export function ResourcePalette({
  open,
  onClose,
  workflows,
  selectedRefs = [],
  onSelectResource,
  onDeselectResource,
  onSelectWorkflow,
}: ResourcePaletteProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [expandedCategory, setExpandedCategory] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState('')

  useEffect(() => {
    if (!open) return
    function handleClick(e: MouseEvent) {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        onClose()
      }
    }
    function handleEsc(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('mousedown', handleClick)
    document.addEventListener('keydown', handleEsc)
    return () => {
      document.removeEventListener('mousedown', handleClick)
      document.removeEventListener('keydown', handleEsc)
    }
  }, [open, onClose])

  if (!open) return null

  const selectedIds = new Set(selectedRefs.map((r) => r.id))

  function toggleRef(ref: AgentResourceRef) {
    if (selectedIds.has(ref.id)) {
      onDeselectResource?.(ref.id)
    } else {
      onSelectResource?.(ref)
    }
  }

  const categories: ResourceCategory[] = [
    {
      id: 'workflows',
      label: 'Workflows',
      icon: <FolderGit2 size={16} />,
      items: workflows.map((wf) => ({
        id: wf.id,
        label: wf.name,
        description: wf.description || undefined,
        type: 'workflow',
        selected: selectedIds.has(wf.id),
        onClick: () => {
          toggleRef({ type: 'workflow', id: wf.id, title: wf.name, active: true })
        },
      })),
    },
    {
      id: 'knowledge',
      label: 'Knowledge Bases',
      icon: <Database size={16} />,
      items: [
        {
          id: 'kb-placeholder',
          label: '暂无知识库',
          description: '前往知识库页面创建',
          type: 'knowledge',
          selected: false,
          onClick: () => onClose(),
        },
      ],
    },
    {
      id: 'files',
      label: 'Files',
      icon: <FileText size={16} />,
      items: [
        {
          id: 'file-upload',
          label: '上传文件',
          description: '上传 PDF、DOCX、XLSX 等文件',
          type: 'file',
          selected: false,
          onClick: () => {
            const input = document.createElement('input')
            input.type = 'file'
            input.onchange = async (e) => {
              const file = (e.target as HTMLInputElement).files?.[0]
              if (!file) return
              const formData = new FormData()
              formData.append('file', file)
              try {
                const response = await fetch('/api/v1/files/upload-attachment', {
                  method: 'POST',
                  headers: csrfHeaders(),
                  body: formData,
                })
                if (response.ok) {
                  const data = await response.json()
                  toggleRef({ type: 'file', id: data.id, title: data.name || file.name, active: true })
                }
              } catch (err) {
                console.error('文件上传失败:', err)
              }
            }
            input.click()
          },
        },
      ],
    },
    {
      id: 'tables',
      label: 'Tables',
      icon: <Table size={16} />,
      items: [
        {
          id: 'tables-placeholder',
          label: '暂无数据表',
          description: '功能开发中',
          type: 'table',
          selected: false,
          onClick: () => onClose(),
        },
      ],
    },
    {
      id: 'chats',
      label: 'Chats',
      icon: <MessageSquare size={16} />,
      items: [
        {
          id: 'chats-placeholder',
          label: '暂无对话',
          description: '开始新对话',
          type: 'chat',
          selected: false,
          onClick: () => onClose(),
        },
      ],
    },
    {
      id: 'logs',
      label: 'Logs',
      icon: <Logs size={16} />,
      items: [
        {
          id: 'logs-placeholder',
          label: '查看运行日志',
          description: '前往日志页面',
          type: 'log',
          selected: false,
          onClick: () => onClose(),
        },
      ],
    },
  ]

  const filteredCategories = categories
    .map((cat) => ({
      ...cat,
      items: cat.items.filter(
        (item) =>
          item.label.toLowerCase().includes(searchQuery.toLowerCase()) ||
          item.description?.toLowerCase().includes(searchQuery.toLowerCase()),
      ),
    }))
    .filter((cat) => cat.items.length > 0)

  return (
    <div className="resourcePalette" ref={panelRef}>
      <div className="resourcePaletteHeader">
        <span className="resourcePaletteTitle">添加资源</span>
        <button className="resourcePaletteClose" onClick={onClose} type="button">
          <X size={14} />
        </button>
      </div>

      <div className="resourcePaletteSearch">
        <input
          type="text"
          placeholder="搜索资源..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          autoFocus
        />
      </div>

      <div className="resourcePaletteBody">
        {filteredCategories.map((category) => {
          const isExpanded = expandedCategory === category.id
          return (
            <div key={category.id} className="resourceCategory">
              <button
                className="resourceCategoryHeader"
                onClick={() => setExpandedCategory(isExpanded ? null : category.id)}
                type="button"
              >
                <span className="resourceCategoryIcon">{category.icon}</span>
                <span className="resourceCategoryLabel">{category.label}</span>
                <ChevronRight
                  size={14}
                  className={`resourceCategoryArrow ${isExpanded ? 'expanded' : ''}`}
                />
              </button>
              {isExpanded && (
                <div className="resourceCategoryItems">
                  {category.items.map((item) => (
                    <button
                      key={item.id}
                      className={`resourceItem ${item.selected ? 'selected' : ''}`}
                      onClick={item.onClick}
                      type="button"
                    >
                      <span className="resourceItemLabel">{item.label}</span>
                      {item.description && (
                        <span className="resourceItemDescription">{item.description}</span>
                      )}
                      {item.selected && <Check size={14} className="resourceItemCheck" />}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
