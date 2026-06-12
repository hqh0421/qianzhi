'use client'

/**
 * 节点配置面板（参考 Sim panel/editor 简化版）。
 * 选中节点后在右侧展示其 subBlock 配置项。
 */

import { useWorkflowStore } from '@/stores/workflow'
import { getBlock } from '@/blocks/registry'

export function NodePanel() {
  const { nodes, selectedNodeId, updateNodeData } = useWorkflowStore()

  if (!selectedNodeId) {
    return (
      <div style={{ padding: 20, color: '#9ca3af', fontSize: 13, textAlign: 'center' }}>
        选择一个节点来编辑配置
      </div>
    )
  }

  const node = nodes.find((n) => n.id === selectedNodeId)
  if (!node) return null

  const { blockType, name, subBlockValues, color } = node.data as {
    blockType: string
    name: string
    subBlockValues: Record<string, unknown>
    color: string
  }

  const config = getBlock(blockType)
  if (!config) return null

  const handleChange = (subBlockId: string, value: unknown) => {
    updateNodeData(node.id, {
      subBlockValues: { ...subBlockValues, [subBlockId]: value },
    })
  }

  return (
    <div style={{ padding: 16, fontSize: 13 }}>
      {/* 节点标题 */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 16 }}>
        <div
          style={{
            width: 8,
            height: 8,
            borderRadius: '50%',
            background: color,
          }}
        />
        <span style={{ fontWeight: 600, fontSize: 14, color: '#1f2937' }}>{name}</span>
        <label style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: '#6b7280' }}>
          <input
            type="checkbox"
            checked={(node.data as any).enabled !== false}
            onChange={(e) => updateNodeData(node.id, { enabled: e.target.checked })}
          />
          启用
        </label>
      </div>

      {/* SubBlock 配置项 */}
      {config.subBlocks.map((sb) => (
        <div key={sb.id} style={{ marginBottom: 12 }}>
          <label style={{ display: 'block', fontWeight: 500, color: '#374151', marginBottom: 4 }}>
            {sb.title}
          </label>
          {sb.type === 'textarea' || sb.type === 'code' ? (
            <textarea
              value={(subBlockValues[sb.id] as string) ?? ''}
              onChange={(e) => handleChange(sb.id, e.target.value)}
              placeholder={sb.placeholder}
              rows={sb.rows ?? 3}
              style={{
                width: '100%',
                padding: '6px 8px',
                border: '1px solid #d1d5db',
                borderRadius: 6,
                fontSize: 12,
                fontFamily: sb.type === 'code' ? 'monospace' : 'inherit',
                resize: 'vertical',
                boxSizing: 'border-box',
              }}
            />
          ) : sb.type === 'select' ? (
            <select
              value={(subBlockValues[sb.id] as string) ?? ''}
              onChange={(e) => handleChange(sb.id, e.target.value)}
              style={{
                width: '100%',
                padding: '6px 8px',
                border: '1px solid #d1d5db',
                borderRadius: 6,
                fontSize: 12,
                boxSizing: 'border-box',
              }}
            >
              {sb.options?.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          ) : sb.type === 'number' ? (
            <input
              type="number"
              value={(subBlockValues[sb.id] as number) ?? ''}
              onChange={(e) => handleChange(sb.id, parseFloat(e.target.value) || 0)}
              placeholder={sb.placeholder}
              style={{
                width: '100%',
                padding: '6px 8px',
                border: '1px solid #d1d5db',
                borderRadius: 6,
                fontSize: 12,
                boxSizing: 'border-box',
              }}
            />
          ) : (
            <input
              type="text"
              value={(subBlockValues[sb.id] as string) ?? ''}
              onChange={(e) => handleChange(sb.id, e.target.value)}
              placeholder={sb.placeholder}
              style={{
                width: '100%',
                padding: '6px 8px',
                border: '1px solid #d1d5db',
                borderRadius: 6,
                fontSize: 12,
                boxSizing: 'border-box',
              }}
            />
          )}
        </div>
      ))}
    </div>
  )
}
