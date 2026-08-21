'use client'

import { Plus, Trash2 } from 'lucide-react'
import { VarInput } from '@/features/workflows/components/node-panel-var-input'
import type { ToolInputSchema, ToolOption } from '@/features/workflows/model/node-panel'
import { hasConfiguredActionValue, readActionValue, writeActionValue } from '@/features/workflows/utils/node-panel-utils'
import { KeyValueEditor } from '@/components/workflow/editors'
import { stringValue, toObject } from '@/components/workflow/editors'

export function IntegrationStringList({ value, onChange, placeholder }: {
  value: unknown
  onChange: (value: string[]) => void
  placeholder?: string
}) {
  const items = Array.isArray(value)
    ? value.map((item) => String(item))
    : typeof value === 'string' && value.trim() ? [value] : ['']
  const update = (index: number, nextValue: string) => {
    const next = items.map((item, itemIndex) => itemIndex === index ? nextValue : item)
    onChange(next)
  }
  return (
    <div className="integrationStringList">
      {items.map((item, index) => (
        <div className="integrationStringRow" key={index}>
          <div className="integrationStringInput">
            <VarInput value={item} onChange={(next) => update(index, next)} placeholder={placeholder} />
          </div>
          {items.length > 1 ? (
            <button
              aria-label="删除此项"
              className="integrationListRemove"
              onClick={() => onChange(items.filter((_, itemIndex) => itemIndex !== index))}
              title="删除"
              type="button"
            >
              <Trash2 size={15} />
            </button>
          ) : null}
        </div>
      ))}
      <button className="integrationListAdd" onClick={() => onChange([...items, ''])} type="button">
        <Plus size={15} /> 添加一项
      </button>
    </div>
  )
}

export function IntegrationPayloadEditor({ schema, value, onChange }: {
  schema: ToolInputSchema
  value: Record<string, unknown>
  onChange: (value: unknown) => void
}) {
  const properties = schema.properties || {}
  const required = new Set(schema.required || [])
  const update = (key: string, nextValue: unknown) => onChange(writeActionValue(value, key, nextValue))
  const entries = Object.entries(properties)
  const primaryEntries = entries.filter(([key]) => required.has(key) || hasConfiguredActionValue(value, key))
  const optionalEntries = entries.filter(([key]) => !required.has(key) && !hasConfiguredActionValue(value, key))

  const renderActionField = ([key, definition]: [string, NonNullable<ToolInputSchema['properties']>[string]]) => {
    const fieldValue = readActionValue(value, key) ?? definition.default ?? ''
    const title = definition.title || key
    const multiline = /(?:body|text|description)/i.test(key)
    return (
      <label className="integrationActionField" key={key}>
        <span className="integrationActionFieldTitle">
          <span>{title}{required.has(key) ? <b> *</b> : null}</span>
          {title !== key ? <code>{key}</code> : null}
        </span>
        {definition.type === 'array' ? (
          <IntegrationStringList
            value={fieldValue}
            onChange={(next) => update(key, next)}
            placeholder={key === 'to' ? 'recipient@example.com 或 {{start.to}}' : `{{start.${key}}}`}
          />
        ) : definition.type === 'object' ? (
          <KeyValueEditor value={toObject(fieldValue)} onChange={(next) => update(key, next)} />
        ) : Array.isArray(definition.enum) ? (
          <select value={stringValue(fieldValue)} onChange={(event) => update(key, event.target.value)}>
            <option value="" disabled>请选择</option>
            {definition.enum.map((option) => <option key={String(option)} value={String(option)}>{String(option)}</option>)}
          </select>
        ) : definition.type === 'integer' || definition.type === 'number' ? (
          <input type="number" value={typeof fieldValue === 'number' ? fieldValue : Number(fieldValue || 0)} onChange={(event) => update(key, Number(event.target.value))} />
        ) : (
          <VarInput
            value={stringValue(fieldValue)}
            onChange={(next) => update(key, next)}
            placeholder={`{{start.${key}}}`}
            type={multiline ? 'textarea' : 'text'}
            rows={multiline ? 4 : 1}
          />
        )}
        {definition.description ? <small>{definition.description}</small> : null}
      </label>
    )
  }

  return (
    <div className="integrationPayloadEditor">
      <div className="integrationPayloadHint">字段来自已选插件动作；可填写固定值，也可选择上游变量。</div>
      {primaryEntries.map(renderActionField)}
      {optionalEntries.length ? (
        <details className="integrationOptionalFields">
          <summary>可选参数 <span>{optionalEntries.length}</span></summary>
          <div>{optionalEntries.map(renderActionField)}</div>
        </details>
      ) : null}
    </div>
  )
}

export function IntegrationToolSelector({
  value,
  onChange,
  dynamicTools,
  dynamicToolsError,
  error,
}: {
  value: string
  onChange: (value: string) => void
  dynamicTools: ToolOption[]
  dynamicToolsError: string
  error?: string
}) {
  const selected = dynamicTools.find((tool) => tool.name === value)
  const properties = selected?.inputSchema?.properties || {}
  const required = selected?.inputSchema?.required || []
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
    <select onChange={(event) => onChange(event.target.value)} style={error ? { borderColor: '#ef4444' } : undefined} value={value || ''}>
      <option value="" disabled>
        {dynamicToolsError
          ? `${dynamicToolsError}，请刷新页面或检查登录状态`
          : dynamicTools.length
            ? '选择已授权的插件动作'
            : '暂无可用插件动作，请先在集成中心完成连接并启用动作'}
      </option>
      {dynamicTools.map((tool) => <option key={tool.name} value={tool.name}>{tool.label}{tool.approval ? ' · 运行前审批' : ''}</option>)}
    </select>
    {selected && required.length > 0 ? (
      <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 7, color: '#64748b', fontSize: 11, lineHeight: 1.6, padding: '7px 9px' }}>
        <strong style={{ color: '#334155' }}>配置动作参数</strong>
        <div>必填：{required.map((key) => properties[key]?.title || key).join('、')}</div>
        <div>请在下方"动作参数"中填写固定资源或映射上游节点输出。</div>
      </div>
    ) : null}
    </div>
  )
}
