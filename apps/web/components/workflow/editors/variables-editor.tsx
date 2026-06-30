'use client'

import { useEffect, useState } from 'react'
import { useWorkflowStore } from '@/stores/workflow'
import { FileValueField } from './file-value-field'
import type { VariableItem } from './types'
import { VARIABLE_TYPES } from './types'

export function VariablesEditor({
  value,
  onChange,
}: {
  value: VariableItem[]
  onChange: (value: VariableItem[] | ((prev: VariableItem[]) => VariableItem[])) => void
}) {
  const selectedNodeId = useWorkflowStore((state) => state.selectedNodeId)
  const [draftItems, setDraftItems] = useState<VariableItem[]>(value)

  useEffect(() => {
    setDraftItems(value)
  }, [selectedNodeId, value])

  const commit = (next: VariableItem[]) => {
    setDraftItems(next)
    onChange(next)
  }

  const updateVariable = (index: number, patch: Partial<VariableItem>) => {
    const next = draftItems.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item))
    commit(next)
  }

  return (
    <div className="variablesEditor">
      {draftItems.map((item, index) => (
        <div className="variableCard" key={`${item.id}-${index}`}>
          <div className="variableCardHeader">
            <span>Input {index + 1}</span>
            <button
              onClick={() => commit(draftItems.filter((_, itemIndex) => itemIndex !== index))}
              title="删除"
              type="button"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
            </button>
          </div>
          <div className="fieldRowInline">
            <div className="fieldRow">
              <label>Name</label>
              <input
                onChange={(event) => updateVariable(index, { id: event.target.value })}
                placeholder="变量 ID"
                value={item.id}
              />
            </div>
            <div className="fieldRow">
              <label>Type</label>
              <select
                onChange={(event) => updateVariable(index, { type: event.target.value })}
                value={item.type}
              >
                {VARIABLE_TYPES.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="fieldRow">
            <label>Description</label>
            <input
              onChange={(event) => updateVariable(index, { label: event.target.value })}
              placeholder="描述该字段的用途"
              value={item.label}
            />
          </div>
          {item.type === 'file' ? (
            <FileValueField
              value={item.defaultValue ?? ''}
              onChange={(val) => updateVariable(index, { defaultValue: val })}
            />
          ) : (
            <div className="fieldRow">
              <label>Value</label>
              <input
                onChange={(event) => updateVariable(index, { defaultValue: event.target.value })}
                placeholder="默认值（可选）"
                value={item.defaultValue ?? ''}
              />
            </div>
          )}
        </div>
      ))}
      <button
        className="addFieldButton"
        onClick={() => commit([...draftItems, { id: `var_${draftItems.length + 1}`, label: '新变量', type: 'text', required: false }])}
        type="button"
      >
        + 添加输入
      </button>
    </div>
  )
}
