'use client'

import { ChangeEvent, useEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import {
  AlertTriangle,
  ArrowLeft,
  ArrowDownAZ,
  ArrowUpAZ,
  ChevronDown,
  Download,
  FileUp,
  MoreHorizontal,
  Plus,
  RefreshCcw,
  Search,
  Table2,
  Trash2,
} from 'lucide-react'
import { useAuth } from '@/components/auth/auth-boundary'
import { formatDate } from '@/lib/datetime'
import {
  createTable,
  deleteTable,
  downloadTableCsv,
  importCsvTable,
  listTables,
  updateTable,
  type DataTable,
  type SortDirection,
} from '@/lib/tables'
import './page.css'

type RowSizeFilter = 'all' | 'empty' | 'small' | 'large'
type SortKey = 'updatedAt' | 'createdAt' | 'name' | 'rowCount'
type ScopeFilter = 'all' | 'team' | 'personal'

function compareText(left = '', right = '', direction: SortDirection) {
  const value = left.localeCompare(right, 'zh-Hans-CN')
  return direction === 'asc' ? value : -value
}

function initials(name: string) {
  return (name || '?').trim().slice(0, 2) || '?'
}

export default function TablesPage() {
  const router = useRouter()
  const { user } = useAuth()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [tables, setTables] = useState<DataTable[]>([])
  const [search, setSearch] = useState('')
  const [sortKey, setSortKey] = useState<SortKey>('updatedAt')
  const [sortDirection, setSortDirection] = useState<SortDirection>('desc')
  const [rowFilter, setRowFilter] = useState<RowSizeFilter>('all')
  const [scopeFilter, setScopeFilter] = useState<ScopeFilter>('all')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [menuTableId, setMenuTableId] = useState<string | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [newTableName, setNewTableName] = useState('')
  const [newTableDescription, setNewTableDescription] = useState('')
  const [newTableScope, setNewTableScope] = useState<'team' | 'personal'>('team')
  const [deleteTarget, setDeleteTarget] = useState<DataTable | null>(null)
  const [renameTarget, setRenameTarget] = useState<DataTable | null>(null)
  const [renameName, setRenameName] = useState('')
  const [errorDialog, setErrorDialog] = useState<{ title: string; message: string } | null>(null)

  function showError(error: unknown, fallback: string) {
    setErrorDialog({
      title: '操作失败',
      message: error instanceof Error ? error.message : fallback,
    })
  }

  async function loadTables(nextSearch = search) {
    setLoading(true)
    try {
      const result = await listTables(nextSearch)
      setTables(result.tables || [])
    } catch (error) {
      showError(error, '加载数据表失败')
      setTables([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void loadTables('')
  }, [])

  useEffect(() => {
    const timer = window.setTimeout(() => void loadTables(search), 250)
    return () => window.clearTimeout(timer)
  }, [search])

  const filteredTables = useMemo(() => {
    const byRows = tables.filter((table) => {
      if (scopeFilter !== 'all' && (table.resourceScope || 'team') !== scopeFilter) return false
      if (rowFilter === 'empty') return table.rowCount === 0
      if (rowFilter === 'small') return table.rowCount > 0 && table.rowCount <= 100
      if (rowFilter === 'large') return table.rowCount > 100
      return true
    })
    return [...byRows].sort((left, right) => {
      if (sortKey === 'name') return compareText(left.name, right.name, sortDirection)
      if (sortKey === 'rowCount') {
        const value = left.rowCount - right.rowCount
        return sortDirection === 'asc' ? value : -value
      }
      const leftDate = Date.parse((left[sortKey] as string | null | undefined) || '') || 0
      const rightDate = Date.parse((right[sortKey] as string | null | undefined) || '') || 0
      const value = leftDate - rightDate
      return sortDirection === 'asc' ? value : -value
    })
  }, [rowFilter, scopeFilter, sortDirection, sortKey, tables])

  async function handleCreateTable() {
    if (!newTableName.trim()) return
    setBusy(true)
    try {
      const table = await createTable({
        name: newTableName.trim(),
        description: newTableDescription.trim(),
        resourceScope: newTableScope,
        schema: {
          columns: [
            { name: '名称', type: 'text' },
            { name: '状态', type: 'text' },
          ],
        },
      })
      setCreateOpen(false)
      setNewTableName('')
      setNewTableDescription('')
      router.push(`/tables/${table.id}`)
    } catch (error) {
      showError(error, '创建数据表失败')
    } finally {
      setBusy(false)
    }
  }

  function openRenameTable(table: DataTable) {
    setMenuTableId(null)
    setRenameTarget(table)
    setRenameName(table.name)
  }

  async function handleRenameTable() {
    if (!renameTarget) return
    const nextName = renameName.trim()
    if (!nextName || nextName === renameTarget.name) {
      setRenameTarget(null)
      return
    }
    setBusy(true)
    try {
      const updated = await updateTable(renameTarget.id, { name: nextName })
      setTables((current) => current.map((item) => (item.id === updated.id ? updated : item)))
      setRenameTarget(null)
      setRenameName('')
    } catch (error) {
      showError(error, '重命名失败')
    } finally {
      setBusy(false)
    }
  }

  async function handleDeleteTable(table: DataTable) {
    setBusy(true)
    try {
      await deleteTable(table.id)
      setTables((current) => current.filter((item) => item.id !== table.id))
      setDeleteTarget(null)
    } catch (error) {
      showError(error, '删除失败')
    } finally {
      setBusy(false)
    }
  }

  async function handleCsvChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    if (!file) return
    setBusy(true)
    try {
      const table = await importCsvTable(file)
      router.push(`/tables/${table.id}`)
    } catch (error) {
      showError(error, 'CSV 导入失败')
    } finally {
      setBusy(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  function ownerName(table: DataTable) {
    if (!table.createdBy || table.createdBy === user?.id) return user?.name || '我'
    return table.createdBy
  }

  return (
    <main className="tablesResourcePage" onClick={() => setMenuTableId(null)}>
      <div className="tablesTopBreadcrumb">
        <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
        <span>/</span>
        <span className="current">数据表</span>
      </div>

      <section className="tablesResourceHeader">
        <div className="tablesResourceTitle">
          <span className="tablesResourceIcon"><Table2 size={20} /></span>
          <div>
          <h1>数据表</h1>
          <p>管理工作区数据表、CSV 导入和工作流可读写的数据记录。</p>
          </div>
        </div>
        <div className="tablesHeaderActions">
          <input ref={fileInputRef} type="file" accept=".csv,text/csv" hidden onChange={handleCsvChange} />
          <button className="tablesButton" disabled={busy} onClick={() => fileInputRef.current?.click()} type="button">
            <FileUp size={15} /> 导入 CSV
          </button>
          <button className="tablesButton tablesButtonPrimary" disabled={busy} onClick={() => setCreateOpen(true)} type="button">
            <Plus size={15} /> 新建数据表
          </button>
        </div>
      </section>

      <section className="tablesOptionsBar">
        <label className="tablesSearchBox">
          <Search size={16} />
          <input placeholder="搜索数据表..." value={search} onChange={(event) => setSearch(event.target.value)} />
        </label>
        <select value={rowFilter} onChange={(event) => setRowFilter(event.target.value as RowSizeFilter)}>
          <option value="all">全部行数</option>
          <option value="empty">空表</option>
          <option value="small">1-100 行</option>
          <option value="large">100 行以上</option>
        </select>
        <select value={scopeFilter} onChange={(event) => setScopeFilter(event.target.value as ScopeFilter)}>
          <option value="all">全部归属</option>
          <option value="team">团队共享</option>
          <option value="personal">个人</option>
        </select>
        <select value={sortKey} onChange={(event) => setSortKey(event.target.value as SortKey)}>
          <option value="updatedAt">最近更新</option>
          <option value="createdAt">创建时间</option>
          <option value="name">名称</option>
          <option value="rowCount">行数</option>
        </select>
        <button
          className="tablesButton tablesDirectionButton"
          onClick={() => setSortDirection((value) => (value === 'asc' ? 'desc' : 'asc'))}
          type="button"
        >
          {sortDirection === 'asc' ? <ArrowUpAZ size={15} /> : <ArrowDownAZ size={15} />}
          <span>{sortDirection === 'asc' ? '升序' : '降序'}</span>
        </button>
        <button className="tablesIconButton" onClick={() => void loadTables()} title="刷新" type="button">
          <RefreshCcw size={15} />
        </button>
      </section>

      <section className="tablesListCard">
        <div className="tablesListHead">
          <span>名称</span>
          <span>列数</span>
          <span>行数</span>
          <span>创建时间</span>
          <span>创建者</span>
          <span>归属</span>
          <span>最近更新</span>
          <span />
        </div>

        {loading ? (
          <div className="tablesListState">正在加载数据表...</div>
        ) : filteredTables.length ? (
          filteredTables.map((table) => (
            <div
              className="tablesListRow"
              key={table.id}
              onDoubleClick={() => router.push(`/tables/${table.id}`)}
              role="button"
              tabIndex={0}
            >
              <button className="tablesNameCell" onClick={() => router.push(`/tables/${table.id}`)} type="button">
                <Table2 size={16} />
                <span>{table.name}</span>
              </button>
              <span>{table.schema.columns.length}</span>
              <span>{table.rowCount}</span>
              <span>{formatDate(table.createdAt || '') || '-'}</span>
              <span className="tablesOwnerCell">
                <span className={`tablesOwnerAvatar ${user?.avatar && (!table.createdBy || table.createdBy === user.id) ? 'hasAvatar' : ''}`}>
                  {user?.avatar && (!table.createdBy || table.createdBy === user.id)
                    ? <img src={user.avatar} alt={`${user.name} 的头像`} />
                    : initials(ownerName(table))}
                </span>
                <span>{ownerName(table)}</span>
              </span>
              <span className={`tablesScopeBadge ${table.resourceScope === 'personal' ? 'personal' : 'team'}`}>
                {table.resourceScope === 'personal' ? '个人' : '团队共享'}
              </span>
              <span>{formatDate(table.updatedAt || '') || '-'}</span>
              <div className="tablesRowActions">
                <button
                  className="tablesIconButton"
                  onClick={(event) => {
                    event.stopPropagation()
                    setMenuTableId((value) => (value === table.id ? null : table.id))
                  }}
                  title="更多操作"
                  type="button"
                >
                  <MoreHorizontal size={16} />
                </button>
                {menuTableId === table.id && (
                  <div className="tablesMenu" onClick={(event) => event.stopPropagation()}>
                    <button onClick={() => router.push(`/tables/${table.id}`)} type="button">打开</button>
                    <button onClick={() => openRenameTable(table)} type="button">重命名</button>
                    <button onClick={() => void downloadTableCsv(table.id, table.name)} type="button">
                      <Download size={14} /> 导出 CSV
                    </button>
                    <button className="danger" onClick={() => setDeleteTarget(table)} type="button">
                      <Trash2 size={14} /> 删除
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))
        ) : (
          <div className="tablesListState">
            <Table2 size={30} />
            <strong>暂无数据表</strong>
            <span>新建一张表，或从 CSV 导入。</span>
            <button className="tablesButton tablesButtonPrimary" onClick={() => setCreateOpen(true)} type="button">
              <Plus size={15} /> 新建数据表
            </button>
          </div>
        )}
      </section>
      <div className="tablesFooterCount">
        <span>{filteredTables.length} 张数据表</span>
        <ChevronDown size={14} />
      </div>
      {createOpen && (
        <div className="tablesModalBackdrop" role="presentation" onMouseDown={() => !busy && setCreateOpen(false)}>
          <section className="tablesCreateDialog" role="dialog" aria-modal="true" aria-labelledby="create-table-title" onMouseDown={(event) => event.stopPropagation()}>
            <div className="tablesDialogHeader">
              <div><h2 id="create-table-title">新建数据表</h2><p>创建后可在表格中继续添加列和记录。</p></div>
              <button className="tablesIconButton" aria-label="关闭" disabled={busy} onClick={() => setCreateOpen(false)} type="button">×</button>
            </div>
            <label className="tablesField"><span>名称</span><input autoFocus maxLength={120} placeholder="例如：客户线索" value={newTableName} onChange={(event) => setNewTableName(event.target.value)} /></label>
            <label className="tablesField"><span>说明</span><textarea maxLength={500} placeholder="可选，说明这张表记录的内容" value={newTableDescription} onChange={(event) => setNewTableDescription(event.target.value)} /></label>
            <fieldset className="tablesScopeField"><legend>资源归属</legend><label><input checked={newTableScope === 'team'} name="tableScope" type="radio" onChange={() => setNewTableScope('team')} />工作区团队共享</label><label><input checked={newTableScope === 'personal'} name="tableScope" type="radio" onChange={() => setNewTableScope('personal')} />仅当前个人</label></fieldset>
            <div className="tablesDialogActions"><button className="tablesButton" disabled={busy} onClick={() => setCreateOpen(false)} type="button">取消</button><button className="tablesButton tablesButtonPrimary" disabled={busy || !newTableName.trim()} onClick={handleCreateTable} type="button">{busy ? '创建中...' : '创建数据表'}</button></div>
          </section>
        </div>
      )}
      {renameTarget && (
        <div className="tablesModalBackdrop" role="presentation" onMouseDown={() => !busy && setRenameTarget(null)}>
          <section className="tablesCreateDialog" role="dialog" aria-modal="true" aria-labelledby="rename-table-title" onMouseDown={(event) => event.stopPropagation()}>
            <div className="tablesDialogHeader">
              <div><h2 id="rename-table-title">重命名数据表</h2><p>修改后会同步更新列表和数据表页面名称。</p></div>
              <button className="tablesIconButton" aria-label="关闭" disabled={busy} onClick={() => setRenameTarget(null)} type="button">×</button>
            </div>
            <label className="tablesField">
              <span>名称</span>
              <input
                autoFocus
                maxLength={120}
                value={renameName}
                onChange={(event) => setRenameName(event.target.value)}
                onKeyDown={(event) => { if (event.key === 'Enter') void handleRenameTable() }}
              />
            </label>
            <div className="tablesDialogActions">
              <button className="tablesButton" disabled={busy} onClick={() => setRenameTarget(null)} type="button">取消</button>
              <button className="tablesButton tablesButtonPrimary" disabled={busy || !renameName.trim()} onClick={() => void handleRenameTable()} type="button">{busy ? '保存中...' : '保存'}</button>
            </div>
          </section>
        </div>
      )}
      {deleteTarget && (
        <div className="tablesModalBackdrop" role="presentation" onMouseDown={() => !busy && setDeleteTarget(null)}>
          <section className="tablesConfirmDialog" role="alertdialog" aria-modal="true" onMouseDown={(event) => event.stopPropagation()}>
            <div className="tablesConfirmIcon"><Trash2 size={19} /></div>
            <div><h2>删除数据表？</h2><p>“{deleteTarget.name}”及其中的全部记录将被永久删除，无法恢复。</p></div>
            <div className="tablesDialogActions"><button className="tablesButton" disabled={busy} onClick={() => setDeleteTarget(null)} type="button">取消</button><button className="tablesButton tablesDangerButton" disabled={busy} onClick={() => void handleDeleteTable(deleteTarget)} type="button">{busy ? '删除中...' : '删除'}</button></div>
          </section>
        </div>
      )}
      {errorDialog && (
        <div className="tablesModalBackdrop" role="presentation" onMouseDown={() => setErrorDialog(null)}>
          <section className="tablesConfirmDialog tablesErrorDialog" role="alertdialog" aria-modal="true" onMouseDown={(event) => event.stopPropagation()}>
            <div className="tablesConfirmIcon"><AlertTriangle size={19} /></div>
            <div><h2>{errorDialog.title}</h2><p>{errorDialog.message}</p></div>
            <div className="tablesDialogActions"><button className="tablesButton tablesButtonPrimary" onClick={() => setErrorDialog(null)} type="button">知道了</button></div>
          </section>
        </div>
      )}
    </main>
  )
}
