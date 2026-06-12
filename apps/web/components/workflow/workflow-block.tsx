'use client'

/**
 * 自定义 React Flow 节点组件（参考 Sim workflow-block.tsx 简化版）。
 * 每个 Block 渲染为一个卡片，包含标题、图标、输入输出 Handle。
 */

import { memo } from 'react'
import { Handle, Position, type NodeProps } from 'reactflow'
import { getBlock } from '@/blocks/registry'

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

  const config = getBlock(blockType)
  const inputs = config?.inputs ?? []
  const outputs = config?.outputs ?? []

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
        <span style={{ color: '#1f2937' }}>{name}</span>
        {!enabled && (
          <span style={{ fontSize: 10, color: '#9ca3af', marginLeft: 'auto' }}>OFF</span>
        )}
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
