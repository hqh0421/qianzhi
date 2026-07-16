'use client'

/**
 * 浮动节点库面板（全屏画布模式）。
 * 参考 Dify 的浮动节点添加面板，点击画布上的 "+" 按钮弹出。
 */

import { useEffect, useRef, useState } from 'react'
import { Search, X } from 'lucide-react'
import { getAllBlocks } from '@/blocks/registry'
import { useWorkflowStore } from '@/stores/workflow'
import type { NodeCategory } from '@/blocks/types'

const ICONS: Record<string, string> = {
  brain: '\u{1F9E0}',
  bot: '\u{1F916}',
  'git-branch': '\u{1F500}',
  code: '\u{1F4BB}',
  globe: '\u{1F310}',
  play: '\u25B6',
  flag: '\u{1F3C1}',
  webhook: '\u{1F517}',
  text: '\u{1F4DD}',
  variable: '{x}',
  repeat: '\u{1F501}',
  iteration: '\u{1F504}',
  classifier: '\u{1F9ED}',
  parallel: '\u2225',
  merge: '\u{1F500}',
  extract: '\u{1F50E}',
  error: '!',
  tool: '\u{1F6E0}',
  slack: 'S',
  gmail: 'M',
  wecom: '\u4F01',
  clock: '\u{1F552}',
  database: '\u{1F5C4}',
  subflow: '\u{1F9E9}',
  'file-search': '\u{1F4C1}',
  file: '\u{1F4C4}',
  calculator: '\u{1F9EE}',
  weather: '\u2601',
  list: '\u2630',
  json: '{}',
  discord: 'D',
  search: '\u{1F50D}',
  languages: '\u{1F310}',
  'bar-chart': '\u{1F4CA}',
  'user-check': '\u{1F64A}',
  'volume-2': '\u{1F50A}',
}

const CATEGORY_LABELS: Record<string, string> = {
  trigger: '\u25B6 \u89E6\u53D1',
  ai: '\u{1F9E0} AI',
  core: '\u{1F527} \u6570\u636E',
  logic: '\u{1F500} \u903B\u8F91',
  integration: '\u{1F517} \u96C6\u6210',
  communication: '\u{1F4E8} \u901A\u77E5',
}

const NODE_CATEGORY_LABELS: Record<NodeCategory, string> = {
  blocks: '\u8282\u70B9',
  tools: '\u5DE5\u5177',
}

interface FloatingBlockPaletteProps {
  open: boolean
  onClose: () => void
}

export function FloatingBlockPalette({ open, onClose }: FloatingBlockPaletteProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  const [activeTab, setActiveTab] = useState<NodeCategory>('blocks')
  const [query, setQuery] = useState('')
  const blocks = getAllBlocks()
  const addBlock = useWorkflowStore((state) => state.addBlock)
  const nodes = useWorkflowStore((state) => state.nodes)

  // 点击外部关闭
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

  const normalizedQuery = query.trim().toLowerCase()
  const priorityRank = { P0: 0, P1: 1, P2: 2 } as const

  const filteredBlocks = blocks.filter((block) => {
    if (block.nodeCategory !== activeTab) return false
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

  return (
    <div className="floatingBlockPalette" ref={panelRef}>
      <div className="floatingPaletteHeader">
        <span className="floatingPaletteTitle">添加节点</span>
        <button className="floatingPaletteClose" onClick={onClose} type="button">
          <X size={14} />
        </button>
      </div>
      {/* Tab 切换：节点 / 工具 */}
      <div style={{ display: 'flex', borderBottom: '1px solid #e5e7eb' }}>
        {(Object.keys(NODE_CATEGORY_LABELS) as NodeCategory[]).map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            style={{
              flex: 1,
              padding: '8px 0',
              fontSize: 13,
              fontWeight: 600,
              color: activeTab === tab ? '#3b82f6' : '#6b7280',
              background: 'none',
              border: 'none',
              borderBottom: activeTab === tab ? '2px solid #3b82f6' : '2px solid transparent',
              cursor: 'pointer',
              transition: 'all 0.15s',
            }}
          >
            {NODE_CATEGORY_LABELS[tab]}
          </button>
        ))}
      </div>
      <label className="floatingPaletteSearch">
        <Search size={14} />
        <input
          autoFocus
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="搜索节点、工具或能力..."
        />
      </label>
      <div className="floatingPaletteBody">
        {filteredBlocks.length === 0 ? (
          <div className="floatingPaletteEmpty">
            没有匹配的内容块，试试搜索“LLM”“知识库”“HTTP”或切换节点/工具。
          </div>
        ) : Object.entries(CATEGORY_LABELS).map(([cat, label]) => {
          const items = grouped[cat]
          if (!items?.length) return null
          return (
            <div key={cat} className="floatingPaletteCategory">
              <div className="floatingPaletteCatLabel">{label}</div>
              {items.map((block) => (
                <div
                  key={block.type}
                  className="floatingPaletteItem"
                  draggable
                  onClick={() => onAddBlock(block.type)}
                  onDragStart={(e) => onDragStart(e, block.type)}
                  style={{
                    borderLeftColor: block.color,
                  }}
                >
                  <span className="floatingPaletteIcon">{ICONS[block.icon] ?? '\u{1F4E6}'}</span>
                  <span className="floatingPaletteName">{block.name}</span>
                  <span className={`floatingPalettePriority ${block.priority.toLowerCase()}`}>{block.priority}</span>
                </div>
              ))}
            </div>
          )
        })}
      </div>
    </div>
  )
}
