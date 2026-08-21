import Link from 'next/link'
import { Eye, FileDown, FileText, Plus, Search, Trash2 } from 'lucide-react'
import type { ChangeEvent, ReactNode } from 'react'
import { formatDateTime } from '@/lib/datetime'
import type { KnowledgeBase, KnowledgeDocument } from '@/features/knowledge/model/knowledge-detail'

interface KnowledgeDocumentsViewProps {
  knowledgeBaseId: string
  knowledgeBase: KnowledgeBase
  search: string
  onSearchChange: (value: string) => void
  onUpload: (event: ChangeEvent<HTMLInputElement>) => void
  onOpenManual: () => void
  loading: boolean
  documents: KnowledgeDocument[]
  renderStatus: (status: string) => ReactNode
  onViewSegments: (document: KnowledgeDocument) => void
  onDownload: (document: KnowledgeDocument) => void
  onDelete: (documentId: string) => void
  total: number
  page: number
  onPreviousPage: () => void
  onNextPage: () => void
}

export function KnowledgeDocumentsView({
  knowledgeBaseId,
  knowledgeBase,
  search,
  onSearchChange,
  onUpload,
  onOpenManual,
  loading,
  documents,
  renderStatus,
  onViewSegments,
  onDownload,
  onDelete,
  total,
  page,
  onPreviousPage,
  onNextPage,
}: KnowledgeDocumentsViewProps) {
  return (
    <div className="kdDocPage">
      <div className="kdDocToolbar">
        <div className="kdDocSearch">
          <Search size={14} />
          <input
            placeholder="搜索文档名称..."
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
          />
        </div>
        <div className="kdDocActions">
          <label className="kdBtn kdBtnOutline" style={{ cursor: 'pointer' }}>
            <Plus size={14} /> 添加文件
            <input
              type="file"
              accept=".txt,.md,.pdf,.docx,.xlsx,.html,.csv"
              onChange={onUpload}
              style={{ display: 'none' }}
              multiple
            />
          </label>
          <button className="kdBtn kdBtnOutline" onClick={onOpenManual}>
            <Plus size={14} /> 添加文本
          </button>
        </div>
      </div>

      <div className="kdDocTable">
        <div className="kdDocTableHeader">
          <div className="kdDocCol" style={{ width: 40 }}></div>
          <div className="kdDocCol" style={{ flex: 1 }}>名称</div>
          <div className="kdDocCol" style={{ width: 80 }}>分段模式</div>
          <div className="kdDocCol" style={{ width: 80 }}>字符数</div>
          <div className="kdDocCol" style={{ width: 80 }}>命中次数</div>
          <div className="kdDocCol" style={{ width: 160 }}>上传时间</div>
          <div className="kdDocCol" style={{ width: 80 }}>状态</div>
          <div className="kdDocCol" style={{ width: 100 }}>操作</div>
        </div>

        {loading ? (
          <div className="kdLoader" style={{ minHeight: 200 }}><div className="kbSpinner" /></div>
        ) : documents.length === 0 ? (
          <div className="kdEmpty">
            <FileText size={48} style={{ color: '#d1d5db' }} />
            <p style={{ color: '#9ca3af', marginTop: 12 }}>
              {search ? '未找到匹配的文档' : '暂无文档'}
            </p>
            <p style={{ color: '#d1d5db', fontSize: 12, marginTop: 4 }}>
              {search ? '尝试其他搜索词' : '点击顶部「添加文件」或工具栏「添加文本」开始'}
            </p>
          </div>
        ) : (
          documents.map((document) => (
            <div key={document.id} className="kdDocTableRow">
              <div className="kdDocCol" style={{ width: 40 }}>
                <input type="checkbox" className="kdCheckbox" />
              </div>
              <div className="kdDocCol" style={{ flex: 1 }}>
                <Link href={`/knowledge/${knowledgeBaseId}/documents/${document.id}`} className="kdDocFileName">
                  <FileText size={14} style={{ color: '#6366f1', flexShrink: 0 }} />
                  <span className="kdDocName">{document.name}</span>
                </Link>
              </div>
              <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>
                {knowledgeBase.retrieval_config?.processing_rule?.mode === 'custom' ? '自定义' : '通用'}
              </div>
              <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>{document.word_count}</div>
              <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>{document.hit_count || 0}</div>
              <div className="kdDocCol" style={{ width: 160, fontSize: 12, color: '#6b7280' }}>{formatDateTime(document.created_at)}</div>
              <div className="kdDocCol" style={{ width: 80 }}>{renderStatus(document.status)}</div>
              <div className="kdDocCol" style={{ width: 100 }}>
                <div className="kdDocRowActions">
                  <button className="kdRowAction" onClick={() => onViewSegments(document)} title="查看片段"><Eye size={14} /></button>
                  {document.source_type === 'upload' && document.path && (
                    <button className="kdRowAction" onClick={() => onDownload(document)} title="预览/下载"><FileDown size={14} /></button>
                  )}
                  <button className="kdRowAction" onClick={() => onDelete(document.id)} title="删除"><Trash2 size={14} /></button>
                </div>
              </div>
            </div>
          ))
        )}
      </div>

      {total > 20 && (
        <div className="kdPagination">
          <button className="kdBtn kdBtnOutline" disabled={page <= 1} onClick={onPreviousPage}>上一页</button>
          <span>{page} / {Math.ceil(total / 20)}</span>
          <button className="kdBtn kdBtnOutline" disabled={page * 20 >= total} onClick={onNextPage}>下一页</button>
        </div>
      )}
    </div>
  )
}
