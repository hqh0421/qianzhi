'use client'

import { stringValue } from './utils'

export function KeyValueEditor({
  value,
  onChange,
}: {
  value: Record<string, unknown>
  onChange: (value: Record<string, unknown>) => void
}) {
  const rows = Object.entries(value)

  const updateKey = (oldKey: string, nextKey: string) => {
    const next = { ...value }
    const oldValue = next[oldKey]
    delete next[oldKey]
    if (nextKey.trim()) next[nextKey.trim()] = oldValue
    onChange(next)
  }

  const updateValue = (key: string, nextValue: string) => {
    onChange({ ...value, [key]: nextValue })
  }

  return (
    <div className="keyValueEditor">
      {rows.length ? rows.map(([key, itemValue], index) => (
        <div className="variableCard" key={key}>
          <div className="variableCardHeader">
            <span>Item {index + 1}</span>
            <button
              onClick={() => {
                const next = { ...value }
                delete next[key]
                onChange(next)
              }}
              title="删除"
              type="button"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
            </button>
          </div>
          <div className="fieldRow">
            <label>Key</label>
            <input onChange={(event) => updateKey(key, event.target.value)} placeholder="字段名" value={key} />
          </div>
          <div className="fieldRow">
            <label>Value</label>
            <input onChange={(event) => updateValue(key, event.target.value)} placeholder="值" value={stringValue(itemValue)} />
          </div>
        </div>
      )) : <p className="emptyHint">暂无扩展配置。</p>}
      <button
        className="addFieldButton"
        onClick={() => onChange({ ...value, [`field_${rows.length + 1}`]: '' })}
        type="button"
      >
        + 添加配置项
      </button>
    </div>
  )
}
