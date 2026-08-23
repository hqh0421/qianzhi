'use client'

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNodePanelVarInputStoreAdapter } from '@/features/workflows/store/use-node-panel-var-input-store-adapter'
import { VariableDropdown } from '@/components/workflow/variable-dropdown'
import { tokenizeVariableReferences } from '@/components/workflow/variable-reference'

export function VarInput({
  value,
  onChange,
  placeholder,
  type = 'text',
  rows = 3,
}: {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  type?: 'text' | 'textarea'
  rows?: number
}) {
  const [dropdownOpen, setDropdownOpen] = useState(false)
  const [dropdownFilter, setDropdownFilter] = useState('')
  const [isEditingRaw, setIsEditingRaw] = useState(false)
  const [draftValue, setDraftValue] = useState(value)
  const inputRef = useRef<HTMLInputElement | HTMLTextAreaElement>(null)
  const [posStyle, setPosStyle] = useState<React.CSSProperties>({})
  const nodes = useNodePanelVarInputStoreAdapter()
  const displaySegments = useMemo(() => tokenizeVariableReferences(value || '', nodes), [value, nodes])

  useEffect(() => {
    if (!isEditingRaw) {
      setDraftValue(value)
    }
  }, [value, isEditingRaw])

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    const val = e.target.value
    setDraftValue(val)
    onChange(val)

    // 检测 / 触发
    const cursorPos = e.target.selectionStart || 0
    const beforeCursor = val.slice(0, cursorPos)
    if (beforeCursor.endsWith('/') || beforeCursor.endsWith(' /')) {
      setDropdownOpen(true)
      setDropdownFilter('')
      // 计算下拉位置
      if (inputRef.current) {
        const rect = inputRef.current.getBoundingClientRect()
        setPosStyle({
          position: 'fixed',
          top: rect.bottom + 4,
          left: rect.left,
          zIndex: 200,
        })
      }
    }
  }

  const handleVarSelect = useCallback(
    (varRef: string) => {
      const currentVal = draftValue || value || ''
      // 找到最后一个 / 的位置，替换为变量
      const cursorPos = inputRef.current?.selectionStart || currentVal.length
      const beforeCursor = currentVal.slice(0, cursorPos)
      const afterCursor = currentVal.slice(cursorPos)
      const lastSlash = beforeCursor.lastIndexOf('/')
      const newVal = beforeCursor.slice(0, lastSlash) + varRef + afterCursor
      setDraftValue(newVal)
      onChange(newVal)
      setDropdownOpen(false)
      setIsEditingRaw(false)
      inputRef.current?.blur()
    },
    [draftValue, value, onChange]
  )

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' && dropdownOpen) {
      setDropdownOpen(false)
      e.preventDefault()
    }
  }

  const previewCommonStyle: React.CSSProperties = {
    width: '100%',
    border: '1px solid #e5e7eb',
    borderRadius: 8,
    background: '#fff',
    fontSize: 13,
    lineHeight: 1.6,
    cursor: 'text',
  }

  const previewContent = (
    <div
      onClick={() => {
        setIsEditingRaw(true)
        setDraftValue(value)
        setTimeout(() => inputRef.current?.focus(), 0)
      }}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          setIsEditingRaw(true)
          setDraftValue(value)
          setTimeout(() => inputRef.current?.focus(), 0)
        }
      }}
      style={{
        ...previewCommonStyle,
        minHeight: type === 'textarea' ? 120 : 38,
        padding: type === 'textarea' ? '10px 12px' : '8px 12px',
        display: 'flex',
        alignItems: type === 'textarea' ? 'flex-start' : 'center',
        flexWrap: 'wrap',
        gap: 6,
      }}
    >
      {value ? (
        displaySegments.map((segment, index) =>
          segment.type === 'text' ? (
            <span
              key={`text-${index}`}
              style={{
                whiteSpace: 'pre-wrap',
                color: '#111827',
              }}
            >
              {segment.value}
            </span>
          ) : (
            <span
              key={`ref-${index}`}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
                padding: '3px 9px',
                borderRadius: 10,
                background: '#f8fafc',
                border: '1px solid #dbe4ff',
                color: '#1f2937',
                maxWidth: '100%',
              }}
              title={`${segment.nodeId}.${segment.outputId}`}
            >
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  minWidth: 18,
                  height: 18,
                  padding: '0 4px',
                  borderRadius: 6,
                  background: '#eef2ff',
                  color: '#4f46e5',
                  fontSize: 11,
                  fontWeight: 700,
                  flexShrink: 0,
                }}
              >
                {'</>'}
              </span>
              <span
                style={{
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  fontWeight: 500,
                }}
              >
                {segment.nodeName}
              </span>
              <span style={{ color: '#4f46e5', fontWeight: 600, whiteSpace: 'nowrap' }}>
                {'{x}'}
                {segment.outputTitle}
              </span>
            </span>
          )
        )
      ) : (
        <span style={{ color: '#9ca3af' }}>{placeholder}</span>
      )}
    </div>
  )

  if (type === 'textarea') {
    return (
      <div style={{ position: 'relative' }}>
        {isEditingRaw ? (
          <textarea
            ref={inputRef as React.RefObject<HTMLTextAreaElement>}
            className="codeTextarea"
            onChange={handleChange}
            onBlur={() => setIsEditingRaw(false)}
            onFocus={() => {
              setIsEditingRaw(true)
              setDraftValue(value)
            }}
            onKeyDown={handleKeyDown}
            placeholder={placeholder}
            rows={rows}
            value={draftValue}
          />
        ) : previewContent}
        <VariableDropdown
          open={dropdownOpen}
          onClose={() => setDropdownOpen(false)}
          onSelect={handleVarSelect}
          filter={dropdownFilter}
        />
      </div>
    )
  }

  return (
    <div style={{ position: 'relative' }}>
      {isEditingRaw ? (
        <input
          ref={inputRef as React.RefObject<HTMLInputElement>}
          onChange={handleChange}
          onBlur={() => setIsEditingRaw(false)}
          onFocus={() => {
            setIsEditingRaw(true)
            setDraftValue(value)
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          type="text"
          value={draftValue}
        />
      ) : previewContent}
      <VariableDropdown
        open={dropdownOpen}
        onClose={() => setDropdownOpen(false)}
        onSelect={handleVarSelect}
        filter={dropdownFilter}
      />
    </div>
  )
}
