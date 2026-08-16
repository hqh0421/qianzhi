import { ArrowDownUp, ChevronRight, Files, Search } from 'lucide-react'
import {
  typeFilters,
  type FileScopeFilter,
  type SortField,
  type SortOrder,
} from '@/features/files/model/files'

type Props = {
  currentFolderId: string | null
  currentFolderName: string
  folderStack: Array<{ id: string | null; name: string }>
  onBreadcrumbClick: (index: number) => void
  onScopeFilterChange: (value: FileScopeFilter) => void
  onSearchChange: (value: string) => void
  onSortFieldChange: (value: SortField) => void
  onToggleSortOrder: () => void
  onTypeFilterChange: (value: string) => void
  scopeFilter: FileScopeFilter
  search: string
  sortField: SortField
  sortOrder: SortOrder
  typeFilter: string
}

export function FilesOptions({
  currentFolderId,
  currentFolderName,
  folderStack,
  onBreadcrumbClick,
  onScopeFilterChange,
  onSearchChange,
  onSortFieldChange,
  onToggleSortOrder,
  onTypeFilterChange,
  scopeFilter,
  search,
  sortField,
  sortOrder,
  typeFilter,
}: Props) {
  return (
    <div className="filesOptions">
      <div className="filesBreadcrumb">
        <button className={!currentFolderId ? 'filesBreadcrumbCurrent' : 'filesBreadcrumbItem'} onClick={() => onBreadcrumbClick(-1)} type="button">
          <Files size={14} />
          全部文件
        </button>
        {folderStack.filter((item) => item.id).map((item, index) => (
          <span key={item.id} className="filesBreadcrumbSegment">
            <ChevronRight size={12} className="filesBreadcrumbSep" />
            <button className="filesBreadcrumbItem" onClick={() => onBreadcrumbClick(index)} type="button">{item.name}</button>
          </span>
        ))}
        {currentFolderId ? (
          <span className="filesBreadcrumbSegment">
            <ChevronRight size={12} className="filesBreadcrumbSep" />
            <span className="filesBreadcrumbCurrent">{currentFolderName}</span>
          </span>
        ) : null}
      </div>

      <div className="filesControls">
        <label className="filesSearch">
          <Search className="filesSearchIcon" size={14} />
          <input type="text" placeholder="搜索文件..." value={search} onChange={(event) => onSearchChange(event.target.value)} />
        </label>
        <select value={typeFilter} onChange={(event) => onTypeFilterChange(event.target.value)}>
          {typeFilters.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select>
        <select value={scopeFilter} onChange={(event) => onScopeFilterChange(event.target.value as FileScopeFilter)}><option value="all">全部归属</option><option value="team">团队共享</option><option value="personal">个人</option></select>
        <select value={sortField} onChange={(event) => onSortFieldChange(event.target.value as SortField)}>
          <option value="created_at">创建时间</option>
          <option value="updated_at">更新时间</option>
          <option value="name">名称</option>
          <option value="size">大小</option>
          <option value="type">类型</option>
        </select>
        <button className="filesSortButton" onClick={onToggleSortOrder} title="切换排序方向" type="button">
          <ArrowDownUp size={14} />
          {sortOrder === 'asc' ? '升序' : '降序'}
        </button>
      </div>
    </div>
  )
}
