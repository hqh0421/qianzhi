import type { LucideIcon } from 'lucide-react'
import type { TableColumn, TableColumnType } from '@/lib/tables'

export const columnTypes: Array<{ value: TableColumnType; label: string }> = [
  { value: 'text', label: '文本' },
  { value: 'number', label: '数字' },
  { value: 'boolean', label: '布尔' },
  { value: 'date', label: '日期' },
  { value: 'json', label: 'JSON' },
]

export const operators = [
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

export type TableDialog =
  | { mode: 'error'; title: string; message: string }
  | { mode: 'confirm'; title: string; message: string; confirmLabel: string; danger?: boolean; onConfirm: () => Promise<void> }
  | { mode: 'input'; title: string; label: string; value: string; confirmLabel: string; onConfirm: (value: string) => Promise<void> }

export function columnKey(column: TableColumn) {
  return column.id || column.name
}

export function columnTypeLabel(type: TableColumnType) {
  return columnTypes.find((item) => item.value === type)?.label || type
}

export function valueToText(value: unknown) {
  if (value === null || value === undefined) return ''
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

export function isEmptyValue(value: unknown) {
  return value === null || value === undefined || (typeof value === 'string' && value.trim() === '')
}

export function parseValue(value: string, type: TableColumnType) {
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

export function parseCellInput(value: string, type: TableColumnType): { ok: true; nextValue: unknown } | { ok: false; error: string } {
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

export function valueToEditorText(value: unknown, type: TableColumnType) {
  if (value === null || value === undefined) return ''
  if (type === 'date') return String(value).slice(0, 10)
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  return String(value)
}

export function cellDisplayValue(column: TableColumn, value: unknown) {
  if (isEmptyValue(value)) return ''
  if (column.type === 'boolean') return value === true ? '是' : '否'
  if (column.type === 'date') return String(value).slice(0, 10)
  if (column.type === 'json') return typeof value === 'object' ? JSON.stringify(value) : String(value)
  return valueToText(value)
}

export function buildFilter(column: string, operator: string, value: string) {
  if (!column) return undefined
  if (operator === '$empty') return { [column]: { $empty: true } }
  if (operator === '$eq') return { [column]: value }
  return { [column]: { [operator]: value } }
}

export function blankRow(columns: TableColumn[]) {
  return Object.fromEntries(columns.map((column) => [columnKey(column), null]))
}

export function sortColumns(columns: TableColumn[], order?: string[], pinned?: string[]) {
  const byKey = new Map(columns.map((column) => [columnKey(column), column]))
  const ordered = [...(order || []), ...columns.map(columnKey)]
    .filter((key, index, array) => byKey.has(key) && array.indexOf(key) === index)
    .map((key) => byKey.get(key)!)
  const pinnedSet = new Set(pinned || [])
  return [...ordered.filter((column) => pinnedSet.has(columnKey(column))), ...ordered.filter((column) => !pinnedSet.has(columnKey(column)))]
}

export type EnrichmentOption = {
  id: string
  label: string
  description: string
  outputName: string
  outputType: TableColumnType
  inputs: string[]
  resultFields: string[]
  icon: LucideIcon
}
