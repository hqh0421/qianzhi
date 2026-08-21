'use client'

import { ChangeEvent, KeyboardEvent as ReactKeyboardEvent, useEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { updateRow, type DataTableRow, type TableColumn } from '@/features/tables/api/table-detail'
import {
  cellDisplayValue,
  columnKey,
  columnTypeLabel,
  isEmptyValue,
  parseCellInput,
  parseValue,
  valueToEditorText,
  valueToText,
} from '@/features/tables/model/table-detail'

export function CellEditor({
  column,
  focusRequested,
  onFocused,
  onOpenEditor,
  row,
  tableId,
  onSaved,
}: {
  column: TableColumn
  focusRequested?: boolean
  onFocused?: () => void
  onOpenEditor: (row: DataTableRow, column: TableColumn) => void
  row: DataTableRow
  tableId: string
  onSaved: (row: DataTableRow) => void
}) {
  const key = columnKey(column)
  const [value, setValue] = useState(valueToText(row.data[key]))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const controlRef = useRef<HTMLInputElement | HTMLSelectElement | null>(null)
  const missingRequiredValue = !!column.required && isEmptyValue(value)

  useEffect(() => {
    setValue(valueToText(row.data[key]))
    setError('')
  }, [key, row.data])

  useEffect(() => {
    if (!focusRequested || !controlRef.current) return
    controlRef.current.focus()
    if ('select' in controlRef.current && typeof controlRef.current.select === 'function') {
      controlRef.current.select()
    }
    onFocused?.()
  }, [focusRequested, onFocused])

  async function save() {
    const nextValue = parseValue(value, column.type)
    if (column.required && isEmptyValue(nextValue)) {
      setError(`“${column.name}”为必填项`)
      return
    }
    if (JSON.stringify(nextValue) === JSON.stringify(row.data[key] ?? null)) return
    setSaving(true)
    setError('')
    try {
      const result = await updateRow(tableId, row.id, { [key]: nextValue })
      onSaved(result.row)
    } catch (error) {
      setError(error instanceof Error ? error.message : '保存单元格失败')
    } finally {
      setSaving(false)
    }
  }

  const inputClassName = [
    'qtCellInput',
    missingRequiredValue ? 'requiredMissing' : '',
    error ? 'hasError' : '',
  ].filter(Boolean).join(' ')

  if (column.type === 'boolean') {
    return (
      <div className="qtCellEditor" title={error || (missingRequiredValue ? `“${column.name}”为必填项` : undefined)}>
        <select
          aria-invalid={missingRequiredValue || !!error}
          className={inputClassName}
          disabled={saving}
          ref={(node) => { controlRef.current = node }}
          value={value}
          onBlur={save}
          onChange={(event) => {
            setValue(event.target.value)
            if (event.target.value) setError('')
          }}
          onClick={() => onOpenEditor(row, column)}
        >
          <option value="">请选择</option>
          <option value="true">是</option>
          <option value="false">否</option>
        </select>
        {missingRequiredValue ? <span className="qtRequiredHint">必填</span> : null}
      </div>
    )
  }

  return (
    <div className="qtCellEditor" title={error || (missingRequiredValue ? `“${column.name}”为必填项` : undefined)}>
      <input
        aria-invalid={missingRequiredValue || !!error}
        className={inputClassName}
        disabled={saving}
        placeholder={column.required ? '请输入必填内容' : undefined}
        ref={(node) => { controlRef.current = node }}
        type={column.type === 'number' ? 'number' : column.type === 'date' ? 'date' : 'text'}
        value={value}
        onBlur={save}
        onChange={(event) => {
          setValue(event.target.value)
          if (event.target.value.trim()) setError('')
        }}
        onClick={() => onOpenEditor(row, column)}
        onKeyDown={(event) => {
          if (event.key === 'Enter') event.currentTarget.blur()
        }}
      />
      {missingRequiredValue ? <span className="qtRequiredHint">必填</span> : null}
    </div>
  )
}

export function CellEditDialog({
  column,
  row,
  tableId,
  onClose,
  onSaved,
}: {
  column: TableColumn
  row: DataTableRow
  tableId: string
  onClose: () => void
  onSaved: (row: DataTableRow) => void
}) {
  const key = columnKey(column)
  const [value, setValue] = useState(valueToText(row.data[key]))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLTextAreaElement | HTMLSelectElement>(null)
  const requiredMissing = column.required && isEmptyValue(parseValue(value, column.type))

  useEffect(() => {
    inputRef.current?.focus()
  }, [])

  async function save() {
    const nextValue = parseValue(value, column.type)
    if (column.required && isEmptyValue(nextValue)) {
      setError(`“${column.name}”为必填项，请先填写内容。`)
      return
    }
    setSaving(true)
    setError('')
    try {
      const result = await updateRow(tableId, row.id, { [key]: nextValue })
      onSaved(result.row)
      onClose()
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : '保存单元格失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="qtCellDialogBackdrop" onMouseDown={onClose}>
      <section className="qtCellDialog" role="dialog" aria-modal="true" aria-label={`编辑${column.name}`} onMouseDown={(event) => event.stopPropagation()}>
        <header><strong>{column.name}</strong><span>{columnTypeLabel(column.type)}</span></header>
        {column.type === 'boolean' ? (
          <select ref={inputRef as any} value={value} onChange={(event) => setValue(event.target.value)} aria-invalid={requiredMissing || !!error}>
            <option value="">请选择</option><option value="true">是</option><option value="false">否</option>
          </select>
        ) : (
          <textarea
            ref={inputRef as any}
            className={requiredMissing || error ? 'invalid' : ''}
            value={value}
            onChange={(event) => { setValue(event.target.value); setError('') }}
            onKeyDown={(event) => {
              if (event.key === 'Escape') onClose()
              if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') void save()
            }}
          />
        )}
        {error ? <p className="qtCellDialogError" role="alert">{error}</p> : null}
        <footer><span>Ctrl/⌘ + Enter 保存 · Esc 取消</span><div><button onClick={onClose} type="button">取消</button><button className="qtPrimary" disabled={saving} onClick={() => void save()} type="button">{saving ? '保存中...' : '保存'}</button></div></footer>
      </section>
    </div>
  )
}

export function InlineCellEditor({
  column,
  row,
  tableId,
  onClose,
  onSaved,
}: {
  column: TableColumn
  row: DataTableRow
  tableId: string
  onClose: () => void
  onSaved: (row: DataTableRow) => void
}) {
  const key = columnKey(column)
  const [value, setValue] = useState(valueToEditorText(row.data[key], column.type))
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const controlRef = useRef<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement | null>(null)
  const savingRef = useRef(false)

  useEffect(() => {
    setValue(valueToEditorText(row.data[key], column.type))
    setError('')
  }, [column.type, key, row.data])

  useEffect(() => {
    controlRef.current?.focus()
    if (controlRef.current && 'select' in controlRef.current && typeof controlRef.current.select === 'function') {
      controlRef.current.select()
    }
    if (column.type === 'date' && controlRef.current instanceof HTMLInputElement && typeof controlRef.current.showPicker === 'function') {
      requestAnimationFrame(() => {
        try {
          if (controlRef.current instanceof HTMLInputElement) controlRef.current.showPicker()
        } catch {
          // Some browsers only allow showPicker during direct user activation.
        }
      })
    }
  }, [])

  async function save() {
    if (savingRef.current) return
    const parsed = parseCellInput(value, column.type)
    if (!parsed.ok) {
      setError(parsed.error)
      return
    }
    if (column.required && isEmptyValue(parsed.nextValue)) {
      setError(`“${column.name}”为必填项`)
      return
    }
    if (JSON.stringify(parsed.nextValue) === JSON.stringify(row.data[key] ?? null)) {
      onClose()
      return
    }
    savingRef.current = true
    setSaving(true)
    setError('')
    try {
      const result = await updateRow(tableId, row.id, { [key]: parsed.nextValue })
      onSaved(result.row)
      onClose()
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : '保存单元格失败')
    } finally {
      savingRef.current = false
      setSaving(false)
    }
  }

  const inputClassName = [
    'qtInlineCellInput',
    `type-${column.type}`,
    error ? 'hasError' : '',
  ].filter(Boolean).join(' ')

  const commonProps = {
    'aria-invalid': !!error,
    className: inputClassName,
    disabled: saving,
    value,
    onBlur: () => void save(),
    onChange: (event: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
      setValue(event.target.value)
      setError('')
    },
    onKeyDown: (event: ReactKeyboardEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
      }
      if (event.key === 'Enter' && (column.type !== 'json' || event.ctrlKey || event.metaKey)) {
        event.preventDefault()
        void save()
      }
    },
  }

  return (
    <div className="qtInlineCellEditor" onMouseDown={(event) => event.stopPropagation()}>
      {column.type === 'boolean' ? (
        <input {...commonProps} ref={(node) => { controlRef.current = node }} type="checkbox" checked={value === 'true'} onChange={(event) => setValue(event.target.checked ? 'true' : 'false')} />
      ) : column.type === 'json' || column.type === 'text' ? (
        <textarea {...commonProps} ref={(node) => { controlRef.current = node }} />
      ) : (
        <input {...commonProps} ref={(node) => { controlRef.current = node }} type={column.type === 'number' ? 'number' : column.type === 'date' ? 'date' : 'text'} />
      )}
      {error ? <span className="qtInlineCellError" role="alert">{error}</span> : null}
    </div>
  )
}

export function DisplayCell({ column, row, onOpenEditor }: { column: TableColumn; row: DataTableRow; onOpenEditor: (row: DataTableRow, column: TableColumn) => void }) {
  const rawValue = row.data[columnKey(column)]
  const value = cellDisplayValue(column, rawValue)
  const missing = column.required && isEmptyValue(rawValue)
  const booleanState = column.type === 'boolean' ? (rawValue === true ? 'isTrue' : rawValue === false ? 'isFalse' : 'isEmpty') : ''
  const className = [
    'qtCellDisplay',
    `type-${column.type}`,
    booleanState,
    missing ? 'requiredMissing' : '',
  ].filter(Boolean).join(' ')
  if (column.type === 'boolean') {
    return (
      <button className={className} onClick={() => onOpenEditor(row, column)} type="button">
        <span className="qtBooleanCellBox" aria-hidden="true">{rawValue === true ? <Check size={13} /> : null}</span>
      </button>
    )
  }
  return <button className={className} onClick={() => onOpenEditor(row, column)} type="button"><span>{value || (missing ? '必填' : '')}</span></button>
}

