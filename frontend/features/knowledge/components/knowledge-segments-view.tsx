import { CheckCircle2, Copy, Edit3, Eye, Loader2, Save, X, XCircle } from 'lucide-react'
import { getContentTypeConfig } from '@/features/knowledge/model/knowledge-detail'
import type { KnowledgeDocument, KnowledgeSegment } from '@/features/knowledge/model/knowledge-detail'

interface KnowledgeSegmentsPanelProps {
  document: KnowledgeDocument
  segments: KnowledgeSegment[]
  loading: boolean
  onClose: () => void
  onEdit: (segment: KnowledgeSegment) => void
  onToggle: (segment: KnowledgeSegment) => void
  onCopy: (content: string) => void
}

export function KnowledgeSegmentsPanel({ document, segments, loading, onClose, onEdit, onToggle, onCopy }: KnowledgeSegmentsPanelProps) {
  return (
    <div className="kdRightPanel">
      <div className="kdRightPanelHeader">
        <span className="kdRightPanelTitle">
          <Eye size={14} style={{ marginRight: 6 }} />
          {document.name}
        </span>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <span style={{ fontSize: 11, color: '#9ca3af' }}>{segments.length} 个分段</span>
          <button className="kdRightPanelClose" onClick={onClose}><XCircle size={16} /></button>
        </div>
      </div>
      <div className="kdRightPanelContent">
        {loading ? <div className="kdLoader" style={{ minHeight: 200 }}><div className="kbSpinner" /></div>
          : segments.length === 0 ? <div className="kdEmpty" style={{ padding: 24 }}><p>暂无片段</p></div>
          : segments.map((segment) => {
            const contentType = segment.content_type || 'text'
            const typeConfig = getContentTypeConfig(contentType)
            return (
              <div key={segment.id} className={`kdSegCard ${!segment.enabled ? 'kdSegCardDisabled' : ''}`}>
                <div className="kdSegCardHeader">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span className="kdSegCardPos">段落 #{segment.position + 1}</span>
                    <span className="kdSegCardTokens">{segment.token_count} tokens</span>
                    <span className="kdSegTypeBadge" style={{
                      color: typeConfig.color,
                      background: typeConfig.bg,
                      border: `1px solid ${typeConfig.border}`,
                    }}>
                      {typeConfig.label}
                    </span>
                    {!segment.enabled && <span className="kdSegDisabledBadge">已禁用</span>}
                  </div>
                  <div style={{ display: 'flex', gap: 4 }}>
                    <button className="kdSegAction" onClick={() => onEdit(segment)} title="编辑">
                      <Edit3 size={12} />
                    </button>
                    <button className="kdSegAction" onClick={() => onToggle(segment)} title={segment.enabled ? '禁用' : '启用'}>
                      {segment.enabled ? <X size={12} /> : <CheckCircle2 size={12} />}
                    </button>
                    <button className="kdSegAction" onClick={() => onCopy(segment.content)} title="复制">
                      <Copy size={12} />
                    </button>
                  </div>
                </div>
                {contentType === 'table' ? (
                  <div className="kdSegCardContent kdSegCardContentTable" dangerouslySetInnerHTML={{ __html: segment.content }} />
                ) : contentType === 'figure' ? (
                  <div className="kdSegCardContent kdSegContentFigure" dangerouslySetInnerHTML={{ __html: segment.content }} />
                ) : contentType === 'equation' ? (
                  <div className="kdSegCardContent kdSegContentEquation">{segment.content}</div>
                ) : (
                  <div className="kdSegCardContent">{segment.content}</div>
                )}
                {segment.keywords && segment.keywords.length > 0 && (
                  <div className="kdSegKeywords">
                    {segment.keywords.map((keyword, index) => (
                      <span key={index} className="kdSegKeyword">{keyword}</span>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
      </div>
    </div>
  )
}

interface KnowledgeSegmentEditModalProps {
  segment: KnowledgeSegment
  documentName?: string
  content: string
  keywords: string
  saving: boolean
  onContentChange: (value: string) => void
  onKeywordsChange: (value: string) => void
  onClose: () => void
  onSave: () => void
}

export function KnowledgeSegmentEditModal({ segment, documentName, content, keywords, saving, onContentChange, onKeywordsChange, onClose, onSave }: KnowledgeSegmentEditModalProps) {
  return (
    <div className="kdModal kdModalLarge" onClick={onClose}>
      <div className="kdModalBox kdModalSegEdit" onClick={(event) => event.stopPropagation()}>
        <div className="kdModalSegHeader">
          <div>
            <h2 className="kdModalTitle" style={{ margin: 0 }}>编辑分段 #{segment.position + 1}</h2>
            <p style={{ fontSize: 12, color: '#6b7280', margin: '4px 0 0' }}>
              {segment.token_count} tokens · {documentName}
            </p>
          </div>
          <button className="kdRightPanelClose" onClick={onClose}><XCircle size={20} /></button>
        </div>
        <div className="kdModalSegBody">
          <div className="kdField">
            <label>分段内容</label>
            <textarea value={content} onChange={(event) => onContentChange(event.target.value)} rows={12} style={{ resize: 'vertical', fontFamily: 'monospace', fontSize: 13, lineHeight: 1.6 }} />
          </div>
          <div className="kdField">
            <label>关键词（逗号分隔）</label>
            <input value={keywords} onChange={(event) => onKeywordsChange(event.target.value)} placeholder="例如：考试, 职业教育, 联合考试" />
          </div>
        </div>
        <div className="kdModalBtns">
          <button className="kdBtn kdBtnOutline" onClick={onClose}>取消</button>
          <button className="kdBtn kdBtnPrimary" onClick={onSave} disabled={saving || !content.trim()}>
            {saving ? <><Loader2 size={14} className="kdSpin" /> 保存中...</> : <><Save size={14} /> 保存</>}
          </button>
        </div>
      </div>
    </div>
  )
}
