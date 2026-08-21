import type { Dispatch, MouseEvent as ReactMouseEvent, SetStateAction } from 'react'
import { Check, CheckSquare, MoreHorizontal, Pencil, Pin, PinOff, Plus, Sparkles, Trash2 } from 'lucide-react'
import type { DataTable, DataTableRow, SortDirection, TableColumn, TableColumnType } from '@/features/tables/api/table-detail'
import { DisplayCell, InlineCellEditor } from '@/features/tables/components/table-detail-cells'
import { columnKey, columnTypeLabel, columnTypes } from '@/features/tables/model/table-detail'

type CellEditorTarget = { row: DataTableRow; column: TableColumn } | null

export function TableDetailGrid({
  allSelected,
  busy,
  cellEditor,
  columnMenu,
  columns,
  columnWidths,
  displayRows,
  handleAddRow,
  handleCellActivate,
  handleDuplicateRows,
  handleMoveColumn,
  handleSavedRow,
  handleTogglePin,
  loading,
  newColumnPickerAnchor,
  openColumnComposer,
  openColumnEditor,
  openEnrichmentPicker,
  requestDeleteColumn,
  requestDeleteRows,
  selectedRows,
  setCellEditor,
  setColumnMenu,
  setSelectedRows,
  setSortColumn,
  setSortDirection,
  startResize,
  table,
  toggleColumnTypePicker,
  toggleRow,
}: {
  allSelected: boolean
  busy: boolean
  cellEditor: CellEditorTarget
  columnMenu: string | null
  columns: TableColumn[]
  columnWidths: Record<string, number>
  displayRows: DataTableRow[]
  handleAddRow: (position?: number) => Promise<void>
  handleCellActivate: (row: DataTableRow, column: TableColumn) => Promise<void>
  handleDuplicateRows: (ids: string[]) => Promise<void>
  handleMoveColumn: (column: TableColumn, direction: -1 | 1) => Promise<void>
  handleSavedRow: (row: DataTableRow) => void
  handleTogglePin: (column: TableColumn) => Promise<void>
  loading: boolean
  newColumnPickerAnchor: 'header' | 'inline' | null
  openColumnComposer: (type?: TableColumnType, position?: number) => void
  openColumnEditor: (column: TableColumn) => void
  openEnrichmentPicker: (position?: number) => void
  requestDeleteColumn: (column: TableColumn) => void
  requestDeleteRows: (ids: string[], afterDelete?: () => void) => void
  selectedRows: Set<string>
  setCellEditor: Dispatch<SetStateAction<CellEditorTarget>>
  setColumnMenu: Dispatch<SetStateAction<string | null>>
  setSelectedRows: Dispatch<SetStateAction<Set<string>>>
  setSortColumn: Dispatch<SetStateAction<string>>
  setSortDirection: Dispatch<SetStateAction<SortDirection>>
  startResize: (event: ReactMouseEvent, key: string) => void
  table: DataTable | null
  toggleColumnTypePicker: (anchor: 'header' | 'inline', position?: number) => void
  toggleRow: (rowId: string) => void
}) {
  return (
    <>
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
    </>
  )
}
