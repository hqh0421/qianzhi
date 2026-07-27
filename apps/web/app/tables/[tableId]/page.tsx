'use client'

import { ChangeEvent, KeyboardEvent as ReactKeyboardEvent, MouseEvent as ReactMouseEvent, useEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { useParams } from 'next/navigation'
import {
  ArrowDownAZ,
  ArrowLeft,
  ArrowUpAZ,
  AlertTriangle,
  CheckSquare,
  Check,
  Columns3,
  Download,
  FileUp,
  Filter,
  Globe2,
  Building2,
  Mail,
  MoreHorizontal,
  Pencil,
  Phone,
  Pin,
  PinOff,
  Plus,
  RefreshCcw,
  Search,
  ShieldCheck,
  Sparkles,
  Table2,
  Trash2,
  X,
} from 'lucide-react'
import {
  addColumn,
  deleteColumn,
  deleteRow,
  deleteRowsByFilter,
  downloadTableCsv,
  getTable,
  importCsvIntoTable,
  insertRow,
  queryRows,
  updateColumn,
  updateRow,
  updateTable,
  type DataTable,
  type DataTableRow,
  type SortDirection,
  type TableColumn,
  type TableColumnType,
} from '@/lib/tables'
import './page.css'

const columnTypes: Array<{ value: TableColumnType; label: string }> = [
  { value: 'text', label: '文本' },
  { value: 'number', label: '数字' },
  { value: 'boolean', label: '布尔' },
  { value: 'date', label: '日期' },
  { value: 'json', label: 'JSON' },
]

type EnrichmentOption = {
  id: string
  label: string
  description: string
  outputName: string
  outputType: TableColumnType
  inputs: string[]
  resultFields: string[]
  icon: typeof Mail
}

type TableDialog =
  | { mode: 'error'; title: string; message: string }
  | { mode: 'confirm'; title: string; message: string; confirmLabel: string; danger?: boolean; onConfirm: () => Promise<void> }
  | { mode: 'input'; title: string; label: string; value: string; confirmLabel: string; onConfirm: (value: string) => Promise<void> }

const enrichmentOptions: EnrichmentOption[] = [
  {
    id: 'work-email',
    label: '工作邮箱',
    description: '根据姓名、公司或 LinkedIn 地址查找工作邮箱。',
    outputName: '工作邮箱',
    outputType: 'text',
    inputs: ['姓名', '公司', 'LinkedIn'],
    resultFields: ['邮箱', '置信度', '来源'],
    icon: Mail,
  },
  {
    id: 'email-verification',
    label: '邮箱验证',
    description: '检查邮箱的可投递性和风险状态。',
    outputName: '邮箱验证',
    outputType: 'json',
    inputs: ['邮箱'],
    resultFields: ['状态', '风险', '原因'],
    icon: ShieldCheck,
  },
  {
    id: 'phone-number',
    label: '电话号码',
    description: '根据联系人姓名、公司或 LinkedIn 地址查找电话号码。',
    outputName: '电话号码',
    outputType: 'text',
    inputs: ['姓名', '公司', 'LinkedIn'],
    resultFields: ['电话', '国家/地区', '来源'],
    icon: Phone,
  },
  {
    id: 'company-domain',
    label: '公司域名',
    description: '根据公司名称查找网站域名。',
    outputName: '公司域名',
    outputType: 'text',
    inputs: ['公司'],
    resultFields: ['域名', '匹配度'],
    icon: Globe2,
  },
  {
    id: 'company-info',
    label: '公司信息',
    description: '根据域名查询公司规模、行业和简介。',
    outputName: '公司信息',
    outputType: 'json',
    inputs: ['域名', '公司'],
    resultFields: ['行业', '规模', '简介'],
    icon: Building2,
  },
]

const operators = [
  { value: '$contains', label: '包含' },
  { value: '$eq', label: '等于' },
  { value: '$startsWith', label: '开头是' },
  { value: '$endsWith', label: '结尾是' },
  { value: '$gt', label: '大于' },
  { value: '$gte', label: '大于等于' },
  { value: '$lt', label: '小于' },
  { value: '$lte', label: '小于等于' },
  { value: '$empty', label: '为空' },
]

function columnKey(column: TableColumn) {
  return column.id || column.name
}

function columnTypeLabel(type: TableColumnType) {
  return columnTypes.find((item) => item.value === type)?.label || type
}

function valueToText(value: unknown) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function isEmptyValue(value: unknown) {
  return value === null || value === undefined || (typeof value === 'string' && value.trim() === '')
}

function parseValue(value: string, type: TableColumnType) {
  if (value === '') return null
  if (type === 'number') return Number(value)
  if (type === 'boolean') return ['true', '1', 'yes', 'y', '是'].includes(value.trim().toLowerCase())
  if (type === 'json') {
    try {
      return JSON.parse(value)
    } catch {
      return value
    }
  }
  return value
}

function parseCellInput(value: string, type: TableColumnType): { ok: true; nextValue: unknown } | { ok: false; error: string } {
  if (value.trim() === '') return { ok: true, nextValue: null }
  if (type === 'number') {
    const nextValue = Number(value)
    return Number.isFinite(nextValue) ? { ok: true, nextValue } : { ok: false, error: '请输入有效数字' }
  }
  if (type === 'boolean') return { ok: true, nextValue: value === 'true' }
  if (type === 'json') {
    try {
      return { ok: true, nextValue: JSON.parse(value) }
    } catch {
      return { ok: false, error: 'JSON 格式无效' }
    }
  }
  return { ok: true, nextValue: value }
}

function valueToEditorText(value: unknown, type: TableColumnType) {
  if (value === null || value === undefined) return ''
  if (type === 'date') return String(value).slice(0, 10)
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  return String(value)
}

function cellDisplayValue(column: TableColumn, value: unknown) {
  if (isEmptyValue(value)) return ''
  if (column.type === 'boolean') return value === true ? '是' : '否'
  if (column.type === 'date') return String(value).slice(0, 10)
  if (column.type === 'json') return typeof value === 'object' ? JSON.stringify(value) : String(value)
  return valueToText(value)
}

function buildFilter(column: string, operator: string, value: string) {
  if (!column) return undefined
  if (operator === '$empty') return { [column]: { $empty: true } }
  if (operator === '$eq') return { [column]: value }
  return { [column]: { [operator]: value } }
}

function blankRow(columns: TableColumn[]) {
  return Object.fromEntries(columns.map((column) => [columnKey(column), null]))
}

function sortColumns(columns: TableColumn[], order?: string[], pinned?: string[]) {
  const byKey = new Map(columns.map((column) => [columnKey(column), column]))
  const ordered = [...(order || []), ...columns.map(columnKey)]
    .filter((key, index, array) => byKey.has(key) && array.indexOf(key) === index)
    .map((key) => byKey.get(key)!)
  const pinnedSet = new Set(pinned || [])
  return [...ordered.filter((column) => pinnedSet.has(columnKey(column))), ...ordered.filter((column) => !pinnedSet.has(columnKey(column)))]
}

function CellEditor({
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

function CellEditDialog({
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

function InlineCellEditor({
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

function DisplayCell({ column, row, onOpenEditor }: { column: TableColumn; row: DataTableRow; onOpenEditor: (row: DataTableRow, column: TableColumn) => void }) {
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

export default function TableDetailPage() {
  const params = useParams<{ tableId: string }>()
  const tableId = decodeURIComponent(params.tableId)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [table, setTable] = useState<DataTable | null>(null)
  const [rows, setRows] = useState<DataTableRow[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [selectedRows, setSelectedRows] = useState<Set<string>>(new Set())
  const [filterOpen, setFilterOpen] = useState(false)
  const [filterColumn, setFilterColumn] = useState('')
  const [filterOperator, setFilterOperator] = useState('$contains')
  const [filterValue, setFilterValue] = useState('')
  const [sortColumn, setSortColumn] = useState('')
  const [sortDirection, setSortDirection] = useState<SortDirection>('asc')
  const [findOpen, setFindOpen] = useState(false)
  const [findText, setFindText] = useState('')
  const [columnMenu, setColumnMenu] = useState<string | null>(null)
  const [activeRow, setActiveRow] = useState<DataTableRow | null>(null)
  const [rowDrawerError, setRowDrawerError] = useState('')
  const [newColumnOpen, setNewColumnOpen] = useState(false)
  const [newColumnPickerAnchor, setNewColumnPickerAnchor] = useState<'header' | 'inline' | null>(null)
  const [newColumnPosition, setNewColumnPosition] = useState<number | undefined>(undefined)
  const [newColumnName, setNewColumnName] = useState('')
  const [newColumnType, setNewColumnType] = useState<TableColumnType>('text')
  const [newColumnRequired, setNewColumnRequired] = useState(false)
  const [newColumnUnique, setNewColumnUnique] = useState(false)
  const [columnWidths, setColumnWidths] = useState<Record<string, number>>({})
  const [renamingColumn, setRenamingColumn] = useState<{ id: string; name: string } | null>(null)
  const [focusCell, setFocusCell] = useState<{ rowId: string; columnId: string } | null>(null)
  const [cellEditor, setCellEditor] = useState<{ row: DataTableRow; column: TableColumn } | null>(null)
  const [editingColumn, setEditingColumn] = useState<TableColumn | null>(null)
  const [columnEditorName, setColumnEditorName] = useState('')
  const [columnEditorType, setColumnEditorType] = useState<TableColumnType>('text')
  const [columnEditorRequired, setColumnEditorRequired] = useState(false)
  const [columnEditorUnique, setColumnEditorUnique] = useState(false)
  const [enrichmentOpen, setEnrichmentOpen] = useState(false)
  const [enrichmentSearch, setEnrichmentSearch] = useState('')
  const [selectedEnrichment, setSelectedEnrichment] = useState<EnrichmentOption | null>(null)
  const [enrichmentColumnName, setEnrichmentColumnName] = useState('')
  const [enrichmentColumnType, setEnrichmentColumnType] = useState<TableColumnType>('text')
  const [enrichmentInputs, setEnrichmentInputs] = useState<Record<string, string>>({})
  const [dialog, setDialog] = useState<TableDialog | null>(null)
  const [dialogValue, setDialogValue] = useState('')
  const [dialogBusy, setDialogBusy] = useState(false)

  const columns = useMemo(
    () => sortColumns(table?.schema.columns || [], table?.metadata.columnOrder, table?.metadata.pinnedColumns),
    [table],
  )

  const displayRows = useMemo(() => {
    if (!findText.trim()) return rows
    const term = findText.trim().toLowerCase()
    return rows.filter((row) => columns.some((column) => valueToText(row.data[columnKey(column)]).toLowerCase().includes(term)))
  }, [columns, findText, rows])

  function showError(error: unknown, fallback: string) {
    setDialog({
      mode: 'error',
      title: '操作失败',
      message: error instanceof Error ? error.message : fallback,
    })
  }

  async function confirmDialogAction() {
    if (!dialog || dialog.mode === 'error') {
      setDialog(null)
      return
    }
    setDialogBusy(true)
    try {
      if (dialog.mode === 'input') {
        const nextValue = dialogValue.trim()
        if (!nextValue) return
        await dialog.onConfirm(nextValue)
      } else {
        await dialog.onConfirm()
      }
      setDialog(null)
      setDialogValue('')
    } catch (error) {
      showError(error, '操作失败')
    } finally {
      setDialogBusy(false)
    }
  }

  async function loadEverything() {
    setLoading(true)
    try {
      const nextTable = await getTable(tableId)
      setTable(nextTable)
      setColumnWidths(nextTable.metadata.columnWidths || {})
      const filter = buildFilter(filterColumn, filterOperator, filterValue)
      const sort = sortColumn ? { [sortColumn]: sortDirection } : undefined
      const result = await queryRows(tableId, { filter, sort, limit: 1000 })
      setRows(result.rows || [])
      setSelectedRows(new Set())
    } catch (error) {
      showError(error, '加载数据表失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadEverything()
  }, [tableId])

  useEffect(() => {
    const handleKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'f') {
        event.preventDefault()
        setFindOpen(true)
      }
      if (event.key === 'Escape') {
        setFindOpen(false)
        setFindText('')
        setColumnMenu(null)
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [])

  async function persistTable(next: DataTable) {
    setTable(next)
    await updateTable(next.id, { metadata: next.metadata })
  }

  function toggleColumnTypePicker(anchor: 'header' | 'inline', position = columns.length) {
    const next = newColumnPickerAnchor === anchor ? null : anchor
    setNewColumnPickerAnchor(next)
    setNewColumnPosition(next ? position : undefined)
    setNewColumnOpen(false)
    setEnrichmentOpen(false)
    setEditingColumn(null)
    setColumnMenu(null)
  }

  function openEnrichmentPicker(position = newColumnPosition ?? columns.length) {
    setNewColumnPosition(position)
    setNewColumnPickerAnchor(null)
    setNewColumnOpen(false)
    setColumnMenu(null)
    setSelectedEnrichment(null)
    setEnrichmentSearch('')
    setEditingColumn(null)
    setEnrichmentOpen(true)
  }

  function openColumnComposer(type: TableColumnType = 'text', position = newColumnPosition ?? columns.length) {
    setNewColumnName('')
    setNewColumnType(type)
    setNewColumnRequired(false)
    setNewColumnUnique(false)
    setNewColumnPosition(position)
    setNewColumnPickerAnchor(null)
    setColumnMenu(null)
    setEnrichmentOpen(false)
    setSelectedEnrichment(null)
    setEditingColumn(null)
    setNewColumnOpen(true)
  }

  function openColumnEditor(column: TableColumn) {
    setEditingColumn(column)
    setColumnEditorName(column.name)
    setColumnEditorType(column.type)
    setColumnEditorRequired(!!column.required)
    setColumnEditorUnique(!!column.unique)
    setColumnMenu(null)
    setNewColumnOpen(false)
    setNewColumnPickerAnchor(null)
    setEnrichmentOpen(false)
    setSelectedEnrichment(null)
  }

  function chooseEnrichment(option: EnrichmentOption) {
    setSelectedEnrichment(option)
    setEnrichmentColumnName(option.outputName)
    setEnrichmentColumnType(option.outputType)
    setEnrichmentInputs(Object.fromEntries(option.inputs.map((input) => [input, ''])))
  }

  async function handleAddColumn() {
    if (!table || !newColumnName.trim()) return
    setBusy(true)
    try {
      const updated = await addColumn(table.id, {
        name: newColumnName.trim(),
        type: newColumnType,
        required: newColumnRequired,
        unique: newColumnUnique,
      }, newColumnPosition)
      setTable(updated)
      setNewColumnName('')
      setNewColumnType('text')
      setNewColumnRequired(false)
      setNewColumnUnique(false)
      setNewColumnPosition(undefined)
      setNewColumnOpen(false)
      await loadRowsOnly(updated)
    } catch (error) {
      showError(error, '添加列失败')
    } finally {
      setBusy(false)
    }
  }

  async function handleSaveColumnEditor() {
    if (!table || !editingColumn || !columnEditorName.trim()) return
    setBusy(true)
    try {
      const updated = await updateColumn(table.id, columnKey(editingColumn), {
        name: columnEditorName.trim(),
        type: columnEditorType,
        required: columnEditorRequired,
        unique: columnEditorUnique,
      })
      const fresh = await getTable(updated.id)
      setTable(fresh)
      setColumnWidths(fresh.metadata.columnWidths || {})
      setEditingColumn(null)
      await loadRowsOnly(fresh)
    } catch (error) {
      showError(error, '更新列失败')
    } finally {
      setBusy(false)
    }
  }

  async function handleCreateEnrichmentColumn() {
    if (!table || !selectedEnrichment || !enrichmentColumnName.trim()) return
    setBusy(true)
    try {
      const updated = await addColumn(table.id, {
        name: enrichmentColumnName.trim(),
        type: enrichmentColumnType,
        required: false,
        unique: false,
      }, newColumnPosition)
      setTable(updated)
      setSelectedEnrichment(null)
      setEnrichmentColumnName('')
      setEnrichmentColumnType('text')
      setEnrichmentInputs({})
      setNewColumnPosition(undefined)
      setEnrichmentOpen(false)
      await loadRowsOnly(updated)
    } catch (error) {
      showError(error, '添加扩展能力列失败')
    } finally {
      setBusy(false)
    }
  }

  async function loadRowsOnly(nextTable = table) {
    if (!nextTable) return
    const filter = buildFilter(filterColumn, filterOperator, filterValue)
    const sort = sortColumn ? { [sortColumn]: sortDirection } : undefined
    const result = await queryRows(nextTable.id, { filter, sort, limit: 1000 })
    setRows(result.rows || [])
  }

  async function handleUpdateColumn(column: TableColumn, updates: Partial<Pick<TableColumn, 'name' | 'type' | 'required' | 'unique'>>) {
    if (!table) return
    setBusy(true)
    try {
      const updated = await updateColumn(table.id, columnKey(column), updates)
      setTable(updated)
      setColumnMenu(null)
    } catch (error) {
      showError(error, '更新列失败')
    } finally {
      setBusy(false)
    }
  }

  async function handleToggleColumnFlag(
    column: TableColumn,
    key: 'required' | 'unique',
    checked: boolean,
  ) {
    if (!table) return
    setBusy(true)
    try {
      const updated = await updateColumn(table.id, columnKey(column), { [key]: checked })
      setTable(updated)
    } catch (error) {
      showError(error, '更新列约束失败')
    } finally {
      setBusy(false)
    }
  }

  function requestDeleteColumn(column: TableColumn) {
    if (!table) return
    setDialog({
      mode: 'confirm',
      title: '删除列',
      message: `确认删除列“${column.name}”？这一列的数据也会被移除。`,
      confirmLabel: '删除',
      danger: true,
      onConfirm: async () => {
        const updated = await deleteColumn(table.id, columnKey(column))
        setTable(updated)
        setEditingColumn(null)
        await loadRowsOnly(updated)
      },
    })
  }

  async function handleDeleteColumn(column: TableColumn) {
    if (!table) return
    const updated = await deleteColumn(table.id, columnKey(column))
    setTable(updated)
    await loadRowsOnly(updated)
  }

  async function handleAddRow(position?: number) {
    if (!table) return
    setBusy(true)
    try {
      const result = await insertRow(table.id, blankRow(columns), position, true)
      setRows((current) => {
        const next = [...current]
        next.splice(Math.max(0, Math.min(position ?? next.length, next.length)), 0, result.row)
        return next
      })
      setTable((current) => current ? { ...current, rowCount: current.rowCount + 1 } : current)
      const firstRequiredColumn = columns.find((column) => column.required) || columns[0]
      if (firstRequiredColumn) {
        setCellEditor({ row: result.row, column: firstRequiredColumn })
      }
    } catch (error) {
      showError(error, '添加行失败')
    } finally {
      setBusy(false)
    }
  }

  async function handleDuplicateRows(ids: string[]) {
    if (!table) return
    setBusy(true)
    try {
      for (const row of rows.filter((item) => ids.includes(item.id))) {
        await insertRow(table.id, row.data)
      }
      await loadEverything()
    } catch (error) {
      showError(error, '复制行失败')
    } finally {
      setBusy(false)
    }
  }

  function requestDeleteRows(ids: string[], afterDelete?: () => void) {
    if (!table || !ids.length) return
    setDialog({
      mode: 'confirm',
      title: '删除行',
      message: `确认删除 ${ids.length} 行？`,
      confirmLabel: '删除',
      danger: true,
      onConfirm: async () => {
        await handleDeleteRows(ids)
        afterDelete?.()
      },
    })
  }

  async function handleDeleteRows(ids: string[]) {
    if (!table || !ids.length) return
    setBusy(true)
    try {
      if (ids.length === 1) await deleteRow(table.id, ids[0])
      else await deleteRowsByFilter(table.id, { rowIds: ids })
      await loadEverything()
    } catch (error) {
      showError(error, '删除行失败')
      throw error
    } finally {
      setBusy(false)
    }
  }

  async function handleCsvChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file || !table) return
    setBusy(true)
    try {
      const result = await importCsvIntoTable(table.id, file)
      setTable(result.table)
      await loadRowsOnly(result.table)
    } catch (error) {
      showError(error, 'CSV 导入失败')
    } finally {
      setBusy(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  async function handleMoveColumn(column: TableColumn, delta: number) {
    if (!table) return
    const keys = columns.map(columnKey)
    const from = keys.indexOf(columnKey(column))
    const to = Math.max(0, Math.min(keys.length - 1, from + delta))
    if (from === to) return
    keys.splice(to, 0, keys.splice(from, 1)[0])
    await persistTable({ ...table, metadata: { ...table.metadata, columnOrder: keys } })
    setColumnMenu(null)
  }

  async function handleTogglePin(column: TableColumn) {
    if (!table) return
    const key = columnKey(column)
    const pinned = new Set(table.metadata.pinnedColumns || [])
    if (pinned.has(key)) pinned.delete(key)
    else pinned.add(key)
    await persistTable({ ...table, metadata: { ...table.metadata, pinnedColumns: [...pinned] } })
    setColumnMenu(null)
  }

  function startResize(event: ReactMouseEvent, key: string) {
    if (!table) return
    event.preventDefault()
    const startX = event.clientX
    const startWidth = columnWidths[key] || 180
    let latest = startWidth
    const onMove = (moveEvent: MouseEvent) => {
      latest = Math.max(120, Math.min(520, startWidth + moveEvent.clientX - startX))
      setColumnWidths((current) => ({ ...current, [key]: latest }))
    }
    const onUp = () => {
      document.removeEventListener('mousemove', onMove)
      document.removeEventListener('mouseup', onUp)
      const nextWidths = { ...columnWidths, [key]: latest }
      setColumnWidths(nextWidths)
      void persistTable({ ...table, metadata: { ...table.metadata, columnWidths: nextWidths } })
    }
    document.addEventListener('mousemove', onMove)
    document.addEventListener('mouseup', onUp)
  }

  function toggleRow(rowId: string) {
    setSelectedRows((current) => {
      const next = new Set(current)
      if (next.has(rowId)) next.delete(rowId)
      else next.add(rowId)
      return next
    })
  }

  function handleSavedRow(nextRow: DataTableRow) {
    setRows((current) => current.map((row) => (row.id === nextRow.id ? nextRow : row)))
    setActiveRow((current) => (current?.id === nextRow.id ? nextRow : current))
  }

  async function handleCellActivate(row: DataTableRow, column: TableColumn) {
    if (column.type !== 'boolean') {
      setCellEditor({ row, column })
      return
    }
    if (!table) return
    const key = columnKey(column)
    const nextValue = row.data[key] === true ? false : true
    try {
      const result = await updateRow(table.id, row.id, { [key]: nextValue })
      handleSavedRow(result.row)
    } catch (error) {
      showError(error, '保存布尔值失败')
    }
  }

  function openRowDrawer(row: DataTableRow) {
    setRowDrawerError('')
    setActiveRow(row)
  }

  async function handleDrawerCellSave(column: TableColumn) {
    if (!table || !activeRow) return
    const key = columnKey(column)
    const value = activeRow.data[key]
    if (column.required && isEmptyValue(value)) {
      setRowDrawerError(`“${column.name}”为必填项，请填写后再保存`)
      return
    }

    setRowDrawerError('')
    try {
      const result = await updateRow(table.id, activeRow.id, { [key]: value })
      handleSavedRow(result.row)
    } catch (error) {
      setRowDrawerError(error instanceof Error ? error.message : '保存行数据失败')
    }
  }

  const allSelected = displayRows.length > 0 && displayRows.every((row) => selectedRows.has(row.id))

  return (
    <main className="qtPage" onClick={() => { setColumnMenu(null); setNewColumnOpen(false); setNewColumnPickerAnchor(null) }}>
      <header className="qtHeader">
        <div className="qtBreadcrumbs">
          <Link className="qtBackIconLink" href="/tables" aria-label="返回" title="返回"><ArrowLeft size={17} /></Link>
        </div>
        <div className="qtHeaderActions">
          <input ref={fileInputRef} type="file" accept=".csv,text/csv" hidden onChange={handleCsvChange} />
          <button className="qtButton" disabled={busy || !table} onClick={() => fileInputRef.current?.click()} type="button">
            <FileUp size={15} /> 导入 CSV
          </button>
          <button className="qtButton" disabled={!table} onClick={() => table && void downloadTableCsv(table.id, table.name)} type="button">
            <Download size={15} /> 导出 CSV
          </button>
          <div className="qtNewColumnMenuWrap" onClick={(event) => event.stopPropagation()}>
            <button className="qtButton qtPrimary" disabled={busy || !table} onClick={() => toggleColumnTypePicker('header', columns.length)} type="button">
              <Plus size={15} /> 新建列
            </button>
            {newColumnPickerAnchor === 'header' && (
              <div className="qtColumnTypePicker">
                <p>选择新列类型</p>
                <button onClick={() => openEnrichmentPicker()} type="button"><span><Sparkles size={14} /> 扩展能力</span><small>自动补全联系人和公司信息</small></button>
                {columnTypes.map((item) => <button key={item.value} onClick={() => openColumnComposer(item.value)} type="button"><span>{item.label}</span><small>新建{item.label}列</small></button>)}
              </div>
            )}
            {newColumnOpen && (
              <aside className="qtNewColumnPopover">
                <button className="qtColumnDrawerClose" onClick={() => setNewColumnOpen(false)} title="关闭" type="button"><X size={16} /></button>
                <label>
                  <span>列名称</span>
                  <input autoFocus placeholder="例如：状态" value={newColumnName} onChange={(event) => setNewColumnName(event.target.value)} />
                </label>
                <label>
                  <span>字段类型</span>
                  <select value={newColumnType} onChange={(event) => setNewColumnType(event.target.value as TableColumnType)}>
                    {columnTypes.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
                  </select>
                </label>
                <div className="qtNewColumnChecks">
                  <label className="qtNewColumnCheck">
                    <input checked={newColumnRequired} type="checkbox" onChange={(event) => setNewColumnRequired(event.target.checked)} />
                    必填
                  </label>
                  <label className="qtNewColumnCheck">
                    <input checked={newColumnUnique} type="checkbox" onChange={(event) => setNewColumnUnique(event.target.checked)} />
                    唯一
                  </label>
                </div>
                <div className="qtNewColumnActions">
                  <button
                    className="qtButton"
                    onClick={() => {
                      setNewColumnOpen(false)
                      setNewColumnName('')
                      setNewColumnType('text')
                      setNewColumnRequired(false)
                      setNewColumnUnique(false)
                      setNewColumnPosition(undefined)
                    }}
                    type="button"
                  >
                    取消
                  </button>
                  <button className="qtButton qtPrimary" disabled={!newColumnName.trim() || busy} onClick={handleAddColumn} type="button">创建</button>
                </div>
              </aside>
            )}
          </div>
        </div>
      </header>

      <section className="qtOptions">
        <button className={`qtButton ${filterOpen ? 'active' : ''}`} onClick={() => setFilterOpen((value) => !value)} type="button">
          <Filter size={15} /> 筛选
        </button>
        <select value={sortColumn} onChange={(event) => setSortColumn(event.target.value)}>
          <option value="">默认顺序</option>
          {columns.map((column) => <option key={columnKey(column)} value={columnKey(column)}>{column.name}</option>)}
          <option value="createdAt">创建时间</option>
          <option value="updatedAt">更新时间</option>
        </select>
        <button className="qtButton" onClick={() => setSortDirection((value) => (value === 'asc' ? 'desc' : 'asc'))} type="button">
          {sortDirection === 'asc' ? <ArrowUpAZ size={15} /> : <ArrowDownAZ size={15} />}
          {sortDirection === 'asc' ? '升序' : '降序'}
        </button>
        <button className="qtIconButton" onClick={() => void loadEverything()} title="刷新" type="button">
          <RefreshCcw size={15} />
        </button>
        <span className="qtSchemaSummary"><Columns3 size={15} /> {columns.length} 列</span>
        {findOpen && (
          <label className="qtFindBox">
            <Search size={15} />
            <input autoFocus placeholder="查找表格内容..." value={findText} onChange={(event) => setFindText(event.target.value)} />
            <button onClick={() => { setFindOpen(false); setFindText('') }} type="button"><X size={14} /></button>
          </label>
        )}
        {!findOpen && (
          <button className="qtIconButton qtFindTrigger" onClick={() => setFindOpen(true)} title="查找" type="button">
            <Search size={15} />
          </button>
        )}
      </section>

      {filterOpen && (
        <section className="qtFilterPanel">
          <select value={filterColumn} onChange={(event) => setFilterColumn(event.target.value)}>
            <option value="">选择列</option>
            {columns.map((column) => <option key={columnKey(column)} value={columnKey(column)}>{column.name}</option>)}
          </select>
          <select value={filterOperator} onChange={(event) => setFilterOperator(event.target.value)}>
            {operators.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
          </select>
          <input placeholder="筛选值" value={filterValue} onChange={(event) => setFilterValue(event.target.value)} />
          <button className="qtButton qtPrimary" onClick={() => void loadRowsOnly()} type="button">应用</button>
          <button className="qtButton" onClick={() => { setFilterColumn(''); setFilterValue(''); void loadRowsOnly() }} type="button">清除</button>
        </section>
      )}

      <section className="qtGridShell">
        {loading ? (
          <div className="qtGridState">正在加载数据表...</div>
        ) : table ? (
          <div className="qtGridScroller">
            <table className="qtGrid">
              <thead>
                <tr>
                  <th className="qtSelectCol">
                    <input
                      checked={allSelected}
                      type="checkbox"
                      onChange={() => setSelectedRows(allSelected ? new Set() : new Set(displayRows.map((row) => row.id)))}
                    />
                  </th>
                  {columns.map((column) => {
                    const key = columnKey(column)
                    const pinned = table.metadata.pinnedColumns?.includes(key)
                    return (
                      <th className={pinned ? 'pinned' : ''} key={key} style={{ width: columnWidths[key] || 180, minWidth: columnWidths[key] || 180 }}>
                        <div className="qtColumnHeader">
                          <button className="qtColumnTitle" onClick={() => { setSortColumn(key); setSortDirection((value) => (value === 'asc' ? 'desc' : 'asc')) }} type="button">
                            <span>{column.name}</span>
                            {column.required ? <b className="qtColumnRequired" title="此列为必填项">*</b> : null}
                            <small className={`type-${column.type}`}>{columnTypeLabel(column.type)}</small>
                          </button>
                          <button
                            className="qtColumnMenuButton"
                            onClick={(event) => {
                              event.stopPropagation()
                              setColumnMenu((value) => (value === key ? null : key))
                            }}
                            title="列操作"
                            type="button"
                          >
                            <MoreHorizontal size={14} />
                          </button>
                          <span className="qtResizeHandle" onMouseDown={(event) => startResize(event, key)} />
                          {columnMenu === key && (
                            <div className="qtColumnMenu" onClick={(event) => event.stopPropagation()}>
                              <button onClick={() => openColumnEditor(column)} type="button"><Pencil size={14} /> 编辑列</button>
                              <button onClick={() => void handleTogglePin(column)} type="button">{pinned ? <PinOff size={14} /> : <Pin size={14} />} {pinned ? '取消固定' : '固定列'}</button>
                              <button onClick={() => openColumnComposer('text', columns.indexOf(column))} type="button">向左插入列</button>
                              <button onClick={() => openColumnComposer('text', columns.indexOf(column) + 1)} type="button">向右插入列</button>
                              <button onClick={() => void handleMoveColumn(column, -1)} type="button">左移</button>
                              <button onClick={() => void handleMoveColumn(column, 1)} type="button">右移</button>
                              <button className="danger" onClick={() => requestDeleteColumn(column)} type="button"><Trash2 size={14} /> 删除列</button>
                            </div>
                          )}
                        </div>
                      </th>
                    )
                  })}
                  <th className="qtInlineNewColumn">
                    <div className="qtInlineNewColumnWrap" onClick={(event) => event.stopPropagation()}>
                      <button onClick={() => toggleColumnTypePicker('inline', columns.length)} type="button"><Plus size={14} /> 新建列</button>
                      {newColumnPickerAnchor === 'inline' && (
                        <div className="qtColumnTypePicker qtInlineColumnTypePicker">
                          <p>选择新列类型</p>
                          <button onClick={() => openEnrichmentPicker()} type="button"><span><Sparkles size={14} /> 扩展能力</span><small>自动补全联系人和公司信息</small></button>
                          {columnTypes.map((item) => <button key={item.value} onClick={() => openColumnComposer(item.value)} type="button"><span>{item.label}</span><small>新建{item.label}列</small></button>)}
                        </div>
                      )}
                    </div>
                  </th>
                </tr>
              </thead>
              <tbody>
                {displayRows.map((row, rowIndex) => (
                  <tr className={selectedRows.has(row.id) ? 'selected' : ''} key={row.id}>
                    <td className="qtSelectCol qtRowSelector">
                      <button
                        aria-checked={selectedRows.has(row.id)}
                        aria-label={`选择第 ${rowIndex + 1} 行`}
                        onClick={() => toggleRow(row.id)}
                        role="checkbox"
                        type="button"
                      >
                        <span className="qtRowIndex">{rowIndex + 1}</span>
                        <span className="qtRowCheckBox" aria-hidden="true">{selectedRows.has(row.id) ? <Check size={13} /> : null}</span>
                      </button>
                    </td>
                    {columns.map((column) => {
                      const key = columnKey(column)
                      const editing = cellEditor?.row.id === row.id && columnKey(cellEditor.column) === key
                      return (
                        <td className={editing ? 'editing' : undefined} key={key} style={{ width: columnWidths[key] || 180, minWidth: columnWidths[key] || 180 }}>
                          {editing && table ? (
                            <InlineCellEditor
                              column={column}
                              row={row}
                              tableId={table.id}
                              onClose={() => setCellEditor(null)}
                              onSaved={handleSavedRow}
                            />
                          ) : (
                            <DisplayCell
                              column={column}
                              onOpenEditor={(targetRow, targetColumn) => void handleCellActivate(targetRow, targetColumn)}
                              row={row}
                            />
                          )}
                        </td>
                      )
                    })}
                  </tr>
                ))}
                <tr>
                  <td className="qtSelectCol" />
                  <td colSpan={Math.max(1, columns.length + 1)}>
                    <button className="qtAddRowButton" disabled={busy} onClick={() => void handleAddRow()} type="button">
                      <Plus size={15} /> 添加行
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
            {!displayRows.length && <div className="qtGridState floating">暂无匹配行。</div>}
          </div>
        ) : (
          <div className="qtGridState">数据表不存在或已被删除。</div>
        )}
      </section>

      {selectedRows.size > 0 && table && (
        <div className="qtActionBar">
          <span><CheckSquare size={15} /> 已选择 {selectedRows.size} 行</span>
          <button onClick={() => void handleDuplicateRows([...selectedRows])} type="button">复制</button>
          <button className="danger" onClick={() => requestDeleteRows([...selectedRows])} type="button">删除</button>
          <button onClick={() => setSelectedRows(new Set())} type="button">取消选择</button>
        </div>
      )}

      {editingColumn ? (
        <aside className="qtColumnConfigDrawer" aria-label="编辑列">
          <header>
            <strong>编辑列</strong>
            <button className="qtIconButton" onClick={() => setEditingColumn(null)} title="关闭" type="button"><X size={15} /></button>
          </header>
          <div className="qtColumnConfigFields">
            <label>
              <span>列名称</span>
              <input autoFocus value={columnEditorName} onChange={(event) => setColumnEditorName(event.target.value)} />
            </label>
            <label>
              <span>字段类型</span>
              <select value={columnEditorType} onChange={(event) => setColumnEditorType(event.target.value as TableColumnType)}>
                {columnTypes.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label className="qtColumnConfigSwitch">
              <span>
                必填
                <small>单元格不能为空</small>
              </span>
              <input checked={columnEditorRequired} type="checkbox" onChange={(event) => setColumnEditorRequired(event.target.checked)} />
            </label>
            <label className="qtColumnConfigSwitch">
              <span>
                唯一
                <small>不允许重复值</small>
              </span>
              <input checked={columnEditorUnique} type="checkbox" onChange={(event) => setColumnEditorUnique(event.target.checked)} />
            </label>
          </div>
          <footer>
            <button className="qtButton" onClick={() => setEditingColumn(null)} type="button">取消</button>
            <button className="qtButton qtPrimary" disabled={busy || !columnEditorName.trim()} onClick={() => void handleSaveColumnEditor()} type="button">{busy ? '保存中...' : '保存'}</button>
          </footer>
        </aside>
      ) : null}

      {activeRow && table && (
        <aside className="qtRowDrawer">
          <header>
            <strong>行详情</strong>
            <button
              className="qtIconButton"
              onClick={() => {
                setActiveRow(null)
                setRowDrawerError('')
              }}
              title="关闭"
              type="button"
            >
              <X size={15} />
            </button>
          </header>
          {rowDrawerError ? <div className="qtRowDrawerError" role="alert">{rowDrawerError}</div> : null}
          <div className="qtRowFields">
            {columns.map((column) => {
              const key = columnKey(column)
              const missingRequiredValue = !!column.required && isEmptyValue(activeRow.data[key])
              return (
                <label key={key}>
                  <span>
                    {column.name}
                    {column.required ? <b aria-label="必填">*</b> : null}
                  </span>
                  <textarea
                    aria-invalid={missingRequiredValue}
                    className={missingRequiredValue ? 'requiredMissing' : undefined}
                    placeholder={column.required ? '请输入必填内容' : undefined}
                    value={valueToText(activeRow.data[key])}
                    onChange={(event) => {
                      const value = parseValue(event.target.value, column.type)
                      setActiveRow({ ...activeRow, data: { ...activeRow.data, [key]: value } })
                      if (!isEmptyValue(value)) setRowDrawerError('')
                    }}
                    onBlur={() => void handleDrawerCellSave(column)}
                  />
                </label>
              )
            })}
          </div>
          <footer>
            <button className="qtButton" onClick={() => void handleDuplicateRows([activeRow.id])} type="button">复制行</button>
            <button className="qtButton danger" onClick={() => requestDeleteRows([activeRow.id], () => setActiveRow(null))} type="button">删除行</button>
          </footer>
        </aside>
      )}
      {enrichmentOpen ? (
        <aside className="qtEnrichmentDrawer" aria-label="扩展能力">
          <header>
            {selectedEnrichment ? (
              <button onClick={() => setSelectedEnrichment(null)} title="返回" type="button"><ArrowLeft size={17} /></button>
            ) : null}
            <strong>{selectedEnrichment ? selectedEnrichment.label : '扩展能力'}</strong>
            <button
              onClick={() => {
                setEnrichmentOpen(false)
                setSelectedEnrichment(null)
              }}
              title="关闭"
              type="button"
            >
              <X size={17} />
            </button>
          </header>
          {selectedEnrichment ? (
            <div className="qtEnrichmentConfig">
              <div className="qtEnrichmentHero">
                <span>{(() => { const Icon = selectedEnrichment.icon; return <Icon size={20} /> })()}</span>
                <div>
                  <strong>{selectedEnrichment.label}</strong>
                  <small>{selectedEnrichment.description}</small>
                </div>
              </div>
              <label>
                <span>输出列名</span>
                <input autoFocus value={enrichmentColumnName} onChange={(event) => setEnrichmentColumnName(event.target.value)} />
              </label>
              <label>
                <span>输出类型</span>
                <select value={enrichmentColumnType} onChange={(event) => setEnrichmentColumnType(event.target.value as TableColumnType)}>
                  {columnTypes.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
                </select>
              </label>
              <div className="qtEnrichmentFieldset">
                <strong>输入映射</strong>
                {selectedEnrichment.inputs.map((input) => (
                  <label key={input}>
                    <span>{input}</span>
                    <select
                      value={enrichmentInputs[input] || ''}
                      onChange={(event) => setEnrichmentInputs((current) => ({ ...current, [input]: event.target.value }))}
                    >
                      <option value="">不绑定</option>
                      {columns.map((column) => <option key={columnKey(column)} value={columnKey(column)}>{column.name}</option>)}
                    </select>
                  </label>
                ))}
              </div>
              <div className="qtEnrichmentResultFields">
                {selectedEnrichment.resultFields.map((field) => <span key={field}>{field}</span>)}
              </div>
              <footer>
                <button className="qtButton" onClick={() => setSelectedEnrichment(null)} type="button">取消</button>
                <button className="qtButton qtPrimary" disabled={busy || !enrichmentColumnName.trim()} onClick={() => void handleCreateEnrichmentColumn()} type="button">
                  {busy ? '创建中...' : '创建列'}
                </button>
              </footer>
            </div>
          ) : (
            <>
              <label className="qtEnrichmentSearch"><Search size={16} /><input autoFocus placeholder="搜索" value={enrichmentSearch} onChange={(event) => setEnrichmentSearch(event.target.value)} /></label>
              <div className="qtEnrichmentOptions">
                {enrichmentOptions.filter((item) => `${item.label}${item.description}`.toLowerCase().includes(enrichmentSearch.trim().toLowerCase())).map((item) => {
                  const Icon = item.icon
                  return <button key={item.id} onClick={() => chooseEnrichment(item)} type="button"><Icon size={18} /><span><strong>{item.label}</strong><small>{item.description}</small></span></button>
                })}
              </div>
            </>
          )}
        </aside>
      ) : null}
      {dialog ? (
        <div className="qtDialogOverlay" onMouseDown={() => !dialogBusy && setDialog(null)}>
          <section className="qtDialog" role={dialog.mode === 'confirm' ? 'alertdialog' : 'dialog'} aria-modal="true" onMouseDown={(event) => event.stopPropagation()}>
            <button className="qtDialogClose" disabled={dialogBusy} onClick={() => setDialog(null)} title="关闭" type="button"><X size={16} /></button>
            <div className={`qtDialogIcon ${dialog.mode === 'confirm' && dialog.danger ? 'danger' : dialog.mode}`}>
              {dialog.mode === 'confirm' && dialog.danger ? <Trash2 size={20} /> : dialog.mode === 'error' ? <AlertTriangle size={20} /> : <Pencil size={20} />}
            </div>
            <div className="qtDialogBody">
              <h2>{dialog.title}</h2>
              {dialog.mode === 'input' ? (
                <label>
                  <span>{dialog.label}</span>
                  <input autoFocus value={dialogValue} onChange={(event) => setDialogValue(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void confirmDialogAction() }} />
                </label>
              ) : (
                <p>{dialog.message}</p>
              )}
            </div>
            <footer>
              {dialog.mode === 'error' ? (
                <button className="qtButton qtPrimary" onClick={() => setDialog(null)} type="button">知道了</button>
              ) : (
                <>
                  <button className="qtButton" disabled={dialogBusy} onClick={() => setDialog(null)} type="button">取消</button>
                  <button className={`qtButton ${dialog.mode === 'confirm' && dialog.danger ? 'qtDangerButton' : 'qtPrimary'}`} disabled={dialogBusy || (dialog.mode === 'input' && !dialogValue.trim())} onClick={() => void confirmDialogAction()} type="button">
                    {dialogBusy ? '处理中...' : dialog.confirmLabel}
                  </button>
                </>
              )}
            </footer>
          </section>
        </div>
      ) : null}
    </main>
  )
}
