import type { ChangeEvent, Dispatch, MutableRefObject, SetStateAction } from 'react'
import Link from 'next/link'
import { ArrowLeft, Download, FileUp, Plus, Sparkles, X } from 'lucide-react'
import type { DataTable, TableColumnType } from '@/features/tables/api/table-detail'
import { columnTypes } from '@/features/tables/model/table-detail'

export function TableDetailHeader({
  busy,
  columnCount,
  fileInputRef,
  handleAddColumn,
  handleCsvChange,
  newColumnName,
  newColumnOpen,
  newColumnPickerAnchor,
  newColumnRequired,
  newColumnType,
  newColumnUnique,
  onExportCsv,
  openColumnComposer,
  openEnrichmentPicker,
  setNewColumnName,
  setNewColumnOpen,
  setNewColumnPosition,
  setNewColumnRequired,
  setNewColumnType,
  setNewColumnUnique,
  table,
  toggleColumnTypePicker,
}: {
  busy: boolean
  columnCount: number
  fileInputRef: MutableRefObject<HTMLInputElement | null>
  handleAddColumn: () => Promise<void>
  handleCsvChange: (event: ChangeEvent<HTMLInputElement>) => Promise<void>
  newColumnName: string
  newColumnOpen: boolean
  newColumnPickerAnchor: 'header' | 'inline' | null
  newColumnRequired: boolean
  newColumnType: TableColumnType
  newColumnUnique: boolean
  onExportCsv: () => void
  openColumnComposer: (type?: TableColumnType, position?: number) => void
  openEnrichmentPicker: (position?: number) => void
  setNewColumnName: Dispatch<SetStateAction<string>>
  setNewColumnOpen: Dispatch<SetStateAction<boolean>>
  setNewColumnPosition: Dispatch<SetStateAction<number | undefined>>
  setNewColumnRequired: Dispatch<SetStateAction<boolean>>
  setNewColumnType: Dispatch<SetStateAction<TableColumnType>>
  setNewColumnUnique: Dispatch<SetStateAction<boolean>>
  table: DataTable | null
  toggleColumnTypePicker: (anchor: 'header' | 'inline', position?: number) => void
}) {
  return (
    <header className="qtHeader">
      <div className="qtBreadcrumbs">
        <Link className="qtBackIconLink" href="/tables" aria-label="返回" title="返回"><ArrowLeft size={17} /></Link>
      </div>
      <div className="qtHeaderActions">
        <input ref={fileInputRef} type="file" accept=".csv,text/csv" hidden onChange={handleCsvChange} />
        <button className="qtButton" disabled={busy || !table} onClick={() => fileInputRef.current?.click()} type="button">
          <FileUp size={15} /> 导入 CSV
        </button>
        <button className="qtButton" disabled={!table} onClick={onExportCsv} type="button">
          <Download size={15} /> 导出 CSV
        </button>
        <div className="qtNewColumnMenuWrap" onClick={(event) => event.stopPropagation()}>
          <button className="qtButton qtPrimary" disabled={busy || !table} onClick={() => toggleColumnTypePicker('header', columnCount)} type="button">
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
  )
}
