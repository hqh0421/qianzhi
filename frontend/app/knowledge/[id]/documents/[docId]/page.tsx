'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback, useMemo } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import {
  ArrowLeft, Database, FileText, Target, Search,
  CheckCircle2, XCircle, RefreshCw,
  Edit3, Save, X, Copy, Tag,
  ChevronRight, Download,
} from 'lucide-react'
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
  content?: string; file_size?: number;
}

interface Segment {
  id: string; content: string; content_type?: string; token_count: number; hit_count: number;
  enabled: boolean; position: number; created_at: string; keywords: string[];
  block_type?: string; parent_id?: string; start_position?: number;
}

// 内容类型配置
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
  const searchParams = useSearchParams()
  const highlightSegmentId = searchParams.get('highlight') || ''
  const highlightedChildCount = Number(searchParams.get('hitCount') || 0)

  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [doc, setDoc] = useState<Document | null>(null)
  const [segments, setSegments] = useState<Segment[]>([])
  const [segmentsLoading, setSegmentsLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [segmentPage, setSegmentPage] = useState(1)
  const segmentPageSize = 20

  // 分段编辑状态
  const [editingSegment, setEditingSegment] = useState<Segment | null>(null)
  const [editContent, setEditContent] = useState('')
  const [editKeywords, setEditKeywords] = useState('')
  const [savingSegment, setSavingSegment] = useState(false)

  // 原始文件内容（用于左侧预览）
  const [rawContent, setRawContent] = useState<string>('')
  const [rawContentLoading, setRawContentLoading] = useState(false)
  const [fileSize, setFileSize] = useState<number>(0)

  // 全文/省略切换
  const [expandAll, setExpandAll] = useState(false)
  const [expandedParents, setExpandedParents] = useState<Set<string>>(new Set())
  const [parentChildStrategy, setParentChildStrategy] = useState(false)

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
        const items = d.items || []
        setSegments(items)
        setExpandedParents(new Set(items.filter((item: Segment) => item.block_type === 'parent').map((item: Segment) => item.parent_id || item.id)))
      }
      const ruleResponse = await fetch(`/api/v1/knowledge-bases/${kbId}/process-rule`, { cache: 'no-store' })
      if (ruleResponse.ok) {
        const rule = await ruleResponse.json()
        const effectiveStrategy = rule.rules?.strategy || rule.rules?.chunk_mode
        setParentChildStrategy(effectiveStrategy === 'parent_child')
      }
    } catch {
      setSegments([])
    } finally {
      setSegmentsLoading(false)
    }
  }, [docId, kbId])

  // 加载原始文件内容用于预览
  const loadRawContent = useCallback(async () => {
    setRawContentLoading(true)
    try {
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}/documents/${docId}`)
      if (r.ok) {
        const d = await r.json()
        if (d.content) {
          setRawContent(d.content)
        }
        if (d.file_size) {
          setFileSize(d.file_size)
        }
      }
    } catch {} finally {
      setRawContentLoading(false)
    }
  }, [kbId, docId])

  useEffect(() => {
    loadKb()
    loadDoc()
    loadSegments()
    loadRawContent()
  }, [loadKb, loadDoc, loadSegments, loadRawContent])

  useEffect(() => {
    if (!highlightSegmentId || !segments.length) return
    const hit = segments.find(s => s.id === highlightSegmentId)
    if (hit?.parent_id) setExpandedParents(prev => new Set(prev).add(hit.parent_id!))
    window.setTimeout(() => document.getElementById(`segment-${highlightSegmentId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 100)
  }, [highlightSegmentId, segments])

  // 判断文件类型
  const fileType = useMemo(() => {
    if (!doc?.name) return 'unknown'
    const ext = doc.name.split('.').pop()?.toLowerCase() || ''
    if (['pdf'].includes(ext)) return 'pdf'
    if (['txt', 'log', 'py', 'js', 'ts', 'json', 'yaml', 'yml', 'md', 'csv'].includes(ext)) return 'text'
    if (['html', 'htm'].includes(ext)) return 'html'
    if (['docx', 'doc', 'xlsx', 'xls', 'pptx', 'ppt'].includes(ext)) return 'office'
    if (['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp'].includes(ext)) return 'image'
    return 'unknown'
  }, [doc?.name])

  // 打开分段编辑
  function openSegmentEdit(seg: Segment) {
    setEditingSegment(seg)
    setEditContent(seg.content)
    setEditKeywords((seg.keywords || []).join(', '))
  }

  function closeSegmentEdit() {
    setEditingSegment(null)
  }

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
      }
    } catch (err) {
      console.error('保存分段失败:', err)
    } finally {
      setSavingSegment(false)
    }
  }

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

  function copySegmentContent(content: string) {
    navigator.clipboard.writeText(content)
  }

  // 过滤分段
  const filteredSegments = !search ? segments : (() => {
    const matchedParents = new Set(segments.filter(seg => seg.content.toLowerCase().includes(search.toLowerCase())).map(seg => seg.parent_id).filter(Boolean))
    return segments.filter(seg => seg.content.toLowerCase().includes(search.toLowerCase()) || (seg.block_type === 'parent' && matchedParents.has(seg.parent_id)))
  })()
  const parentKeys = segments.filter(seg => parentChildStrategy && seg.block_type === 'parent').map(seg => seg.parent_id || seg.id)
  const allParentsExpanded = parentKeys.length > 0 && parentKeys.every(key => expandedParents.has(key))
  const visibleSegments = filteredSegments.filter(seg => !(parentChildStrategy && seg.block_type === 'child' && !expandedParents.has(seg.parent_id || '')))
  const segmentTotalPages = Math.max(1, Math.ceil(visibleSegments.length / segmentPageSize))
  const pagedSegments = visibleSegments.slice((segmentPage - 1) * segmentPageSize, segmentPage * segmentPageSize)

  function overlapLength(seg: Segment) {
    const previous = segments.find(item => item.position === seg.position - 1)
    if (!previous || seg.block_type === 'parent') return 0
    for (let count = Math.min(previous.content.length, seg.content.length); count > 0; count--) {
      if (previous.content.slice(-count) === seg.content.slice(0, count)) return count
    }
    return 0
  }

  function renderText(content: string, overlap: number) {
    const renderPart = (value: string) => value.split(/(<sup>.*?<\/sup>)/gi).map((part, index) => {
      const match = part.match(/^<sup>(.*?)<\/sup>$/i)
      return match ? <sup key={index}>{match[1]}</sup> : part
    })
    return <>{overlap > 0 && <span className="ddChunkOverlap" title={`此部分与上一分块重叠 ${overlap} 字符，旨在防止上下文断裂`}>{renderPart(content.slice(0, overlap))}</span>}{renderPart(content.slice(overlap))}</>
  }

  useEffect(() => {
    if (!search) return
    setExpandedParents(prev => {
      const next = new Set(prev)
      filteredSegments.filter(s => s.block_type === 'child' && s.parent_id).forEach(s => next.add(s.parent_id!))
      return next
    })
  }, [search])

  useEffect(() => { setSegmentPage(1) }, [search, segments.length])

  // 格式化文件大小
  function formatSize(bytes: number): string {
    if (bytes === 0) return '0 B'
    const units = ['B', 'KB', 'MB', 'GB']
    const i = Math.floor(Math.log(bytes) / Math.log(1024))
    return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`
  }

  if (!kb || !doc) return <div className="ddLoader"><div className="ddSpinner" /></div>

  return (
    <div className="ddPage">
      {/* 顶部导航栏 */}
      <div className="ddTopBar">
        <div className="ddTopBarLeft">
          <Link href={`/knowledge/${kbId}`} className="ddTopBarBack"><ArrowLeft size={16} /></Link>
          <div className="ddTopBarIcon"><Database size={16} /></div>
          <div className="ddTopBarInfo">
            <div className="ddTopBarBreadcrumb">
              <Link href={`/knowledge/${kbId}`} className="ddBreadcrumbLink">{kb.name}</Link>
              <ChevronRight size={14} className="ddBreadcrumbSep" />
              <span className="ddBreadcrumbCurrent">{doc.name}</span>
            </div>
            <div className="ddTopBarMeta">
              <span className="ddMetaItem">Size: {formatSize(fileSize)}</span>
              <span className="ddMetaSep">·</span>
              <span className="ddMetaItem">Uploaded: {new Date(doc.created_at).toLocaleString('zh-CN', { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' })}</span>
            </div>
          </div>
        </div>
        <div className="ddTopBarRight">
          {doc.source_type === 'upload' && doc.path && (
            <button
              className="ddBtn ddBtnOutline"
              onClick={() => window.open(`/api/knowledge/${kbId}/documents/${doc.id}/download`, '_blank')}
            >
              <Download size={14} /> 下载原始文件
            </button>
          )}
        </div>
      </div>

      {/* 主体：左右分栏 */}
      <div className="ddMain">
        {/* 左侧：原始数据预览 */}
        <div className="ddPreviewPanel">
          <div className="ddPreviewContent">
            {rawContentLoading ? (
              <div className="ddLoader"><div className="ddSpinner" /></div>
            ) : fileType === 'pdf' && doc.path ? (
              <iframe
                className="ddPdfViewer"
                src={`/api/knowledge/${kbId}/documents/${doc.id}/download`}
                title={doc.name}
              />
            ) : rawContent ? (
              <div className="ddRawTextCard">
                <pre className="ddRawText">{rawContent}</pre>
              </div>
            ) : doc.content ? (
              <div className="ddRawTextCard">
                <pre className="ddRawText">{doc.content}</pre>
              </div>
            ) : (
              <div className="ddPreviewEmpty">
                <FileText size={48} style={{ color: '#d1d5db' }} />
                <p>无法预览该文件类型</p>
                {doc.source_type === 'upload' && doc.path && (
                  <button
                    className="ddBtn ddBtnOutline"
                    style={{ marginTop: 12 }}
                    onClick={() => window.open(`/api/knowledge/${kbId}/documents/${doc.id}/download`, '_blank')}
                  >
                    <Download size={14} /> 下载查看
                  </button>
                )}
              </div>
            )}
          </div>
        </div>

        {/* 右侧：Chunk 分段列表 */}
        <div className="ddChunkPanel">
          <div className="ddChunkPanelHeader">
            <div className="ddChunkPanelTitleRow">
              <span className="ddPanelTitle">切片结果</span>
              <span className="ddChunkCount">{visibleSegments.length} / {filteredSegments.length} 个分段</span>
            </div>
            <p className="ddChunkPanelDesc">查看用于嵌入和召回的切片段落。</p>
            <div className="ddChunkToolbar">
              <div className="ddChunkSearch">
                <Search size={13} />
                <input
                  placeholder="搜索分段..."
                  value={search}
                  onChange={e => setSearch(e.target.value)}
                />
              </div>
              <div className="ddViewToggle">
                <button
                  className={`ddViewToggleBtn ${!expandAll ? 'active' : ''}`}
                  onClick={() => setExpandAll(false)}
                  title="省略模式"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <line x1="3" y1="6" x2="21" y2="6"></line>
                    <line x1="3" y1="12" x2="15" y2="12"></line>
                    <line x1="3" y1="18" x2="18" y2="18"></line>
                  </svg>
                </button>
                <button
                  className={`ddViewToggleBtn ${expandAll ? 'active' : ''}`}
                  onClick={() => setExpandAll(true)}
                  title="全文模式"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <line x1="3" y1="6" x2="21" y2="6"></line>
                    <line x1="3" y1="12" x2="21" y2="12"></line>
                    <line x1="3" y1="18" x2="21" y2="18"></line>
                  </svg>
                </button>
              </div>
              {parentKeys.length > 0 && <div className="ddParentBulkActions">
                <button className={`ddChunkAction ${allParentsExpanded ? 'active' : ''}`} onClick={() => { setExpandedParents(new Set(parentKeys)); setSegmentPage(1) }}>展开全部子块</button>
                <button className={`ddChunkAction ${!allParentsExpanded ? 'active' : ''}`} onClick={() => { setExpandedParents(new Set()); setSegmentPage(1) }}>收起全部子块</button>
              </div>}
            </div>
          </div>
          <div className="ddChunkList">
            {segmentsLoading ? (
              <div className="ddLoader" style={{ minHeight: 200 }}><div className="ddSpinner" /></div>
            ) : visibleSegments.length === 0 ? (
              <div className="ddPreviewEmpty">
                <FileText size={48} style={{ color: '#d1d5db' }} />
                <p>{search ? '未找到匹配的分段' : '暂无分段'}</p>
              </div>
            ) : (
              pagedSegments.map(seg => {
                const ct = seg.content_type || 'text'
                const isTableContent = ct === 'table' || /<table[\s>]/i.test(seg.content)
                const typeConf = CONTENT_TYPE_CONFIG[ct] || CONTENT_TYPE_CONFIG.text
                const isParent = parentChildStrategy && seg.block_type === 'parent'
                const isChild = parentChildStrategy && seg.block_type === 'child'
                const overlap = overlapLength(seg)
                const childCount = isParent ? segments.filter(item => item.block_type === 'child' && item.parent_id === seg.parent_id).length : 0
                return (
                  <div id={`segment-${seg.id}`} key={seg.id} className={`ddChunkCard ${isParent ? 'ddChunkCardParent' : ''} ${isChild ? 'ddChunkCardChild' : ''} ${!seg.enabled ? 'ddChunkCardDisabled' : ''}`} style={{ ...(seg.id === highlightSegmentId ? { outline: '3px solid #f59e0b', background: '#fffbeb' } : {}) }}>
                    <div className="ddChunkCardHeader">
                      <div className="ddChunkCardMeta">
                        <span className="ddChunkPos">块 #{seg.position + 1}</span>
                        <span className="ddChunkTokens">{seg.token_count} tokens</span>
                        <span className="ddChunkTokens">{seg.content.length} 字符 · 起始 {seg.start_position || 0}</span>
                        {(isParent || isChild) && <span className="ddChunkTypeBadge" style={{ color: isParent ? '#1d4ed8' : '#0369a1', background: isParent ? '#dbeafe' : '#e0f2fe', border: '1px solid #93c5fd' }}>block_type: {isParent ? 'parent（上下文）' : 'child（检索命中点）'}</span>}
                        {isParent && <span className="ddChunkTypeBadge" style={{ color: '#1d4ed8', background: '#dbeafe', border: '1px solid #93c5fd' }}>包含 {childCount} 个子块</span>}
                        {isChild && <span className="ddChunkTypeBadge" style={{ color: '#475569', background: '#f1f5f9', border: '1px solid #cbd5e1' }}>parent_id: {seg.parent_id}</span>}
                        {isParent && highlightedChildCount > 0 && expandedParents.has(seg.parent_id || seg.id) && <span className="ddChunkTypeBadge" style={{ color: '#92400e', background: '#fef3c7', border: '1px solid #fbbf24' }}>命中 {highlightedChildCount} 个子块</span>}
                        <span className="ddChunkTypeBadge" style={{
                          color: typeConf.color,
                          background: typeConf.bg,
                          border: `1px solid ${typeConf.border}`,
                        }}>
                          {typeConf.label}
                        </span>
                        {!seg.enabled && <span className="ddChunkDisabledBadge">已禁用</span>}
                      </div>
                      <div className="ddChunkCardActions">
                        {isParent && <button className="ddChunkAction" onClick={() => { setExpandedParents(prev => { const next = new Set(prev); next.has(seg.parent_id || seg.id) ? next.delete(seg.parent_id || seg.id) : next.add(seg.parent_id || seg.id); return next }); setSegmentPage(1) }} title="展开/折叠子块">{expandedParents.has(seg.parent_id || seg.id) ? '−' : '+'}</button>}
                        <button className="ddChunkAction" onClick={() => openSegmentEdit(seg)} title="编辑">
                          <Edit3 size={12} />
                        </button>
                        <button className="ddChunkAction" onClick={() => toggleSegmentEnabled(seg)} title={seg.enabled ? '禁用' : '启用'}>
                          {seg.enabled ? <X size={12} /> : <CheckCircle2 size={12} />}
                        </button>
                        <button className="ddChunkAction" onClick={() => copySegmentContent(seg.content)} title="复制">
                          <Copy size={12} />
                        </button>
                      </div>
                    </div>
                    {/* 根据内容类型渲染 */}
                    {isTableContent ? (
                      <div className="ddChunkContent ddChunkContentTable" dangerouslySetInnerHTML={{ __html: seg.content }} />
                    ) : ct === 'figure' ? (
                      <div className="ddChunkContent ddChunkContentFigure" dangerouslySetInnerHTML={{ __html: seg.content }} />
                    ) : ct === 'equation' ? (
                      <div className="ddChunkContent ddChunkContentEquation">{seg.content}</div>
                    ) : (
                      <div className={`ddChunkContent ddChunkContentText ${!expandAll ? 'ddChunkContentTruncated' : ''}`}>
                        {renderText(seg.content, overlap)}
                      </div>
                    )}
                    {seg.keywords && seg.keywords.length > 0 && (
                      <div className="ddChunkKeywords">
                        {seg.keywords.map((k, i) => (
                          <span key={i} className="ddChunkKeyword">
                            <Tag size={10} /> {k}
                          </span>
                        ))}
                      </div>
                    )}
                    <div className="ddChunkCardFooter">
                      <span className="ddChunkHitCount">
                        <Target size={11} /> {seg.hit_count || 0} 次命中
                      </span>
                      <span className="ddChunkDate">
                        {new Date(seg.created_at).toLocaleDateString('zh-CN')}
                      </span>
                    </div>
                  </div>
                )
              })
            )}
          </div>
          {(visibleSegments.length > segmentPageSize || parentKeys.length > 0) && <div className="ddChunkPagination">
            <button className="ddChunkAction" disabled={segmentPage === 1} onClick={() => setSegmentPage(page => Math.max(1, page - 1))}>上一页</button>
            <span>第 {segmentPage} / {segmentTotalPages} 页</span>
            <button className="ddChunkAction" disabled={segmentPage === segmentTotalPages} onClick={() => setSegmentPage(page => Math.min(segmentTotalPages, page + 1))}>下一页</button>
          </div>}
        </div>
      </div>

      {/* 分段编辑模态框 */}
      {editingSegment && (
        <div className="ddModal" onClick={closeSegmentEdit}>
          <div className="ddModalBox" onClick={e => e.stopPropagation()}>
            <div className="ddModalHeader">
              <div>
                <h2 className="ddModalTitle">编辑分段 #{editingSegment.position + 1}</h2>
                <p className="ddModalSubtitle">{editingSegment.token_count} tokens · {doc.name}</p>
              </div>
              <button className="ddModalClose" onClick={closeSegmentEdit}><XCircle size={20} /></button>
            </div>
            <div className="ddModalBody">
              <div className="ddFormField">
                <label>分段内容</label>
                <textarea
                  value={editContent}
                  onChange={e => setEditContent(e.target.value)}
                  rows={12}
                  style={{ resize: 'vertical', fontFamily: 'monospace', fontSize: 13, lineHeight: 1.6 }}
                />
              </div>
              <div className="ddFormField">
                <label>关键词（逗号分隔）</label>
                <input
                  value={editKeywords}
                  onChange={e => setEditKeywords(e.target.value)}
                  placeholder="例如：考试, 职业教育, 联合考试"
                />
              </div>
            </div>
            <div className="ddModalBtns">
              <button className="ddBtn ddBtnOutline" onClick={closeSegmentEdit}>取消</button>
              <button className="ddBtn ddBtnPrimary" onClick={saveSegmentEdit} disabled={savingSegment || !editContent.trim()}>
                {savingSegment ? <><RefreshCw size={14} className="ddSpin" /> 保存中...</> : <><Save size={14} /> 保存</>}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
