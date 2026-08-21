import type { Dispatch, SetStateAction } from 'react'
import {
  ArrowLeft,
  Building2,
  Globe2,
  Mail,
  Phone,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react'
import type { TableColumn, TableColumnType } from '@/features/tables/api/table-detail'
import { columnKey, columnTypes, type EnrichmentOption } from '@/features/tables/model/table-detail'

export const enrichmentOptions: EnrichmentOption[] = [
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

export function TableEnrichmentDrawer({
  busy,
  chooseEnrichment,
  columns,
  enrichmentColumnName,
  enrichmentColumnType,
  enrichmentInputs,
  enrichmentSearch,
  handleCreateEnrichmentColumn,
  selectedEnrichment,
  setEnrichmentColumnName,
  setEnrichmentColumnType,
  setEnrichmentInputs,
  setEnrichmentOpen,
  setEnrichmentSearch,
  setSelectedEnrichment,
}: {
  busy: boolean
  chooseEnrichment: (option: EnrichmentOption) => void
  columns: TableColumn[]
  enrichmentColumnName: string
  enrichmentColumnType: TableColumnType
  enrichmentInputs: Record<string, string>
  enrichmentSearch: string
  handleCreateEnrichmentColumn: () => void
  selectedEnrichment: EnrichmentOption | null
  setEnrichmentColumnName: Dispatch<SetStateAction<string>>
  setEnrichmentColumnType: Dispatch<SetStateAction<TableColumnType>>
  setEnrichmentInputs: Dispatch<SetStateAction<Record<string, string>>>
  setEnrichmentOpen: Dispatch<SetStateAction<boolean>>
  setEnrichmentSearch: Dispatch<SetStateAction<string>>
  setSelectedEnrichment: Dispatch<SetStateAction<EnrichmentOption | null>>
}) {
  return (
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
  )
}
