'use client'

/**
 * 浮动节点库面板（全屏画布模式）。
 * 参考 Dify 的浮动节点添加面板，点击画布上的 "+" 按钮弹出。
 */

import { Search, X } from 'lucide-react'
import { FLOATING_TAB_LABELS } from '@/features/workflows/model/canvas-editor'
import { useFloatingPaletteController } from '@/features/workflows/hooks/use-floating-palette-controller'
import { BlockIcon } from '@/components/workflow/block-icon'
import type { NodeCategory } from '@/blocks/types'

interface FloatingBlockPaletteProps {
  open: boolean
  onClose: () => void
}

export function FloatingBlockPalette({ open, onClose }: FloatingBlockPaletteProps) {
  const ctrl = useFloatingPaletteController({ open, onClose })

  if (!open) return null

  return (
    <div className="floatingBlockPalette" ref={ctrl.panelRef}>
      <div className="floatingPaletteHeader">
        <span className="floatingPaletteTitle">添加节点</span>
        <button className="floatingPaletteClose" onClick={onClose} type="button">
          <X size={14} />
        </button>
      </div>
      {/* Tab 切换：节点 / 工具 */}
      <div style={{ display: 'flex', borderBottom: '1px solid #e5e7eb' }}>
        {(Object.keys(FLOATING_TAB_LABELS) as NodeCategory[]).map((tab) => (
          <button
            key={tab}
            onClick={() => ctrl.setActiveTab(tab)}
            style={{
              flex: 1,
              padding: '8px 0',
              fontSize: 13,
              fontWeight: 600,
              color: ctrl.activeTab === tab ? '#3b82f6' : '#6b7280',
              background: 'none',
              border: 'none',
              borderBottom: ctrl.activeTab === tab ? '2px solid #3b82f6' : '2px solid transparent',
              cursor: 'pointer',
              transition: 'all 0.15s',
            }}
          >
            {FLOATING_TAB_LABELS[tab]}
          </button>
        ))}
      </div>
      <label className="floatingPaletteSearch">
        <Search size={14} />
        <input
          autoFocus
          value={ctrl.query}
          onChange={(event) => ctrl.setQuery(event.target.value)}
          placeholder="搜索节点、工具或能力..."
        />
      </label>
      <div className="floatingPaletteBody">
        {ctrl.integrationToolsError && ctrl.activeTab === 'tools' ? (
          <div className="floatingPaletteEmpty">
            {ctrl.integrationToolsError}，请刷新页面或检查登录状态。
          </div>
        ) : ctrl.filteredBlocks.length === 0 && !(ctrl.activeTab === 'tools' && ctrl.filteredIntegrationTools.length) ? (
          <div className="floatingPaletteEmpty">
            没有匹配的内容块，试试搜索"LLM""知识库""HTTP"或切换节点/工具。
          </div>
        ) : <>
          {false && ctrl.activeTab === 'tools' && ctrl.filteredIntegrationTools.length > 0 && (
            <div className="floatingPaletteCategory">
              <div className="floatingPaletteCatLabel">🔗 已授权插件动作</div>
              {ctrl.filteredIntegrationTools.map((tool) => (
                <div
                  key={tool.name}
                  className="floatingPaletteItem"
                  onClick={() => ctrl.onAddToolBlock(tool.name, tool.title)}
                  style={{ borderLeftColor: '#0EA5E9' }}
                >
                  <BlockIcon className="floatingPaletteIcon" color="#0EA5E9" icon="plug" size={14} />
                  <span className="floatingPaletteName">{tool.title || tool.name}</span>
                  {tool.approval && <span className="floatingPalettePriority p1">审批</span>}
                </div>
              ))}
            </div>
          )}
          {Object.entries(ctrl.categoryLabels).map(([cat, label]) => {
          const items = ctrl.grouped[cat]
          if (!items?.length) return null
          return (
            <div key={cat} className="floatingPaletteCategory">
              <div className="floatingPaletteCatLabel">{label}</div>
              {items.map((block) => (
                <div
                  key={block.type}
                  className="floatingPaletteItem"
                  draggable
                  onClick={() => ctrl.onAddBlock(block.type)}
                  onDragStart={(e) => ctrl.onDragStart(e, block.type)}
                  style={{
                    borderLeftColor: block.color,
                  }}
                >
                  <BlockIcon className="floatingPaletteIcon" color={block.color} icon={block.icon} size={14} />
                  <span className="floatingPaletteName">{block.name}</span>
                  <span className={`floatingPalettePriority ${block.priority.toLowerCase()}`}>{block.priority}</span>
                </div>
              ))}
            </div>
          )
          })}
        </>}
      </div>
    </div>
  )
}
