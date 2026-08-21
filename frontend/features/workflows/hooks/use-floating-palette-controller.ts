import { useEffect, useRef, useState } from 'react'
import { getAllBlocks } from '@/blocks/registry'
import type { NodeCategory } from '@/blocks/types'
import { apiGet } from '@/lib/api'
import { useWorkflowStore } from '@/stores/workflow'
import { FLOATING_CATEGORY_LABELS } from '@/features/workflows/model/canvas-editor'
import type { IntegrationPaletteTool } from '@/features/workflows/model/canvas-editor'

export function useFloatingPaletteController({ open, onClose }: {
  open: boolean
  onClose: () => void
}) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [activeTab, setActiveTab] = useState<NodeCategory>('blocks')
  const [query, setQuery] = useState('')
  const [integrationTools, setIntegrationTools] = useState<IntegrationPaletteTool[]>([])
  const [integrationToolsError, setIntegrationToolsError] = useState('')
  const blocks = getAllBlocks()
  const addBlock = useWorkflowStore((state) => state.addBlock)
  const addToolBlock = useWorkflowStore((state) => state.addToolBlock)
  const nodes = useWorkflowStore((state) => state.nodes)

  useEffect(() => {
    if (!open) return
    let cancelled = false
    async function loadIntegrationTools() {
      try {
        const data = await apiGet<{ tools?: IntegrationPaletteTool[] }>('/agents/tools')
        if (!cancelled) {
          setIntegrationTools((data.tools || []).filter((tool) => tool.category === 'integration'))
          setIntegrationToolsError('')
        }
      } catch (error) {
        if (!cancelled) {
          setIntegrationTools([])
          setIntegrationToolsError(error instanceof Error ? error.message : '插件动作加载失败')
        }
      }
    }
    void loadIntegrationTools()
    return () => { cancelled = true }
  }, [open])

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

  const normalizedQuery = query.trim().toLowerCase()
  const priorityRank = { P0: 0, P1: 1, P2: 2 } as const

  const filteredBlocks = blocks.filter((block) => {
    if (block.nodeCategory !== activeTab) return false
    if (block.handlerAvailable === false) return false
    if ((block.type === 'start' || block.type === 'end')
      && nodes.some((node) => ((node.data as { blockType?: string }).blockType || node.type) === block.type)) {
      return false
    }
    if (normalizedQuery) {
      const haystack = [
        block.name,
        block.type,
        block.description,
        block.longDescription || '',
        block.priority,
      ].join(' ').toLowerCase()
      if (!haystack.includes(normalizedQuery)) return false
    }
    return true
  }).sort((a, b) => priorityRank[a.priority] - priorityRank[b.priority] || a.name.localeCompare(b.name, 'zh-CN'))

  const grouped = filteredBlocks.reduce(
    (acc, block) => {
      acc[block.category] = acc[block.category] || []
      acc[block.category].push(block)
      return acc
    },
    {} as Record<string, typeof blocks>
  )

  const filteredIntegrationTools = integrationTools.filter((tool) => {
    if (!normalizedQuery) return true
    return [tool.name, tool.title, tool.description, tool.service || '']
      .join(' ')
      .toLowerCase()
      .includes(normalizedQuery)
  })

  const onDragStart = (event: React.DragEvent, blockType: string) => {
    event.dataTransfer.setData('application/reactflow', blockType)
    event.dataTransfer.effectAllowed = 'move'
  }

  const onAddBlock = (blockType: string) => {
    addBlock(blockType, {
      x: 140 + Math.random() * 160,
      y: 120 + Math.random() * 120,
    })
    onClose()
  }

  const onAddToolBlock = (toolName: string, toolTitle: string) => {
    addToolBlock(toolName, toolTitle, {
      x: 140 + Math.random() * 160,
      y: 120 + Math.random() * 120,
    })
    onClose()
  }

  return {
    panelRef,
    activeTab, setActiveTab,
    query, setQuery,
    integrationToolsError,
    filteredBlocks, grouped, filteredIntegrationTools,
    categoryLabels: FLOATING_CATEGORY_LABELS,
    onDragStart, onAddBlock, onAddToolBlock,
  }
}
