import { useState, useCallback, useEffect, useRef, useMemo } from 'react'
import { useWorkflowStore } from '@/stores/workflow'
import {
  getWorkflowToolbarCanvasInstance,
  useWorkflowToolbarStoreAdapter,
} from '@/features/workflows/store/use-workflow-toolbar-store-adapter'
import { getLayoutByElk, applyElkLayout } from '@/components/workflow/utils/elk-layout'
import { registerSaveStatusCallback, setAutoSave, useAutoSave } from '@/components/workflow/auto-save'
import { getAllBlocks } from '@/blocks/registry'
import type { NodeCategory } from '@/blocks/types'
import { CANVAS_CATEGORY_LABELS } from '@/features/workflows/model/canvas-editor'

export function useCanvasToolbarController({ onSave, workflowId, onPublish }: {
  onSave?: () => Promise<void>
  workflowId?: string | null
  onPublish?: () => Promise<void>
} = {}) {
  const undo = useWorkflowStore((s) => s.undo)
  const redo = useWorkflowStore((s) => s.redo)
  const { canRedo, canUndo, isFullscreen, mode, setMode, toggleFullscreen } = useWorkflowToolbarStoreAdapter()
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const [isPublishing, setIsPublishing] = useState(false)
  const autoSave = useAutoSave()

  const [showAddPopover, setShowAddPopover] = useState(false)
  const [addQuery, setAddQuery] = useState('')
  const [addTab, setAddTab] = useState<NodeCategory>('blocks')
  const addRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!showAddPopover) return
    function handlePointerDown(event: MouseEvent) {
      if (addRef.current && !addRef.current.contains(event.target as Node)) {
        setShowAddPopover(false)
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setShowAddPopover(false)
    }
    document.addEventListener('mousedown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [showAddPopover])

  const addBlocks = useMemo(() => {
    const blocks = getAllBlocks()
    const normalizedQuery = addQuery.trim().toLowerCase()
    return blocks
      .filter((b) => b.nodeCategory === addTab)
      .filter((b) => b.handlerAvailable !== false)
      .filter((b) => {
        if (!normalizedQuery) return true
        return [b.name, b.type, b.description, b.longDescription || '']
          .some((v) => v.toLowerCase().includes(normalizedQuery))
      })
      .sort((a, b) => {
        const rank: Record<string, number> = { P0: 0, P1: 1, P2: 2 }
        return (rank[a.priority] ?? 99) - (rank[b.priority] ?? 99) || a.name.localeCompare(b.name, 'zh-CN')
      })
      .filter((b) => {
        if (b.type === 'start' || b.type === 'end') {
          const nodes = useWorkflowStore.getState().nodes
          return !nodes.some((n) => ((n.data as { blockType?: string }).blockType || n.type) === b.type)
        }
        return true
      })
  }, [addQuery, addTab])

  const groupedAddBlocks = useMemo(() => {
    return addBlocks.reduce<Record<string, typeof addBlocks>>((groups, block) => {
      const label = CANVAS_CATEGORY_LABELS[block.category] || block.category
      groups[label] ||= []
      groups[label].push(block)
      return groups
    }, {})
  }, [addBlocks])

  useEffect(() => {
    registerSaveStatusCallback(setSaveStatus)
    return () => registerSaveStatusCallback(null)
  }, [])

  useEffect(() => {
    if (saveStatus === 'saved') {
      const t = setTimeout(() => setSaveStatus('idle'), 2000)
      return () => clearTimeout(t)
    }
  }, [saveStatus])

  const handleSave = useCallback(async () => {
    if (!onSave || saveStatus === 'saving') return
    setSaveStatus('saving')
    try {
      await onSave()
      setSaveStatus('saved')
    } catch {
      setSaveStatus('error')
    }
  }, [onSave, saveStatus])

  const toggleAutoSave = useCallback(() => {
    setAutoSave(!autoSave)
  }, [autoSave])

  const [isLayouting, setIsLayouting] = useState(false)
  const handleAutoLayout = useCallback(async () => {
    if (isLayouting) return
    setIsLayouting(true)
    try {
      const { nodes, edges, setNodes } = useWorkflowStore.getState()
      const reactFlowInstance = getWorkflowToolbarCanvasInstance()
      if (!nodes.length) return

      const layout = await getLayoutByElk(nodes, edges)
      const updated = applyElkLayout(nodes, layout)
      setNodes(updated)

      requestAnimationFrame(() => {
        reactFlowInstance?.fitView({ padding: 0.2, duration: 300 })
      })
    } catch (e) {
      console.error('Auto layout failed:', e)
    } finally {
      setIsLayouting(false)
    }
  }, [isLayouting])

  const handleAddBlock = useCallback((blockType: string) => {
    useWorkflowStore.getState().addBlock(blockType, {
      x: 140 + Math.random() * 160,
      y: 120 + Math.random() * 120,
    })
    setShowAddPopover(false)
    setAddQuery('')
  }, [])

  const handlePublish = useCallback(async () => {
    if (!onPublish || isPublishing) return
    setIsPublishing(true)
    try { await onPublish() } finally { setIsPublishing(false) }
  }, [onPublish, isPublishing])

  return {
    // Store values
    undo, redo, canRedo, canUndo, isFullscreen, mode, setMode, toggleFullscreen,

    // State
    saveStatus, isPublishing, showAddPopover, addQuery, addTab, isLayouting,
    setShowAddPopover, setAddQuery, setAddTab,
    autoSave, addRef, groupedAddBlocks,

    // External props
    workflowId, hasPublish: !!onPublish,

    // Actions
    handleSave, toggleAutoSave, handleAutoLayout, handleAddBlock, handlePublish,

    // Zoom actions
    zoomIn: () => getWorkflowToolbarCanvasInstance()?.zoomIn(),
    zoomOut: () => getWorkflowToolbarCanvasInstance()?.zoomOut(),
    fitView: () => getWorkflowToolbarCanvasInstance()?.fitView({ padding: 0.2 }),
  }
}
