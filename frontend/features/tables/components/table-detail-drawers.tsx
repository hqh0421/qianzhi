import type { Dispatch, SetStateAction } from 'react'
import { X } from 'lucide-react'
import type { DataTableRow, TableColumn, TableColumnType } from '@/features/tables/api/table-detail'
import {
  columnKey,
  columnTypes,
  isEmptyValue,
  parseValue,
  valueToText,
} from '@/features/tables/model/table-detail'

/* -------------------------------------------------------------------------- */
/*  Column Config Drawer                                                      */
/* -------------------------------------------------------------------------- */

export function TableColumnConfigDrawer({
  busy,
  columnEditorName,
  columnEditorRequired,
  columnEditorType,
  columnEditorUnique,
  handleSaveColumnEditor,
  setColumnEditorName,
  setColumnEditorRequired,
  setColumnEditorType,
  setColumnEditorUnique,
  setEditingColumn,
}: {
  busy: boolean
  columnEditorName: string
  columnEditorRequired: boolean
  columnEditorType: TableColumnType
  columnEditorUnique: boolean
  handleSaveColumnEditor: () => void
  setColumnEditorName: Dispatch<SetStateAction<string>>
  setColumnEditorRequired: Dispatch<SetStateAction<boolean>>
  setColumnEditorType: Dispatch<SetStateAction<TableColumnType>>
  setColumnEditorUnique: Dispatch<SetStateAction<boolean>>
  setEditingColumn: Dispatch<SetStateAction<TableColumn | null>>
}) {
  return (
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
  )
}

/* -------------------------------------------------------------------------- */
/*  Row Drawer                                                                */
/* -------------------------------------------------------------------------- */

export function TableRowDrawer({
  activeRow,
  columns,
  handleDrawerCellSave,
  handleDuplicateRows,
  requestDeleteRows,
  rowDrawerError,
  setActiveRow,
  setRowDrawerError,
}: {
  activeRow: DataTableRow
  columns: TableColumn[]
  handleDrawerCellSave: (column: TableColumn) => void
  handleDuplicateRows: (ids: string[]) => void
  requestDeleteRows: (ids: string[], afterDelete?: () => void) => void
  rowDrawerError: string
  setActiveRow: Dispatch<SetStateAction<DataTableRow | null>>
  setRowDrawerError: Dispatch<SetStateAction<string>>
}) {
  return (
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
  )
}
