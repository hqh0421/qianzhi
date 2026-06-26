'use client'

/**
 * 浮动节点库面板（全屏画布模式）。
 * 参考 Dify 的浮动节点添加面板，点击画布上的 "+" 按钮弹出。
 */

import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import { getAllBlocks } from '@/blocks/registry'
import { useWorkflowStore } from '@/stores/workflow'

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
  calculator: '\u{1F9EE}',
  weather: '\u2601',
  list: '\u2630',
  json: '{}',
  discord: 'D',
}

const CATEGORY_LABELS: Record<string, string> = {
  trigger: '\u25B6 \u89E6\u53D1',
  ai: '\u{1F9E0} AI',
  core: '\u{1F527} \u6570\u636E',
  logic: '\u{1F500} \u903B\u8F91',
  integration: '\u{1F517} \u96C6\u6210',
  communication: '\u{1F4E8} \u901A\u77E5',
}

interface FloatingBlockPaletteProps {
  open: boolean
  onClose: () => void
}

export function FloatingBlockPalette({ open, onClose }: FloatingBlockPaletteProps) {
  const panelRef = useRef<HTMLDivElement>(null)
  const blocks = getAllBlocks()
  const addBlock = useWorkflowStore((state) => state.addBlock)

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

  const grouped = blocks.reduce(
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
      <div className="floatingPaletteBody">
        {Object.entries(CATEGORY_LABELS).map(([cat, label]) => {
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
                </div>
              ))}
            </div>
          )
        })}
      </div>
    </div>
  )
}
