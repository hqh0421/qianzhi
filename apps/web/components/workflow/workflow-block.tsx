'use client'

/**
 * 自定义 React Flow 节点组件（参考 Sim workflow-block.tsx）。
 * 每个 Block 渲染为一个卡片，包含标题、图标、输入输出 Handle、省略菜单。
 */

import { memo, useCallback, useRef, useState, useEffect } from 'react'
import { Handle, Position, type NodeProps } from 'reactflow'
import { MoreHorizontal, Copy, Trash2, Power, Check, X, Minus, Loader2 } from 'lucide-react'
import { getBlock } from '@/blocks/registry'
import { useWorkflowStore } from '@/stores/workflow'
import { getNodeOutputPorts } from './dynamic-outputs'

const ICONS: Record<string, string> = {
  brain: '\u{1F9E0}',
  'git-branch': '\u{1F500}',
  code: '\u{1F4BB}',
  globe: '\u{1F310}',
}

type StepStatus = 'succeeded' | 'failed' | 'skipped' | 'running' | null

// 所有节点统一单输出点，不管有几个输出端口

function WorkflowBlockComponent({ id, data, selected }: NodeProps) {
  const { blockType, name, color, icon, enabled, stepStatus } = data as {
    blockType: string
    name: string
    color: string
    icon: string
    enabled: boolean
    stepStatus: StepStatus
    subBlockValues?: Record<string, unknown>
  }

  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  const addBlock = useWorkflowStore((s) => s.addBlock)
  const removeBlock = useWorkflowStore((s) => s.removeBlock)
  const updateNodeData = useWorkflowStore((s) => s.updateNodeData)

  const config = getBlock(blockType)
  const inputs = config?.inputs ?? []
  const outputs = getNodeOutputPorts(blockType, (data as { subBlockValues?: Record<string, unknown> }).subBlockValues)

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

  // 根据运行状态计算边框和背景色
  const statusStyles: Record<string, { border: string; background: string; boxShadow: string }> = {
    succeeded: { border: '#22c55e', background: '#f0fdf4', boxShadow: '0 0 0 1px rgba(34,197,94,0.3)' },
    failed: { border: '#ef4444', background: '#fef2f2', boxShadow: '0 0 0 1px rgba(239,68,68,0.3)' },
    skipped: { border: '#d1d5db', background: '#f9fafb', boxShadow: 'none' },
    running: { border: '#3b82f6', background: '#eff6ff', boxShadow: '0 0 8px rgba(59,130,246,0.4)' },
  }
  const statusInfo = stepStatus ? statusStyles[stepStatus] : null
  // 默认灰色边框，执行状态时用状态颜色，选中时用蓝色
  const borderColor = selected ? '#3b82f6' : statusInfo?.border || '#e5e7eb'
  const bgColor = statusInfo?.background || '#fff'

  const StatusIcon = stepStatus === 'succeeded' ? Check
    : stepStatus === 'failed' ? X
    : stepStatus === 'skipped' ? Minus
    : stepStatus === 'running' ? Loader2
    : null
  const statusColor = stepStatus === 'succeeded' ? '#22c55e'
    : stepStatus === 'failed' ? '#ef4444'
    : stepStatus === 'skipped' ? '#9ca3af'
    : stepStatus === 'running' ? '#3b82f6'
    : null

  return (
    <div
      className={stepStatus === 'running' ? 'nodeStatusRunning' : ''}
      style={{
        opacity: enabled ? 1 : 0.5,
        border: `2px solid ${borderColor}`,
        borderRadius: 8,
        background: bgColor,
        minWidth: 180,
        boxShadow: selected ? '0 0 0 2px rgba(59,130,246,0.3)' : statusInfo?.boxShadow || '0 1px 3px rgba(0,0,0,0.1)',
        fontSize: 13,
        transition: 'border-color 0.2s, background 0.2s, box-shadow 0.2s',
      }}
    >
      {/* Header */}
      <div
        style={{
          padding: '8px 12px',
          borderBottom: '1px solid #e5e7eb',
          background: '#f9fafb',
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
        {StatusIcon && statusColor && (
          <span style={{ display: 'flex', alignItems: 'center', color: statusColor }}>
            <StatusIcon
              size={14}
              className={stepStatus === 'running' ? 'nodeStatusSpinner' : ''}
            />
          </span>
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

      {/* Input Handles（居中对齐 output handle） */}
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
            top: '50%',
          }}
        />
      ))}

      {/* Output Handles — condition 等多出口节点按端口数量动态分布 */}
      {outputs.map((output, index) => {
        const top = outputs.length === 1
          ? '50%'
          : `${22 + (56 * index) / Math.max(outputs.length - 1, 1)}%`
        return (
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
              top,
            }}
          />
        )
      })}

      {/* Body */}
      <div style={{ padding: '8px 12px', color: '#6b7280', fontSize: 12 }}>
        {config?.description ?? 'No description'}
      </div>
    </div>
  )
}

export const WorkflowBlock = memo(WorkflowBlockComponent)
