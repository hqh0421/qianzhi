'use client'

/**
 * 变量选择下拉组件（参考 Dify 风格）。
 * 在文本框输入 / 触发，显示系统变量和上游节点输出变量。
 * 支持搜索过滤。
 */

import { useMemo, useState, useRef, useEffect, useCallback } from 'react'
import { useWorkflowStore } from '@/stores/workflow'
import { getBlock } from '@/blocks/registry'
import { getAncestorNodeIds } from './graph-utils'

interface VariableOption {
  nodeId: string
  nodeName: string
  nodeType: string
  outputId: string
  outputTitle: string
  type: string
  group: 'input' | 'system' | 'upstream'
}

type StarterVariable = {
  key?: string
  id?: string
  name?: string
  variable?: string
  label?: string
  type?: string
}

interface VariableDropdownProps {
  open: boolean
  onClose: () => void
  onSelect: (variable: string) => void
  filter?: string
}

// 系统变量（对标 Dify SYSTEM 变量）
const SYSTEM_VARIABLES: VariableOption[] = [
  { nodeId: 'sys', nodeName: 'sys', nodeType: 'system', outputId: 'user_id', outputTitle: 'user_id', type: 'String', group: 'system' },
  { nodeId: 'sys', nodeName: 'sys', nodeType: 'system', outputId: 'app_id', outputTitle: 'app_id', type: 'String', group: 'system' },
  { nodeId: 'sys', nodeName: 'sys', nodeType: 'system', outputId: 'workflow_id', outputTitle: 'workflow_id', type: 'String', group: 'system' },
  { nodeId: 'sys', nodeName: 'sys', nodeType: 'system', outputId: 'workflow_run_id', outputTitle: 'workflow_run_id', type: 'String', group: 'system' },
  { nodeId: 'sys', nodeName: 'sys', nodeType: 'system', outputId: 'dialogue_count', outputTitle: 'dialogue_count', type: 'Number', group: 'system' },
  { nodeId: 'sys', nodeName: 'sys', nodeType: 'system', outputId: 'conversation_id', outputTitle: 'conversation_id', type: 'String', group: 'system' },
]

// 分组颜色
const GROUP_COLORS: Record<string, string> = {
  system: '#8b5cf6',
  upstream: '#10b981',
}

const GROUP_LABELS: Record<string, string> = {
  upstream: '上游节点',
  system: 'SYSTEM',
}

const TYPE_COLORS: Record<string, string> = {
  String: '#3b82f6',
  Number: '#f59e0b',
  Array: '#10b981',
  Object: '#8b5cf6',
  File: '#ef4444',
  Boolean: '#6366f1',
}

export function VariableDropdown({ open, onClose, onSelect, filter = '' }: VariableDropdownProps) {
  const [search, setSearch] = useState(filter)
  const dropdownRef = useRef<HTMLDivElement>(null)
  const searchInputRef = useRef<HTMLInputElement>(null)

  const { nodes, edges, selectedNodeId } = useWorkflowStore()

  // 计算可选变量
  const options = useMemo(() => {
    const result: VariableOption[] = []

    // 1. 上游节点输出（整条 DAG 链路，start 节点的用户输入变量也包含在内）
    if (selectedNodeId) {
      const upstreamIds = new Set(getAncestorNodeIds(selectedNodeId, edges))
      for (const node of nodes) {
        if (!upstreamIds.has(node.id)) continue
        const data = node.data as {
          blockType?: string
          name?: string
        }
        const blockType = data.blockType || 'llm'
        const block = getBlock(blockType)
        const nodeName = data.name || block?.name || blockType

        // start/webhook 的动态输出
        const starterVariables = Array.isArray(
          (node.data as { subBlockValues?: Record<string, unknown> }).subBlockValues?.variables
        )
          ? ((node.data as { subBlockValues?: Record<string, unknown> }).subBlockValues?.variables as StarterVariable[])
          : []
        const dynamicOutputs =
          blockType === 'start' || blockType === 'webhook'
            ? [
                ...starterVariables
                  .map((item) => {
                    // 兼容 LLM 生成的 name / Dify 兼容的 variable 键名。
                    const id = item?.key || item?.id || item?.name || item?.variable || ''
                    return id ? { id: String(id), title: item.label || String(id), type: item.type || 'String' } : null
                  })
                  .filter((item): item is { id: string, title: string, type: string } => item !== null),
                { id: 'output', title: '输出', type: 'String' },
              ]
            : null
        const outputs = dynamicOutputs || block?.outputs?.map((o) => ({ ...o, type: 'String' })) || [{ id: 'output', title: '输出', type: 'String' }]

        for (const output of outputs) {
          result.push({
            nodeId: node.id,
            nodeName,
            nodeType: blockType,
            outputId: output.id,
            outputTitle: output.title,
            type: output.type || 'String',
            group: 'upstream',
          })
        }
      }
    }

    // 2. 系统变量
    result.push(...SYSTEM_VARIABLES)

    return result
  }, [nodes, edges, selectedNodeId])

  // 搜索过滤
  const filtered = useMemo(() => {
    if (!search) return options
    const lower = search.toLowerCase()
    return options.filter(
      (opt) =>
        opt.outputTitle.toLowerCase().includes(lower) ||
        opt.nodeName.toLowerCase().includes(lower) ||
        `${opt.nodeId}.${opt.outputId}`.toLowerCase().includes(lower)
    )
  }, [options, search])

  // 按 group 分组
  const grouped = useMemo(() => {
    const groups: Record<string, VariableOption[]> = {}
    for (const opt of filtered) {
      if (!groups[opt.group]) groups[opt.group] = []
      groups[opt.group].push(opt)
    }
    return groups
  }, [filtered])

  // 自动聚焦搜索框
  useEffect(() => {
    if (open) {
      setSearch('')
      setTimeout(() => searchInputRef.current?.focus(), 50)
    }
  }, [open])

  // 点击外部关闭
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        onClose()
      }
    }
    if (open) {
      document.addEventListener('mousedown', handleClickOutside)
      return () => document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [open, onClose])

  const handleSelect = useCallback(
    (opt: VariableOption) => {
      const ref = `{{${opt.nodeId}.${opt.outputId}}}`
      onSelect(ref)
      onClose()
    },
    [onSelect, onClose]
  )

  if (!open) return null

  return (
    <div className="varDropdown" ref={dropdownRef}>
      <div className="varDropdownSearch">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" strokeWidth="2"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        <input
          ref={searchInputRef}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="搜索变量..."
          value={search}
        />
      </div>
      <div className="varDropdownList">
        {Object.entries(grouped).map(([group, items]) => (
          <div key={group} className="varDropdownGroup">
            <div className="varDropdownGroupLabel">
              <span className="varDropdownGroupDot" style={{ background: GROUP_COLORS[group] }} />
              {GROUP_LABELS[group] || group}
            </div>
            {items.map((opt) => (
              <button
                key={`${opt.nodeId}-${opt.outputId}`}
                className="varDropdownItem"
                onClick={() => handleSelect(opt)}
                type="button"
              >
                <span className="varDropdownItemIcon" style={{ color: GROUP_COLORS[group] }}>
                  {opt.group === 'system' ? 'S' : '→'}
                </span>
                <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', minWidth: 0, flex: 1 }}>
                  <span className="varDropdownItemName">{opt.outputTitle}</span>
                  <span style={{ fontSize: 11, color: '#94a3b8', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: '100%' }}>
                    {`${opt.nodeName} / ${opt.outputTitle}`}
                  </span>
                </span>
                <span className="varDropdownItemType" style={{ color: TYPE_COLORS[opt.type] || '#64748b' }}>
                  {opt.type}
                </span>
              </button>
            ))}
          </div>
        ))}
        {filtered.length === 0 && (
          <div className="varDropdownEmpty">没有匹配的变量</div>
        )}
      </div>
    </div>
  )
}
