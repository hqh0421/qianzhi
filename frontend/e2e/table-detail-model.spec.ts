import { expect, test } from '@playwright/test'
import {
  blankRow,
  buildFilter,
  cellDisplayValue,
  columnKey,
  columnTypeLabel,
  isEmptyValue,
  parseCellInput,
  parseValue,
  sortColumns,
  valueToEditorText,
  valueToText,
} from '../features/tables/model/table-detail'

const columns = [
  { id: 'name', name: '名称', type: 'text' as const, required: true },
  { id: 'score', name: '分数', type: 'number' as const },
  { id: 'active', name: '启用', type: 'boolean' as const },
]

test.describe('FR-070-07 table detail model', () => {
  test('keeps column identity, labels, ordering, and blank row values', () => {
    expect(columnKey(columns[0])).toBe('name')
    expect(columnTypeLabel('boolean')).toBe('布尔')
    expect(blankRow(columns)).toEqual({ name: null, score: null, active: null })
    expect(sortColumns(columns, ['active', 'name'], ['name']).map(columnKey)).toEqual(['name', 'active', 'score'])
  })

  test('keeps text, editor, empty, and display conversions', () => {
    expect(valueToText({ a: 1 })).toBe('{"a":1}')
    expect(valueToEditorText({ a: 1 }, 'json')).toBe('{\n  "a": 1\n}')
    expect(isEmptyValue('  ')).toBe(true)
    expect(cellDisplayValue(columns[2], true)).toBe('是')
    expect(cellDisplayValue({ id: 'day', name: '日期', type: 'date' }, '2026-08-21T12:00:00Z')).toBe('2026-08-21')
  })

  test('keeps permissive drawer parsing and strict inline parsing', () => {
    expect(parseValue('yes', 'boolean')).toBe(true)
    expect(parseValue('{bad', 'json')).toBe('{bad')
    expect(parseCellInput('12.5', 'number')).toEqual({ ok: true, nextValue: 12.5 })
    expect(parseCellInput('bad', 'number')).toEqual({ ok: false, error: '请输入有效数字' })
    expect(parseCellInput('{bad', 'json')).toEqual({ ok: false, error: 'JSON 格式无效' })
  })

  test('keeps filter operator payload shapes', () => {
    expect(buildFilter('', '$contains', 'a')).toBeUndefined()
    expect(buildFilter('name', '$eq', '千智')).toEqual({ name: '千智' })
    expect(buildFilter('name', '$contains', '智')).toEqual({ name: { $contains: '智' } })
    expect(buildFilter('name', '$empty', '')).toEqual({ name: { $empty: true } })
  })
})
