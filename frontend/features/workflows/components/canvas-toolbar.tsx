'use client'

/**
 * 画布工具栏组件（参考 Sim action-bar + Dify 模式切换）。
 * 包含撤销/重做、保存、手/鼠标模式切换、自动保存开关。
 */

import { MousePointer2, Hand, Redo2, Save, Undo2, Maximize2, Minimize2, Plus, ZoomIn, ZoomOut, Maximize, LayoutGrid, UploadCloud, Search } from 'lucide-react'
import { CANVAS_TAB_LABELS } from '@/features/workflows/model/canvas-editor'
import { useCanvasToolbarController } from '@/features/workflows/hooks/use-canvas-toolbar-controller'
import { BlockIcon } from '@/components/workflow/block-icon'
import type { NodeCategory } from '@/blocks/types'

interface CanvasToolbarProps {
  onSave?: () => Promise<void>
  workflowId?: string | null
  onPublish?: () => Promise<void>
}

export function CanvasToolbar({ onSave, workflowId, onPublish }: CanvasToolbarProps) {
  const ctrl = useCanvasToolbarController({ onSave, workflowId, onPublish })

  return (
    <div className="canvasToolbar">
      {/* 模式切换 */}
      <button
        className={`canvasToolbarButton ${ctrl.mode === 'hand' ? 'active' : ''}`}
        onClick={() => ctrl.setMode('hand')}
        title="拖动画布 (H)"
        type="button"
      >
        <Hand size={15} />
      </button>
      <button
        className={`canvasToolbarButton ${ctrl.mode === 'pointer' ? 'active' : ''}`}
        onClick={() => ctrl.setMode('pointer')}
        title="框选模式 (V)"
        type="button"
      >
        <MousePointer2 size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        onClick={ctrl.handleAutoLayout}
        disabled={ctrl.isLayouting}
        title="自动调整布局"
        type="button"
      >
        <LayoutGrid size={15} />
      </button>

      <div className="canvasToolbarDivider" />

      {/* 添加节点 — 工作流列表 */}
      <div className="toolbarAddNodeWrapper" ref={ctrl.addRef}>
        <button
          className="canvasToolbarButton"
          onClick={() => ctrl.setShowAddPopover((v) => !v)}
          title="添加节点"
          type="button"
        >
          <Plus size={15} strokeWidth={2.5} />
        </button>

        {ctrl.showAddPopover ? (
          <div className="toolbarAddNodePopover">
            <div className="nodeQuickAddTabs">
              {(Object.keys(CANVAS_TAB_LABELS) as NodeCategory[]).map((tab) => (
                <button
                  className={ctrl.addTab === tab ? 'active' : ''}
                  key={tab}
                  onClick={() => ctrl.setAddTab(tab)}
                  type="button"
                >
                  {CANVAS_TAB_LABELS[tab]}
                </button>
              ))}
            </div>
            <label className="nodeQuickAddSearch">
              <Search size={14} />
              <input
                autoFocus
                onChange={(event) => ctrl.setAddQuery(event.target.value)}
                placeholder="搜索节点或工具..."
                value={ctrl.addQuery}
              />
            </label>
            <div className="nodeQuickAddBody">
              {Object.keys(ctrl.groupedAddBlocks).length ? Object.entries(ctrl.groupedAddBlocks).map(([category, blocks]) => (
                <section className="nodeQuickAddGroup" key={category}>
                  <div>{category}</div>
                  {blocks.map((block) => (
                    <button
                      className="nodeQuickAddItem"
                      key={block.type}
                      onClick={() => ctrl.handleAddBlock(block.type)}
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
        onClick={ctrl.zoomIn}
        title="放大"
        type="button"
      >
        <ZoomIn size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        onClick={ctrl.zoomOut}
        title="缩小"
        type="button"
      >
        <ZoomOut size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        onClick={ctrl.fitView}
        title="适应画布"
        type="button"
      >
        <Maximize size={15} />
      </button>

      <div className="canvasToolbarDivider" />

      {/* 撤销/重做 */}
      <button
        className="canvasToolbarButton"
        disabled={!ctrl.canUndo}
        onClick={ctrl.undo}
        title="撤销 (Ctrl+Z)"
        type="button"
      >
        <Undo2 size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        disabled={!ctrl.canRedo}
        onClick={ctrl.redo}
        title="重做 (Ctrl+Shift+Z)"
        type="button"
      >
        <Redo2 size={15} />
      </button>

      <div className="canvasToolbarDivider" />

      {/* 保存 */}
      <button
        className="canvasToolbarButton"
        disabled={ctrl.saveStatus === 'saving'}
        onClick={ctrl.handleSave}
        title="保存工作流 (Ctrl+S)"
        type="button"
        style={
          ctrl.saveStatus === 'saved'
            ? { color: '#22c55e', borderColor: '#22c55e' }
            : ctrl.saveStatus === 'error'
              ? { color: '#ef4444', borderColor: '#fecaca' }
              : undefined
        }
      >
        <Save size={15} />
      </button>
      <span className="saveStatusText">
        {ctrl.saveStatus === 'saving' && '保存中...'}
        {ctrl.saveStatus === 'saved' && '已保存'}
        {ctrl.saveStatus === 'error' && '保存失败'}
      </span>

      {ctrl.hasPublish && ctrl.workflowId && (
        <button
          className="canvasToolbarButton canvasToolbarPublishButton"
          disabled={ctrl.isPublishing}
          onClick={ctrl.handlePublish}
          title="发布或管理工作流工具"
          type="button"
        >
          <UploadCloud size={15} />
          <span>发布/管理工具</span>
        </button>
      )}
      {ctrl.isPublishing && <span className="saveStatusText">发布中...</span>}

      <div className="canvasToolbarDivider" />

      {/* 全屏切换 */}
      <button
        className={`canvasToolbarButton ${ctrl.isFullscreen ? 'active' : ''}`}
        onClick={ctrl.toggleFullscreen}
        title={ctrl.isFullscreen ? '退出全屏 (Esc)' : '全屏画布'}
        type="button"
      >
        {ctrl.isFullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
      </button>

      <div className="canvasToolbarDivider" />

      {/* 自动保存开关 */}
      <label className="autoSaveToggle" title={ctrl.autoSave ? '自动保存已开启' : '自动保存已关闭'}>
        <input
          checked={ctrl.autoSave}
          onChange={ctrl.toggleAutoSave}
          type="checkbox"
        />
        <span className="autoSaveLabel">自动保存</span>
      </label>
    </div>
  )
}
