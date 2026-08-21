'use client'

/**
 * 变量选择器组件（参考 Sim variable-selector 简化版）。
 * 在节点配置表单中，允许用户选择上游节点的输出变量。
 * 输入 {{ 触发下拉，选择后插入 {{variable}} 格式。
 */

import { useCallback, useMemo, useState, useRef, useEffect } from 'react'
import { ChevronDown, Variable } from 'lucide-react'
import { useWorkflowStore } from '@/stores/workflow'
import { getBlock } from '@/blocks/registry'
import { resolveVariableReferenceDisplay } from './variable-reference'
import { getAncestorNodeIds } from './graph-utils'

interface VariableOption {
  nodeId: string
  nodeName: string
  nodeType: string
  outputId: string
  outputTitle: string
  label: string
}

type StarterVariable = {
  key?: string
  id?: string
  name?: string
  variable?: string
  label?: string
}

interface VariableSelectorProps {
  value: string
  onChange: (value: string) => void
  placeholder?: string
}

export function VariableSelector({ value, onChange, placeholder }: VariableSelectorProps) {
  const [isOpen, setIsOpen] = useState(false)
  const [filter, setFilter] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const dropdownRef = useRef<HTMLDivElement>(null)

  const { nodes, edges, selectedNodeId } = useWorkflowStore()
  const currentReference = useMemo(() => resolveVariableReferenceDisplay(value, nodes), [value, nodes])

  // 计算当前节点的所有上游节点（整条 DAG 链路，不仅是直连）
  const upstreamNodes = useMemo(() => {
    if (!selectedNodeId) return []
    const upstreamIds = new Set(getAncestorNodeIds(selectedNodeId, edges))
    return nodes.filter((n) => upstreamIds.has(n.id))
  }, [nodes, edges, selectedNodeId])

  // 生成可选变量列表
  const options = useMemo(() => {
    const result: VariableOption[] = []
    for (const node of upstreamNodes) {
      const data = node.data as {
        blockType?: string
        name?: string
        subBlockValues?: Record<string, unknown>
      }
      const blockType = data.blockType || 'llm'
      const block = getBlock(blockType)
      const nodeName = data.name || block?.name || blockType

      // 添加节点的所有输出
      const starterVariables = Array.isArray(data.subBlockValues?.variables)
        ? (data.subBlockValues?.variables as StarterVariable[])
        : []
      const dynamicOutputs = (blockType === 'start' || blockType === 'webhook')
        ? [
            ...starterVariables
              .map((item) => {
                // 兼容 LLM 生成的 name / Dify 兼容的 variable 键名。
                const id = item?.key || item?.id || item?.name || item?.variable || ''
                return id ? { id: String(id), title: item.label || String(id) } : null
              })
              .filter((item): item is { id: string, title: string } => item !== null),
            { id: 'output', title: '输出' },
          ]
        : null
      const outputs = dynamicOutputs || block?.outputs || [{ id: 'output', title: '输出' }]
      for (const output of outputs) {
        const varName = `${node.id}.${output.id}`
        result.push({
          nodeId: node.id,
          nodeName,
          nodeType: blockType,
          outputId: output.id,
          outputTitle: output.title,
          label: `${nodeName} / ${output.title}`,
        })
      }
    }
    return result
  }, [upstreamNodes])

  // 过滤选项
  const filteredOptions = useMemo(() => {
    if (!filter) return options
    const lower = filter.toLowerCase()
    return options.filter(
      (opt) =>
        opt.label.toLowerCase().includes(lower) ||
        opt.nodeName.toLowerCase().includes(lower) ||
        opt.outputTitle.toLowerCase().includes(lower)
    )
  }, [options, filter])

  // 点击外部关闭下拉
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setIsOpen(false)
      }
    }
    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside)
      return () => document.removeEventListener('mousedown', handleClickOutside)
    }
  }, [isOpen])

  const handleSelect = useCallback(
    (option: VariableOption) => {
      const varRef = `{{${option.nodeId}.${option.outputId}}}`
      onChange(varRef)
      setIsOpen(false)
      setFilter('')
    },
    [onChange]
  )

  const handleInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value
    onChange(val)
    // 输入 {{ 时打开下拉
    if (val.endsWith('{{') || val.includes('{{')) {
      setIsOpen(true)
      setFilter('')
    }
  }

  const handleInputFocus = () => {
    // 如果值包含 {{ 或为空，显示下拉
    if (!value || value.includes('{{')) {
      setIsOpen(true)
    }
  }

  return (
    <div className="variableSelector" ref={dropdownRef}>
      <div className="variableSelectorInput">
        <Variable size={14} className="variableIcon" />
        <input
          ref={inputRef}
          onChange={handleInputChange}
          onFocus={handleInputFocus}
          placeholder={placeholder || '输入 {{ 选择变量，或手动输入'}
          type="text"
          value={value}
        />
        <button
          className="variableSelectorToggle"
          onClick={() => setIsOpen(!isOpen)}
          type="button"
        >
          <ChevronDown size={14} />
        </button>
      </div>
      {currentReference && (
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            gap: 8,
            padding: '6px 10px 0',
            fontSize: 12,
            color: '#64748b',
          }}
        >
          <span>{currentReference.displayLabel}</span>
          <code style={{ color: '#94a3b8' }}>{`${currentReference.nodeId}.${currentReference.outputId}`}</code>
        </div>
      )}

      {isOpen && (
        <div className="variableSelectorDropdown">
          {options.length === 0 ? (
            <div className="variableSelectorEmpty">
              没有可用的上游变量。请先连接上游节点。
            </div>
          ) : (
            <>
              <div className="variableSelectorFilter">
                <input
                  onChange={(e) => setFilter(e.target.value)}
                  placeholder="搜索变量..."
                  type="text"
                  value={filter}
                />
              </div>
              <div className="variableSelectorList">
                {filteredOptions.map((opt) => (
                  <button
                    key={`${opt.nodeId}-${opt.outputId}`}
                    className="variableSelectorItem"
                    onClick={() => handleSelect(opt)}
                    type="button"
                  >
                    <span className="variableSelectorItemLabel">{opt.label}</span>
                    <code className="variableSelectorItemRef">
                      {`{{${opt.nodeId}.${opt.outputId}}}`}
                    </code>
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
