'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { useParams } from 'next/navigation'
import {
  ArrowLeft, Database, FileText, Target, Settings, Search,
  Plus, CheckCircle2, XCircle, Clock, RefreshCw, Eye,
  Edit3, Save, X, Copy, Trash2, FileDown, ChevronDown,
  ChevronUp, Tag, Info,
} from 'lucide-react'
import { formatDateTime } from '@/lib/datetime'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; indexing_technique: string;
  enabled: boolean; retrieval_config: Record<string, any>;
}

interface Document {
  id: string; name: string; source_type: string; status: string;
  word_count: number; token_count: number; hit_count: number;
  error_message: string; enabled: boolean; created_at: string;
  updated_at: string; path: string; knowledge_base_id: string;
}

interface Segment {
  id: string; content: string; content_type?: string; token_count: number; hit_count: number;
  enabled: boolean; position: number; created_at: string; keywords: string[];
}

// 内容类型配置（对标 RAGFlow 10 种版面类型）
const CONTENT_TYPE_CONFIG: Record<string, { label: string; color: string; bg: string; border: string }> = {
  text: { label: 'Text', color: '#6366f1', bg: '#f0f0ff', border: '#c7d2fe' },
  table: { label: 'Table', color: '#16a34a', bg: '#f0fdf4', border: '#bbf7d0' },
  figure: { label: 'Figure', color: '#ea580c', bg: '#fff7ed', border: '#fed7aa' },
  figure_caption: { label: 'Figure Caption', color: '#c2410c', bg: '#fef3c7', border: '#fde68a' },
  title: { label: 'Title', color: '#7c3aed', bg: '#f5f3ff', border: '#ddd6fe' },
  table_caption: { label: 'Table Caption', color: '#0891b2', bg: '#ecfeff', border: '#a5f3fc' },
  header: { label: 'Header', color: '#6b7280', bg: '#f9fafb', border: '#e5e7eb' },
  footer: { label: 'Footer', color: '#6b7280', bg: '#f9fafb', border: '#e5e7eb' },
  reference: { label: 'Reference', color: '#475569', bg: '#f1f5f9', border: '#cbd5e1' },
  equation: { label: 'Equation', color: '#be185d', bg: '#fdf2f8', border: '#fbcfe8' },
}

export default function DocumentDetailPage() {
  const params = useParams()
  const kbId = params.id as string
  const docId = params.docId as string

  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [doc, setDoc] = useState<Document | null>(null)
  const [segments, setSegments] = useState<Segment[]>([])
  const [loading, setLoading] = useState(true)
  const [segmentsLoading, setSegmentsLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('all')

  // 分段编辑状态
  const [editingSegment, setEditingSegment] = useState<Segment | null>(null)
  const [editContent, setEditContent] = useState('')
  const [editKeywords, setEditKeywords] = useState('')
  const [savingSegment, setSavingSegment] = useState(false)

  const loadKb = useCallback(async () => {
    try {
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}`)
      if (r.ok) { const d = await r.json(); setKb(d) }
    } catch {}
  }, [kbId])

  const loadDoc = useCallback(async () => {
    try {
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}/documents`)
      if (r.ok) {
        const d = await r.json()
        const found = (d.items || []).find((item: Document) => item.id === docId)
        if (found) setDoc(found)
      }
    } catch {}
  }, [kbId, docId])

  const loadSegments = useCallback(async () => {
    setSegmentsLoading(true)
    try {
      const r = await fetch(`/api/v1/knowledge-bases/documents/${docId}/segments?page=1&page_size=200`)
      if (r.ok) {
        const d = await r.json()
        setSegments(d.items || [])
      }
    } catch {
      setSegments([])
    } finally {
      setSegmentsLoading(false)
    }
  }, [docId])

  useEffect(() => {
    loadKb()
    loadDoc()
    loadSegments()
  }, [loadKb, loadDoc, loadSegments])

  // 打开分段编辑
  function openSegmentEdit(seg: Segment) {
    setEditingSegment(seg)
    setEditContent(seg.content)
    setEditKeywords((seg.keywords || []).join(', '))
  }

  // 关闭分段编辑
  function closeSegmentEdit() {
    setEditingSegment(null)
  }

  // 保存分段编辑
  async function saveSegmentEdit() {
    if (!editingSegment || !editContent.trim()) return
    setSavingSegment(true)
    try {
      const keywords = editKeywords.split(',').map(k => k.trim()).filter(Boolean)
      const res = await fetch(`/api/v1/knowledge-bases/segments/${editingSegment.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: editContent, keywords }),
      })
      if (res.ok) {
        setSegments(prev => prev.map(s =>
          s.id === editingSegment.id ? { ...s, content: editContent, keywords } : s
        ))
        closeSegmentEdit()
        loadSegments()
      }
    } catch (err) {
      console.error('保存分段失败:', err)
    } finally {
      setSavingSegment(false)
    }
  }

  // 切换分段启用状态
  async function toggleSegmentEnabled(seg: Segment) {
    try {
      await fetch(`/api/v1/knowledge-bases/segments/${seg.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: !seg.enabled }),
      })
      setSegments(prev => prev.map(s =>
        s.id === seg.id ? { ...s, enabled: !s.enabled } : s
      ))
    } catch (err) {
      console.error('切换分段状态失败:', err)
    }
  }

  // 删除分段
  async function deleteSegment(seg: Segment) {
    if (!confirm('确定删除该分段吗？')) return
    try {
      await fetch(`/api/v1/knowledge-bases/segments/${seg.id}`, { method: 'DELETE' })
      setSegments(prev => prev.filter(s => s.id !== seg.id))
      loadSegments()
    } catch (err) {
      console.error('删除分段失败:', err)
    }
  }

  // 复制分段内容
  function copySegmentContent(content: string) {
    navigator.clipboard.writeText(content)
  }

  // 过滤分段
  const filteredSegments = segments.filter(seg => {
    const matchSearch = !search || seg.content.toLowerCase().includes(search.toLowerCase())
    const matchStatus = statusFilter === 'all' ||
      (statusFilter === 'enabled' && seg.enabled) ||
      (statusFilter === 'disabled' && !seg.enabled)
    return matchSearch && matchStatus
  })

  if (!kb || !doc) return <div className="kdLoader"><div className="kbSpinner" /></div>

  return (
    <div className="kdDocDetailPage">
      {/* 顶部导航栏 */}
      <div className="kdTopBar">
        <div className="kdTopBarLeft">
          <Link href={`/knowledge/${kbId}`} className="kdTopBarBack"><ArrowLeft size={16} /></Link>
          <div className="kdTopBarIcon"><Database size={16} /></div>
          <div>
            <div className="kdTopBarTitle">{kb.name}</div>
            <div className="kdTopBarDesc">
              <FileText size={12} style={{ display: 'inline', verticalAlign: -2, marginRight: 4 }} />
              {doc.name}
            </div>
          </div>
        </div>
      </div>

      <div className="kdDocDetailLayout">
        {/* 左侧边栏 */}
        <div className="kdDocDetailSidebar">
          <div className="kdDocDetailSidebarHeader">
            <div className="kdDocDetailDocName">
              <FileText size={16} style={{ color: '#6366f1' }} />
              <span>{doc.name}</span>
            </div>
            <div className="kdDocDetailDocStatus">
              {doc.status === 'completed' ? (
                <span className="kdBadge kdBadgeDone"><CheckCircle2 size={11} /> 可用</span>
              ) : doc.status === 'processing' ? (
                <span className="kdBadge kdBadgeProcessing"><RefreshCw size={11} /> 处理中</span>
              ) : doc.status === 'pending' ? (
                <span className="kdBadge kdBadgePending"><Clock size={11} /> 等待中</span>
              ) : (
                <span className="kdBadge kdBadgeError"><XCircle size={11} /> 错误</span>
              )}
            </div>
          </div>

          <div className="kdDocDetailSidebarStats">
            <div className="kdDocDetailStat">
              <span className="kdDocDetailStatValue">{segments.length}</span>
              <span className="kdDocDetailStatLabel">分段</span>
            </div>
            <div className="kdDocDetailStat">
              <span className="kdDocDetailStatValue">{doc.word_count}</span>
              <span className="kdDocDetailStatLabel">字符</span>
            </div>
            <div className="kdDocDetailStat">
              <span className="kdDocDetailStatValue">{doc.hit_count || 0}</span>
              <span className="kdDocDetailStatLabel">命中</span>
            </div>
          </div>

          <nav className="kdDocDetailNav">
            <Link href={`/knowledge/${kbId}`} className="kdDocDetailNavItem">
              <ArrowLeft size={16} /> 返回知识库
            </Link>
            <Link href={`/knowledge/${kbId}/hit-testing`} className="kdDocDetailNavItem">
              <Target size={16} /> 召回测试
            </Link>
          </nav>
        </div>

        {/* 主内容区 */}
        <div className="kdDocDetailMain">
          {/* 工具栏 */}
          <div className="kdDocDetailToolbar">
            <div className="kdDocDetailSearch">
              <Search size={14} />
              <input
                placeholder="搜索分段内容..."
                value={search}
                onChange={e => setSearch(e.target.value)}
              />
            </div>
            <div className="kdDocDetailFilter">
              <select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
                <option value="all">全部</option>
                <option value="enabled">已启用</option>
                <option value="disabled">已禁用</option>
              </select>
            </div>
          </div>

          {/* 分段列表 */}
          <div className="kdDocDetailSegmentList">
            {segmentsLoading ? (
              <div className="kdLoader" style={{ minHeight: 200 }}><div className="kbSpinner" /></div>
            ) : filteredSegments.length === 0 ? (
              <div className="kdEmpty" style={{ padding: 48 }}>
                <FileText size={48} style={{ color: '#d1d5db' }} />
                <p style={{ color: '#9ca3af', marginTop: 12 }}>
                  {search ? '未找到匹配的分段' : '暂无分段'}
                </p>
              </div>
            ) : (
              <div className="kdSegmentTable">
                <div className="kdSegmentTableHeader">
                  <div className="kdSegmentCol" style={{ width: 40 }}></div>
                  <div className="kdSegmentCol" style={{ flex: 1 }}>内容</div>
                  <div className="kdSegmentCol" style={{ width: 100 }}>字符数</div>
                  <div className="kdSegmentCol" style={{ width: 80 }}>命中</div>
                  <div className="kdSegmentCol" style={{ width: 100 }}>操作</div>
                </div>
                {filteredSegments.map(seg => (
                  <div key={seg.id} className={`kdSegmentTableRow ${!seg.enabled ? 'kdSegmentTableRowDisabled' : ''}`}>
                    <div className="kdSegmentCol" style={{ width: 40 }}>
                      <input type="checkbox" className="kdCheckbox" />
                    </div>
                    <div className="kdSegmentCol" style={{ flex: 1 }}>
                      <div className="kdSegmentContent">
                        <div className="kdSegmentContentHeader">
                          <span className="kdSegmentPos">段落 #{seg.position + 1}</span>
                          {/* 内容类型标签 */}
                          {(() => {
                            const ct = seg.content_type || 'text'
                            const typeConf = CONTENT_TYPE_CONFIG[ct] || CONTENT_TYPE_CONFIG.text
                            return (
                              <span className="kdSegTypeBadge" style={{
                                color: typeConf.color,
                                background: typeConf.bg,
                                border: `1px solid ${typeConf.border}`,
                              }}>
                                {typeConf.label}
                              </span>
                            )
                          })()}
                          {!seg.enabled && <span className="kdSegDisabledBadge">已禁用</span>}
                        </div>
                        {/* 根据内容类型渲染 */}
                        {(() => {
                          const ct = seg.content_type || 'text'
                          if (ct === 'table') {
                            return <div className="kdSegCardContent kdSegCardContentTable" dangerouslySetInnerHTML={{ __html: seg.content }} />
                          } else if (ct === 'figure') {
                            return <div className="kdSegCardContent kdSegContentFigure" dangerouslySetInnerHTML={{ __html: seg.content }} />
                          } else if (ct === 'equation') {
                            return <div className="kdSegCardContent kdSegContentEquation">{seg.content}</div>
                          }
                          return <div className="kdSegmentContentText">{seg.content}</div>
                        })()}
                        {seg.keywords && seg.keywords.length > 0 && (
                          <div className="kdSegmentTags">
                            {seg.keywords.map((k, i) => (
                              <span key={i} className="kdSegmentTag">
                                <Tag size={10} /> {k}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                    <div className="kdSegmentCol" style={{ width: 100, fontSize: 12, color: '#6b7280' }}>
                      {seg.token_count} tokens
                    </div>
                    <div className="kdSegmentCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>
                      {seg.hit_count || 0}
                    </div>
                    <div className="kdSegmentCol" style={{ width: 100 }}>
                      <div className="kdSegmentActions">
                        <button className="kdSegAction" onClick={() => openSegmentEdit(seg)} title="编辑">
                          <Edit3 size={12} />
                        </button>
                        <button className="kdSegAction" onClick={() => toggleSegmentEnabled(seg)} title={seg.enabled ? '禁用' : '启用'}>
                          {seg.enabled ? <X size={12} /> : <CheckCircle2 size={12} />}
                        </button>
                        <button className="kdSegAction" onClick={() => copySegmentContent(seg.content)} title="复制">
                          <Copy size={12} />
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* 右侧元数据面板 */}
        <div className="kdDocDetailMeta">
          <div className="kdDocDetailMetaHeader">
            <Info size={14} /> 元数据
          </div>

          <div className="kdDocDetailMetaSection">
            <h4 className="kdDocDetailMetaSectionTitle">文档信息</h4>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">原始文件名</span>
              <span className="kdDocDetailMetaValue">{doc.name}</span>
            </div>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">上传日期</span>
              <span className="kdDocDetailMetaValue">
                {formatDateTime(doc.created_at)}
              </span>
            </div>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">最后更新日期</span>
              <span className="kdDocDetailMetaValue">
                {formatDateTime(doc.updated_at)}
              </span>
            </div>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">来源</span>
              <span className="kdDocDetailMetaValue">
                {doc.source_type === 'upload' ? '文件上传' : '手动添加'}
              </span>
            </div>
          </div>

          <div className="kdDocDetailMetaSection">
            <h4 className="kdDocDetailMetaSectionTitle">技术参数</h4>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">分段规则</span>
              <span className="kdDocDetailMetaValue">
                {kb.retrieval_config?.processing_rule?.mode === 'custom' ? '自定义' : '通用'}
              </span>
            </div>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">分段数</span>
              <span className="kdDocDetailMetaValue">{segments.length}</span>
            </div>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">平均分段长度</span>
              <span className="kdDocDetailMetaValue">
                {segments.length > 0 ? Math.round(doc.word_count / segments.length) : 0} characters
              </span>
            </div>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">总字符数</span>
              <span className="kdDocDetailMetaValue">{doc.word_count}</span>
            </div>
            <div className="kdDocDetailMetaItem">
              <span className="kdDocDetailMetaLabel">总命中次数</span>
              <span className="kdDocDetailMetaValue">{doc.hit_count || 0}</span>
            </div>
          </div>

          {doc.source_type === 'upload' && doc.path && (
            <div className="kdDocDetailMetaSection">
              <button
                className="kdBtn kdBtnOutline kdDocDetailDownloadBtn"
                onClick={() => window.open(`/api/knowledge/${kbId}/documents/${doc.id}/download`, '_blank')}
              >
                <FileDown size={14} /> 预览/下载原始文件
              </button>
            </div>
          )}
        </div>
      </div>

      {/* 分段编辑模态框 */}
      {editingSegment && (
        <div className="kdModal kdModalLarge" onClick={closeSegmentEdit}>
          <div className="kdModalBox kdModalSegEdit" onClick={e => e.stopPropagation()}>
            <div className="kdModalSegHeader">
              <div>
                <h2 className="kdModalTitle" style={{ margin: 0 }}>
                  编辑分段 #{editingSegment.position + 1}
                </h2>
                <p style={{ fontSize: 12, color: '#6b7280', margin: '4px 0 0' }}>
                  {editingSegment.token_count} tokens · {doc.name}
                </p>
              </div>
              <button className="kdRightPanelClose" onClick={closeSegmentEdit}>
                <XCircle size={20} />
              </button>
            </div>

            <div className="kdModalSegBody">
              <div className="kdField">
                <label>分段内容</label>
                <textarea
                  value={editContent}
                  onChange={e => setEditContent(e.target.value)}
                  rows={12}
                  style={{ resize: 'vertical', fontFamily: 'monospace', fontSize: 13, lineHeight: 1.6 }}
                />
              </div>

              <div className="kdField">
                <label>关键词（逗号分隔）</label>
                <input
                  value={editKeywords}
                  onChange={e => setEditKeywords(e.target.value)}
                  placeholder="例如：考试, 职业教育, 联合考试"
                />
              </div>
            </div>

            <div className="kdModalBtns">
              <button className="kdBtn kdBtnOutline" onClick={closeSegmentEdit}>取消</button>
              <button className="kdBtn kdBtnPrimary" onClick={saveSegmentEdit} disabled={savingSegment || !editContent.trim()}>
                {savingSegment ? <><RefreshCw size={14} className="kdSpin" /> 保存中...</> : <><Save size={14} /> 保存</>}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
