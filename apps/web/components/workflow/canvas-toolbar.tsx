'use client'

/**
 * 画布工具栏组件（参考 Sim action-bar + Dify 模式切换）。
 * 包含撤销/重做、保存、手/鼠标模式切换、自动保存开关。
 */

import { useState, useCallback, useEffect, useRef, useMemo } from 'react'
import { MousePointer2, Hand, Redo2, Save, Undo2, Maximize2, Minimize2, Plus, ZoomIn, ZoomOut, Maximize, LayoutGrid, UploadCloud, Search } from 'lucide-react'
import { useWorkflowStore } from '@/stores/workflow'
import { useUndoRedoStore } from '@/stores/undo-redo'
import { useCanvasStore } from '@/stores/canvas'
import { getLayoutByElk, applyElkLayout } from './utils/elk-layout'
import { registerSaveStatusCallback, setAutoSave, useAutoSave } from './auto-save'
import { getAllBlocks } from '@/blocks/registry'
import { BlockIcon } from './block-icon'
import type { NodeCategory } from '@/blocks/types'

const CATEGORY_LABELS: Record<string, string> = {
  blocks: '基础节点',
  trigger: '触发',
  ai: '模型能力',
  core: '数据处理',
  logic: '逻辑控制',
  integration: '系统集成',
  communication: '输出通知',
}

const TAB_LABELS: Record<NodeCategory, string> = {
  blocks: '节点',
  tools: '工具',
}

interface CanvasToolbarProps {
  onSave?: () => Promise<void>
  workflowId?: string | null
  onPublish?: () => Promise<void>
}

export function CanvasToolbar({ onSave, workflowId, onPublish }: CanvasToolbarProps) {
  const undo = useWorkflowStore((s) => s.undo)
  const redo = useWorkflowStore((s) => s.redo)
  const canUndo = useUndoRedoStore((s) => s.undoStack.length > 0)
  const canRedo = useUndoRedoStore((s) => s.redoStack.length > 0)
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const [isPublishing, setIsPublishing] = useState(false)
  const mode = useCanvasStore((s) => s.mode)
  const setMode = useCanvasStore((s) => s.setMode)
  const isFullscreen = useCanvasStore((s) => s.isFullscreen)
  const toggleFullscreen = useCanvasStore((s) => s.toggleFullscreen)
  const autoSave = useAutoSave()

  // ── 工作流节点列表弹窗 ──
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
      const label = CATEGORY_LABELS[block.category] || block.category
      groups[label] ||= []
      groups[label].push(block)
      return groups
    }, {})
  }, [addBlocks])

  // 注册保存状态回调
  useEffect(() => {
    registerSaveStatusCallback(setSaveStatus)
    return () => registerSaveStatusCallback(null)
  }, [])

  // saved 状态 2 秒后自动恢复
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

  // ── 自动布局（完全复用 Dify 的 elkjs 配置） ──
  const [isLayouting, setIsLayouting] = useState(false)
  const handleAutoLayout = useCallback(async () => {
    if (isLayouting) return
    setIsLayouting(true)
    try {
      const { nodes, edges, setNodes } = useWorkflowStore.getState()
      const { reactFlowInstance } = useCanvasStore.getState()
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



  return (
    <div className="canvasToolbar">
      {/* 模式切换 */}
      <button
        className={`canvasToolbarButton ${mode === 'hand' ? 'active' : ''}`}
        onClick={() => setMode('hand')}
        title="拖动画布 (H)"
        type="button"
      >
        <Hand size={15} />
      </button>
      <button
        className={`canvasToolbarButton ${mode === 'pointer' ? 'active' : ''}`}
        onClick={() => setMode('pointer')}
        title="框选模式 (V)"
        type="button"
      >
        <MousePointer2 size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        onClick={handleAutoLayout}
        disabled={isLayouting}
        title="自动调整布局"
        type="button"
      >
        <LayoutGrid size={15} />
      </button>

      <div className="canvasToolbarDivider" />

      {/* 添加节点 — 工作流列表 */}
      <div className="toolbarAddNodeWrapper" ref={addRef}>
        <button
          className="canvasToolbarButton"
          onClick={() => setShowAddPopover((v) => !v)}
          title="添加节点"
          type="button"
        >
          <Plus size={15} strokeWidth={2.5} />
        </button>

        {showAddPopover ? (
          <div className="toolbarAddNodePopover">
            <div className="nodeQuickAddTabs">
              {(Object.keys(TAB_LABELS) as NodeCategory[]).map((tab) => (
                <button
                  className={addTab === tab ? 'active' : ''}
                  key={tab}
                  onClick={() => setAddTab(tab)}
                  type="button"
                >
                  {TAB_LABELS[tab]}
                </button>
              ))}
            </div>
            <label className="nodeQuickAddSearch">
              <Search size={14} />
              <input
                autoFocus
                onChange={(event) => setAddQuery(event.target.value)}
                placeholder="搜索节点或工具..."
                value={addQuery}
              />
            </label>
            <div className="nodeQuickAddBody">
              {Object.keys(groupedAddBlocks).length ? Object.entries(groupedAddBlocks).map(([category, blocks]) => (
                <section className="nodeQuickAddGroup" key={category}>
                  <div>{category}</div>
                  {blocks.map((block) => (
                    <button
                      className="nodeQuickAddItem"
                      key={block.type}
                      onClick={() => {
                        useWorkflowStore.getState().addBlock(block.type, {
                          x: 140 + Math.random() * 160,
                          y: 120 + Math.random() * 120,
                        })
                        setShowAddPopover(false)
                        setAddQuery('')
                      }}
                      type="button"
                    >
                      <BlockIcon color={block.color} icon={block.icon} size={15} />
                      <span>
                        <strong>{block.name}</strong>
                        <small>{block.description}</small>
                      </span>
                    </button>
                  ))}
                </section>
              )) : (
                <div className="nodeQuickAddEmpty">没有匹配的节点。</div>
              )}
            </div>
          </div>
        ) : null}
      </div>

      <div className="canvasToolbarDivider" />

      {/* 缩放控制 */}
      <button
        className="canvasToolbarButton"
        onClick={() => useCanvasStore.getState().reactFlowInstance?.zoomIn()}
        title="放大"
        type="button"
      >
        <ZoomIn size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        onClick={() => useCanvasStore.getState().reactFlowInstance?.zoomOut()}
        title="缩小"
        type="button"
      >
        <ZoomOut size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        onClick={() => useCanvasStore.getState().reactFlowInstance?.fitView({ padding: 0.2 })}
        title="适应画布"
        type="button"
      >
        <Maximize size={15} />
      </button>

      <div className="canvasToolbarDivider" />

      {/* 撤销/重做 */}
      <button
        className="canvasToolbarButton"
        disabled={!canUndo}
        onClick={undo}
        title="撤销 (Ctrl+Z)"
        type="button"
      >
        <Undo2 size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        disabled={!canRedo}
        onClick={redo}
        title="重做 (Ctrl+Shift+Z)"
        type="button"
      >
        <Redo2 size={15} />
      </button>

      <div className="canvasToolbarDivider" />

      {/* 保存 */}
      <button
        className="canvasToolbarButton"
        disabled={saveStatus === 'saving'}
        onClick={handleSave}
        title="保存工作流 (Ctrl+S)"
        type="button"
        style={
          saveStatus === 'saved'
            ? { color: '#22c55e', borderColor: '#22c55e' }
            : saveStatus === 'error'
              ? { color: '#ef4444', borderColor: '#fecaca' }
              : undefined
        }
      >
        <Save size={15} />
      </button>
      <span className="saveStatusText">
        {saveStatus === 'saving' && '保存中...'}
        {saveStatus === 'saved' && '已保存'}
        {saveStatus === 'error' && '保存失败'}
      </span>

      {onPublish && workflowId && (
        <button
          className="canvasToolbarButton canvasToolbarPublishButton"
          disabled={isPublishing}
          onClick={async () => {
            if (isPublishing) return
            setIsPublishing(true)
            try { await onPublish() } finally { setIsPublishing(false) }
          }}
          title="发布或管理工作流工具"
          type="button"
        >
          <UploadCloud size={15} />
          <span>发布/管理工具</span>
        </button>
      )}
      {isPublishing && <span className="saveStatusText">发布中...</span>}

      <div className="canvasToolbarDivider" />

      {/* 全屏切换 */}
      <button
        className={`canvasToolbarButton ${isFullscreen ? 'active' : ''}`}
        onClick={toggleFullscreen}
        title={isFullscreen ? '退出全屏 (Esc)' : '全屏画布'}
        type="button"
      >
        {isFullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
      </button>

      <div className="canvasToolbarDivider" />

      {/* 自动保存开关 */}
      <label className="autoSaveToggle" title={autoSave ? '自动保存已开启' : '自动保存已关闭'}>
        <input
          checked={autoSave}
          onChange={toggleAutoSave}
          type="checkbox"
        />
        <span className="autoSaveLabel">自动保存</span>
      </label>
    </div>
  )
}
