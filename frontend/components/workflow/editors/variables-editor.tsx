'use client'

import { useEffect, useState } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { useWorkflowEditorSelectedNodeId } from '@/features/workflows/store/use-workflow-editor-store-adapter'
import type { VariableItem } from './types'
import { VARIABLE_TYPES } from './types'

export function VariablesEditor({
  value,
  onChange,
}: {
  value: VariableItem[]
  onChange: (value: VariableItem[] | ((prev: VariableItem[]) => VariableItem[])) => void
}) {
  const selectedNodeId = useWorkflowEditorSelectedNodeId()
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
      <div className="variablesEditorRuntimeHint">
        仅在流程运行时确实需要用户补充信息时添加输入。固定值可以直接配置在后续节点中。
      </div>
      {draftItems.length === 0 ? (
        <div className="variablesEditorEmpty">
          <strong>当前流程无需用户输入</strong>
          <span>运行时将直接执行；如需每次运行填写内容，再添加输入字段。</span>
        </div>
      ) : null}
      {draftItems.map((item, index) => (
        <div className="variableCard" key={`${item.id}-${index}`}>
          <div className="variableCardHeader">
            <span>输入 {index + 1}</span>
            <button
              aria-label={`删除输入 ${index + 1}`}
              onClick={() => commit(draftItems.filter((_, itemIndex) => itemIndex !== index))}
              title="删除"
              type="button"
            >
              <Trash2 size={15} />
            </button>
          </div>
          <div className="fieldRowInline">
            <div className="fieldRow">
              <label>变量名</label>
              <input
                onChange={(event) => updateVariable(index, { id: event.target.value })}
                placeholder="变量 ID"
                value={item.id}
              />
            </div>
            <div className="fieldRow">
              <label>类型</label>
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
            <label>说明</label>
            <input
              onChange={(event) => updateVariable(index, { label: event.target.value })}
              placeholder="描述该字段的用途"
              value={item.label}
            />
          </div>
          <div className="fieldRow">
            <label>默认值 <span className="fieldOptional">选填</span></label>
            <input
              onChange={(event) => updateVariable(index, { defaultValue: event.target.value })}
              placeholder="可选：未填写运行输入时使用此值"
              value={item.defaultValue ?? ''}
            />
          </div>
          <label className="runtimeRequiredToggle">
            <input
              checked={item.required === true}
              onChange={(event) => updateVariable(index, { required: event.target.checked })}
              type="checkbox"
            />
            <span aria-hidden="true" className="runtimeRequiredSwitch"><i /></span>
            <span className="runtimeRequiredCopy">
              <strong>运行时必填</strong>
              <small>{item.required === true ? '每次运行都必须填写' : '可留空并使用默认值'}</small>
            </span>
          </label>
        </div>
      ))}
      <button
        className="addFieldButton"
        onClick={() => commit([...draftItems, { id: `var_${draftItems.length + 1}`, label: '新变量', type: 'text', required: false }])}
        type="button"
      >
        <Plus size={16} /> 添加输入
      </button>
    </div>
  )
}
