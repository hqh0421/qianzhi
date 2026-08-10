'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { Plus, Search } from 'lucide-react'
import type { NodeCategory } from '@/blocks/types'
import { useWorkflowStore } from '@/stores/workflow'
import { BlockIcon } from './block-icon'
import { useAvailableNextBlocks } from './use-available-next-blocks'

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

export function NodeQuickAdd({
  nodeId,
  blockType,
  sourceHandle,
  top,
}: {
  nodeId: string
  blockType: string
  sourceHandle: string
  top: string
}) {
  const rootRef = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [activeTab, setActiveTab] = useState<NodeCategory>('blocks')
  const addConnectedBlock = useWorkflowStore((state) => state.addConnectedBlock)
  const nodes = useWorkflowStore((state) => state.nodes)
  const availableBlocks = useAvailableNextBlocks(blockType)

  useEffect(() => {
    if (!open) return

    function handlePointerDown(event: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
        setOpen(false)
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false)
    }

    document.addEventListener('mousedown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [open])

  const filteredBlocks = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase()
    const hasEndNode = nodes.some((node) => (
      ((node.data as { blockType?: string }).blockType || node.type) === 'end'
    ))

    return availableBlocks
      .filter((block) => block.nodeCategory === activeTab)
      .filter((block) => block.handlerAvailable !== false)
      .filter((block) => block.type !== 'end' || !hasEndNode)
      .filter((block) => {
        if (!normalizedQuery) return true
        return [block.name, block.type, block.description]
          .some((value) => value.toLowerCase().includes(normalizedQuery))
      })
      .sort((a, b) => a.priority.localeCompare(b.priority) || a.name.localeCompare(b.name, 'zh-CN'))
  }, [activeTab, availableBlocks, nodes, query])

  const groupedBlocks = useMemo(() => {
    return filteredBlocks.reduce<Record<string, typeof filteredBlocks>>((groups, block) => {
      const label = CATEGORY_LABELS[block.category] || block.category
      groups[label] ||= []
      groups[label].push(block)
      return groups
    }, {})
  }, [filteredBlocks])

  if (!availableBlocks.length) return null

  return (
    <div
      className={`nodeQuickAddAnchor nodrag nopan nowheel${open ? ' open' : ''}`}
      ref={rootRef}
      style={{ top }}
      onClick={(event) => event.stopPropagation()}
      onMouseDown={(event) => event.stopPropagation()}
      onWheel={(event) => event.stopPropagation()}
    >
      <button
        aria-expanded={open}
        aria-label="添加下一个节点"
        className="nodeQuickAddTrigger"
        onClick={() => setOpen((current) => !current)}
        title="添加下一个节点"
        type="button"
      >
        <Plus size={13} strokeWidth={2.5} />
      </button>

      {open ? (
        <div className="nodeQuickAddPopover">
          <div className="nodeQuickAddTabs">
            {(Object.keys(TAB_LABELS) as NodeCategory[]).map((tab) => (
              <button
                className={activeTab === tab ? 'active' : ''}
                key={tab}
                onClick={() => setActiveTab(tab)}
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
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索节点或工具..."
              value={query}
            />
          </label>
          <div className="nodeQuickAddBody">
            {filteredBlocks.length ? Object.entries(groupedBlocks).map(([category, blocks]) => (
              <section className="nodeQuickAddGroup" key={category}>
                <div>{category}</div>
                {blocks.map((block) => (
                  <button
                    className="nodeQuickAddItem"
                    key={block.type}
                    onClick={() => {
                      addConnectedBlock({
                        prevNodeId: nodeId,
                        blockType: block.type,
                        sourceHandle,
                      })
                      setOpen(false)
                      setQuery('')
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
  )
}
