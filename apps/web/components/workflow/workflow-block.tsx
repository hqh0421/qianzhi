'use client'

/**
 * 自定义 React Flow 节点组件（参考 Sim workflow-block.tsx）。
 * 每个 Block 渲染为一个卡片，包含标题、图标、输入输出 Handle、省略菜单。
 */

import { memo, useCallback, useRef, useState, useEffect } from 'react'
import { Handle, Position, type NodeProps } from 'reactflow'
import { MoreHorizontal, Copy, Trash2, Power } from 'lucide-react'
import { getBlock } from '@/blocks/registry'
import { useWorkflowStore } from '@/stores/workflow'

const ICONS: Record<string, string> = {
  brain: '\u{1F9E0}',
  'git-branch': '\u{1F500}',
  code: '\u{1F4BB}',
  globe: '\u{1F310}',
}

function WorkflowBlockComponent({ id, data, selected }: NodeProps) {
  const { blockType, name, color, icon, enabled } = data as {
    blockType: string
    name: string
    color: string
    icon: string
    enabled: boolean
  }

  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  const addBlock = useWorkflowStore((s) => s.addBlock)
  const removeBlock = useWorkflowStore((s) => s.removeBlock)
  const updateNodeData = useWorkflowStore((s) => s.updateNodeData)

  const config = getBlock(blockType)
  const inputs = config?.inputs ?? []
  const outputs = config?.outputs ?? []

  // 点击外部关闭菜单
  useEffect(() => {
    if (!menuOpen) return
    function handleClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [menuOpen])

  const handleCopy = useCallback(() => {
    setMenuOpen(false)
    // 复制节点：在当前位置偏移 20px 添加一个相同类型的节点
    const node = useWorkflowStore.getState().nodes.find((n) => n.id === id)
    if (node) {
      addBlock(blockType, { x: node.position.x + 20, y: node.position.y + 20 })
    }
  }, [id, blockType, addBlock])

  const handleDelete = useCallback(() => {
    setMenuOpen(false)
    removeBlock(id)
  }, [id, removeBlock])

  const handleToggle = useCallback(() => {
    setMenuOpen(false)
    updateNodeData(id, { enabled: !enabled })
  }, [id, enabled, updateNodeData])

  return (
    <div
      style={{
        opacity: enabled ? 1 : 0.5,
        border: `2px solid ${selected ? '#3b82f6' : color}`,
        borderRadius: 8,
        background: '#fff',
        minWidth: 180,
        boxShadow: selected ? '0 0 0 2px rgba(59,130,246,0.3)' : '0 1px 3px rgba(0,0,0,0.1)',
        fontSize: 13,
      }}
    >
      {/* Header */}
      <div
        style={{
          padding: '8px 12px',
          borderBottom: `1px solid ${color}20`,
          background: `${color}08`,
          borderRadius: '6px 6px 0 0',
          display: 'flex',
          alignItems: 'center',
          gap: 6,
          fontWeight: 600,
        }}
      >
        <span>{ICONS[icon] ?? '\u{1F4E6}'}</span>
        <span style={{ color: '#1f2937', flex: 1 }}>{name}</span>
        {!enabled && (
          <span style={{ fontSize: 10, color: '#9ca3af' }}>OFF</span>
        )}
        {/* 省略菜单按钮 */}
        <div ref={menuRef} style={{ position: 'relative' }}>
          <button
            className="nodeMenuButton"
            onClick={(e) => { e.stopPropagation(); setMenuOpen(!menuOpen) }}
            onMouseDown={(e) => e.stopPropagation()}
            type="button"
            style={{
              alignItems: 'center',
              background: 'none',
              border: 'none',
              borderRadius: 4,
              color: '#9ca3af',
              cursor: 'pointer',
              display: 'flex',
              height: 20,
              justifyContent: 'center',
              padding: 0,
              width: 20,
            }}
          >
            <MoreHorizontal size={14} />
          </button>
          {menuOpen && (
            <div className="nodeMenu">
              <button onClick={handleCopy} type="button">
                <Copy size={13} />
                复制
              </button>
              <button onClick={handleToggle} type="button">
                <Power size={13} />
                {enabled ? '禁用' : '启用'}
              </button>
              <button onClick={handleDelete} type="button" style={{ color: '#ef4444' }}>
                <Trash2 size={13} />
                删除
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Input Handles */}
      {inputs.map((input, i) => (
        <Handle
          key={`input-${input.id}`}
          type="target"
          position={Position.Left}
          id={input.id}
          style={{
            width: 10,
            height: 10,
            background: color,
            border: '2px solid #fff',
            top: `${30 + i * 20}%`,
          }}
        />
      ))}

      {/* Output Handles */}
      {outputs.map((output, i) => (
        <Handle
          key={`output-${output.id}`}
          type="source"
          position={Position.Right}
          id={output.id}
          style={{
            width: 10,
            height: 10,
            background: color,
            border: '2px solid #fff',
            top: `${30 + i * 20}%`,
          }}
        />
      ))}

      {/* Body */}
      <div style={{ padding: '8px 12px', color: '#6b7280', fontSize: 12 }}>
        {config?.description ?? 'No description'}
      </div>
    </div>
  )
}

export const WorkflowBlock = memo(WorkflowBlockComponent)
