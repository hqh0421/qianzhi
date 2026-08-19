'use client'

import { useEffect, useState } from 'react'
import { useWorkflowEditorSelectedNodeId } from '@/features/workflows/store/use-workflow-editor-store-adapter'
import { VariableSelector } from '../variable-selector'
import type { EndOutputItem } from './types'

export function EndOutputsEditor({
  value,
  onChange,
}: {
  value: EndOutputItem[]
  onChange: (value: EndOutputItem[]) => void
}) {
  const selectedNodeId = useWorkflowEditorSelectedNodeId()
  const [draftItems, setDraftItems] = useState<EndOutputItem[]>(value)

  useEffect(() => {
    setDraftItems(value)
  }, [selectedNodeId, value])

  const commit = (next: EndOutputItem[]) => {
    setDraftItems(next)
    onChange(next)
  }

  const updateItem = (index: number, patch: Partial<EndOutputItem>) => {
    const next = draftItems.map((item, itemIndex) => (itemIndex === index ? { ...item, ...patch } : item))
    commit(next)
  }

  return (
    <div className="variablesEditor">
      {draftItems.map((item, index) => (
        <div className="variableCard" key={`${item.variable}-${index}`}>
          <div className="variableCardHeader">
            <span>Output {index + 1}</span>
            <button
              onClick={() => commit(draftItems.filter((_, itemIndex) => itemIndex !== index))}
              title="删除"
              type="button"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
            </button>
          </div>
          <div className="fieldRow">
            <label>Name</label>
            <input
              onChange={(event) => updateItem(index, { variable: event.target.value })}
              placeholder="字段名，例如 result"
              value={item.variable}
            />
          </div>
          <div className="fieldRow">
            <label>Value</label>
            <VariableSelector
              onChange={(nextValue) => updateItem(index, { value: String(nextValue) })}
              placeholder="例如：{{llm.output}}"
              value={item.value}
            />
          </div>
        </div>
      ))}
      <button
        className="addFieldButton"
        onClick={() => commit([...draftItems, { variable: `field_${draftItems.length + 1}`, value: '' }])}
        type="button"
      >
        + 添加输出
      </button>
    </div>
  )
}
