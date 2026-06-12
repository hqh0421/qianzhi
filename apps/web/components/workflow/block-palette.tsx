'use client'

/**
 * Block 面板（节点库侧边栏）。
 * 展示所有可用的 Block 类型，支持拖拽到画布。
 */

import { getAllBlocks } from '@/blocks/registry'
import { useWorkflowStore } from '@/stores/workflow'

const ICONS: Record<string, string> = {
  brain: '\u{1F9E0}',
  'git-branch': '\u{1F500}',
  code: '\u{1F4BB}',
  globe: '\u{1F310}',
}

const CATEGORY_LABELS: Record<string, string> = {
  core: '\u{1F527} \u6838\u5FC3',
  logic: '\u{1F500} \u903B\u8F91',
  integration: '\u{1F517} \u96C6\u6210',
}

export function BlockPalette() {
  const blocks = getAllBlocks()
  const addBlock = useWorkflowStore((state) => state.addBlock)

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
  }

  return (
    <div style={{ padding: '12px 8px', fontSize: 13 }}>
      {Object.entries(CATEGORY_LABELS).map(([cat, label]) => {
        const items = grouped[cat]
        if (!items?.length) return null
        return (
          <div key={cat} style={{ marginBottom: 12 }}>
            <div style={{ fontWeight: 600, color: '#6b7280', marginBottom: 6, fontSize: 11, textTransform: 'uppercase', letterSpacing: 0.5 }}>
              {label}
            </div>
            {items.map((block) => (
              <div
                key={block.type}
                draggable
                onClick={() => onAddBlock(block.type)}
                onDragStart={(e) => onDragStart(e, block.type)}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 8,
                  padding: '6px 8px',
                  borderRadius: 6,
                  cursor: 'grab',
                  border: `1px solid ${block.color}30`,
                  background: `${block.color}08`,
                  marginBottom: 4,
                  transition: 'background 0.15s',
                }}
                onMouseEnter={(e) => (e.currentTarget.style.background = `${block.color}18`)}
                onMouseLeave={(e) => (e.currentTarget.style.background = `${block.color}08`)}
              >
                <span>{ICONS[block.icon] ?? '\u{1F4E6}'}</span>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 500, color: '#1f2937' }}>{block.name}</div>
                </div>
              </div>
            ))}
          </div>
        )
      })}
    </div>
  )
}
