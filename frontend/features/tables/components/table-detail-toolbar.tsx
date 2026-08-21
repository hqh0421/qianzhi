import type { Dispatch, SetStateAction } from 'react'
import { ArrowDownAZ, ArrowUpAZ, Columns3, Filter, RefreshCcw, Search, X } from 'lucide-react'
import type { SortDirection, TableColumn } from '@/features/tables/api/table-detail'
import { columnKey, operators } from '@/features/tables/model/table-detail'

export function TableDetailToolbar({
  columns,
  filterColumn,
  filterOpen,
  filterOperator,
  filterValue,
  findOpen,
  findText,
  loadEverything,
  loadRowsOnly,
  setFilterColumn,
  setFilterOpen,
  setFilterOperator,
  setFilterValue,
  setFindOpen,
  setFindText,
  setSortColumn,
  setSortDirection,
  sortColumn,
  sortDirection,
}: {
  columns: TableColumn[]
  filterColumn: string
  filterOpen: boolean
  filterOperator: string
  filterValue: string
  findOpen: boolean
  findText: string
  loadEverything: () => Promise<void>
  loadRowsOnly: () => Promise<void>
  setFilterColumn: Dispatch<SetStateAction<string>>
  setFilterOpen: Dispatch<SetStateAction<boolean>>
  setFilterOperator: Dispatch<SetStateAction<string>>
  setFilterValue: Dispatch<SetStateAction<string>>
  setFindOpen: Dispatch<SetStateAction<boolean>>
  setFindText: Dispatch<SetStateAction<string>>
  setSortColumn: Dispatch<SetStateAction<string>>
  setSortDirection: Dispatch<SetStateAction<SortDirection>>
  sortColumn: string
  sortDirection: SortDirection
}) {
  return (
    <>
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
    </>
  )
}
