'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import {
  ArrowLeft, Database, Search, Target, FileText,
  CheckCircle2, XCircle, Loader2, ChevronDown, ChevronUp,
  Copy, Quote, MapPin, Hash,
} from 'lucide-react'
import { formatDateTime } from '@/lib/datetime'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; indexing_technique: string;
}
interface RetrievalResult {
  content: string; score: number; document_id: string;
  document_name: string; metadata: Record<string, any>;
}
interface QueryRecord {
  id: string; content: string; source: string; created_at: string; result_count: number;
}
interface ChunkDetail {
  position: number;
  content: string;
  document_name: string;
  document_id: string;
  keywords: string[];
  word_count: number;
  page_number?: number;
  position_str?: string;
  score?: number;
}

export default function HitTestingPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const kbId = params.id as string
  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [query, setQuery] = useState(searchParams.get('q') || '')
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState<RetrievalResult[]>([])
  const [records, setRecords] = useState<QueryRecord[]>([])
  const [recordsLoading, setRecordsLoading] = useState(false)
  const [searchMethod, setSearchMethod] = useState('hybrid_search')
  const [topK, setTopK] = useState(5)
  const [scoreThreshold, setScoreThreshold] = useState(0.0)

  // 展开状态：记录哪个结果被展开
  const [expandedResults, setExpandedResults] = useState<Set<number>>(new Set())

  // 分块详情模态框
  const [chunkDetail, setChunkDetail] = useState<ChunkDetail | null>(null)

  // 切换结果展开/折叠
  function toggleResult(index: number) {
    setExpandedResults(prev => {
      const next = new Set(prev)
      if (next.has(index)) {
        next.delete(index)
      } else {
        next.add(index)
      }
      return next
    })
  }

  // 点击记录回显查询文本
  function handleRecordClick(record: QueryRecord) {
    setQuery(record.content)
    // 滚动到查询框
    const textarea = document.querySelector('.kdHitTestTextarea')
    if (textarea) {
      textarea.scrollIntoView({ behavior: 'smooth', block: 'center' })
      ;(textarea as HTMLTextAreaElement).focus()
    }
  }

  // 打开分块详情
  function openChunkDetail(result: RetrievalResult, index: number) {
    const keywords = result.metadata?.keywords || []
    const docName = result.document_name ||
                    result.metadata?.source ||
                    result.metadata?.document_name ||
                    result.document_id ||
                    '未知文档'
    setChunkDetail({
      position: index + 1,
      content: result.content,
      document_name: docName,
      document_id: result.document_id,
      keywords: Array.isArray(keywords) ? keywords : [],
      word_count: result.content.length,
      page_number: result.metadata?.page_number,
      position_str: result.metadata?.position,
      score: result.score,
    })
  }

  // 关闭分块详情
  function closeChunkDetail() {
    setChunkDetail(null)
  }

  const loadKb = useCallback(async () => {
    try { const r = await fetch(`/api/v1/knowledge-bases/${kbId}`); if (r.ok) { const d = await r.json(); setKb(d) } } catch {}
  }, [kbId])

  const loadRecords = useCallback(async () => {
    setRecordsLoading(true)
    try {
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}/queries?page=1&page_size=20`)
      const d = await r.json()
      setRecords(d.items || [])
    } catch {} finally {
      setRecordsLoading(false)
    }
  }, [kbId])

  useEffect(() => { loadKb(); loadRecords() }, [loadKb, loadRecords])

  async function doTest() {
    if (!query.trim()) return
    setLoading(true)
    try {
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}/retrieve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, search_method: searchMethod, top_k: topK, score_threshold: scoreThreshold }),
      })
      const d = await r.json()
      setResults(d.results || [])
      await loadRecords()
    } catch {
      setResults([])
    } finally {
      setLoading(false)
    }
  }

  if (!kb) return <div className="kdLoader"><div className="kbSpinner" /></div>

  return (
    <div className="kbDetailPage">
      {/* Top Header */}
      <div className="kdTopBar">
        <div className="kdTopBarLeft">
          <Link href="/knowledge" className="kdTopBarBack"><ArrowLeft size={16} /></Link>
          <div className="kdTopBarIcon"><Database size={16} /></div>
          <div>
            <div className="kdTopBarTitle">{kb.name}</div>
            <div className="kdTopBarDesc">召回测试</div>
          </div>
        </div>
      </div>

      <div className="kdMainLayout">
        {/* Left Sidebar */}
        <div className="kdSidebar">
          <Link href={`/knowledge/${kbId}`} className="kdSidebarItem">
            <FileText size={16} /> 文档
          </Link>
          <Link href={`/knowledge/${kbId}/hit-testing`} className="kdSidebarItem active">
            <Target size={16} /> 召回测试
          </Link>
          <Link href={`/knowledge/${kbId}`} className="kdSidebarItem" onClick={e => { e.preventDefault(); window.location.href = `/knowledge/${kbId}` }}>
            <ArrowLeft size={16} style={{ transform: 'rotate(90deg)' }} /> 设置
          </Link>
        </div>

        {/* Main Content - Hit Testing */}
        <div className="kdHitTestLayout">
          {/* Left: Query Input */}
          <div className="kdHitTestInput">
            <div className="kdHitTestTitle">召回测试</div>
            <p className="kdHitTestDesc">根据给定的查询文本测试知识库的召回效果。</p>

            <div className="kdHitTestQueryBox">
              <div className="kdHitTestQueryHeader">
                <span>源文本</span>
                <span className="kdHitTestCharCount">{query.length}/2000</span>
              </div>
              <textarea
                className="kdHitTestTextarea"
                value={query}
                onChange={e => setQuery(e.target.value.slice(0, 2000))}
                placeholder="输入查询文本..."
                rows={8}
              />
              <div className="kdHitTestConfig">
                <div className="kdHitTestConfigItem">
                  <label>检索方法</label>
                  <select value={searchMethod} onChange={e => setSearchMethod(e.target.value)}>
                    <option value="hybrid_search">混合检索</option>
                    <option value="semantic_search">语义检索</option>
                    <option value="full_text_search">全文检索</option>
                    <option value="keyword_search">关键词检索</option>
                  </select>
                </div>
                <div className="kdHitTestConfigItem">
                  <label>Top K</label>
                  <input type="number" value={topK} onChange={e => setTopK(Number(e.target.value))} min={1} max={20} />
                </div>
                <div className="kdHitTestConfigItem">
                  <label>分数阈值</label>
                  <input type="number" value={scoreThreshold} onChange={e => setScoreThreshold(Number(e.target.value))} min={0} max={1} step={0.1} />
                </div>
              </div>
              <button className="kdBtn kdBtnPrimary kdHitTestBtn" onClick={doTest} disabled={loading || !query.trim()}>
                {loading ? <><Loader2 size={14} className="kdSpin" /> 测试中...</> : <><Search size={14} /> 测试</>}
              </button>
            </div>

            {/* Query Records */}
            <div className="kdHitTestRecords">
              <h4 className="kdHitTestRecordsTitle">记录</h4>
              {recordsLoading ? (
                <div className="kdLoader" style={{ minHeight: 100 }}><div className="kbSpinner" /></div>
              ) : records.length === 0 ? (
                <div className="kdEmpty" style={{ padding: 20 }}><p style={{ fontSize: 12 }}>暂无查询记录</p></div>
              ) : (
                <div className="kdRecordTable">
                  <div className="kdRecordRow kdRecordHeader">
                    <div className="kdRecordCol" style={{ flex: 1 }}>查询内容</div>
                    <div className="kdRecordCol" style={{ width: 100 }}>数据源</div>
                    <div className="kdRecordCol" style={{ width: 140 }}>时间</div>
                  </div>
                  {records.map(r => (
                    <div key={r.id} className="kdRecordRow kdRecordRowClickable" onClick={() => handleRecordClick(r)}>
                      <div className="kdRecordCol" style={{ flex: 1, fontSize: 12 }}>
                        <span className="kdRecordQuery">{r.content}</span>
                      </div>
                      <div className="kdRecordCol" style={{ width: 100, fontSize: 12, color: '#6b7280' }}>
                        <Search size={11} style={{ verticalAlign: -2, marginRight: 4 }} />
                        {r.source === 'test' ? 'Retrieval Test' : r.source}
                      </div>
                      <div className="kdRecordCol" style={{ width: 140, fontSize: 12, color: '#6b7280' }}>
                        {formatDateTime(r.created_at)}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Right: Results */}
          <div className="kdHitTestResults">
            <div className="kdHitTestResultsHeader">
              <span>{results.length} 个召回段落</span>
            </div>
            {results.length === 0 && !loading ? (
              <div className="kdEmpty" style={{ padding: 40 }}>
                <Target size={48} style={{ color: '#d1d5db' }} />
                <p style={{ color: '#9ca3af', marginTop: 12 }}>输入查询文本并点击「测试」查看召回结果</p>
              </div>
            ) : (
              <div className="kdHitTestResultsList">
                {results.map((r, i) => {
                  const isExpanded = expandedResults.has(i)
                  return (
                    <div key={i} className="kdHitTestResultItem" onClick={() => openChunkDetail(r, i)} style={{ cursor: 'pointer' }}>
                      <div className="kdHitTestResultHeader">
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <span className="kdHitTestResultChunk">段落 #{i + 1}</span>
                          <span className="kdHitTestResultTokens">{r.content.length} 字符</span>
                        </div>
                        <button className="kdHitTestExpandBtn" onClick={(e) => { e.stopPropagation(); toggleResult(i) }}>
                          {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                        </button>
                      </div>
                      <div className={`kdHitTestResultContent ${isExpanded ? '' : 'kdHitTestResultContentCollapsed'}`}>
                        {r.content}
                      </div>
                      <div className="kdHitTestResultMeta">
                        <div className="kdHitTestResultSource">
                          <FileText size={12} style={{ color: '#6366f1' }} />
                          <span className="kdHitTestDocLink">
                            {r.document_name}
                          </span>
                        </div>
                        <div className="kdHitTestResultTags">
                          <span className="kdHitTestTag">工作区</span>
                          {r.score > 0 && <span className="kdHitTestTag">分数: {r.score.toFixed(3)}</span>}
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 分块详情模态框 */}
      {chunkDetail && (
        <div className="kdChunkModal" onClick={closeChunkDetail}>
          <div className="kdChunkModalBox" onClick={e => e.stopPropagation()}>
            <div className="kdChunkModalHeader">
              <div>
                <h3 className="kdChunkModalTitle">段落详情</h3>
                <div className="kdChunkModalMeta">
                  <span className="kdChunkModalDoc">
                    <FileText size={12} />
                    {chunkDetail.document_name}
                  </span>
                  <span className="kdChunkModalCount">{chunkDetail.word_count} 字符</span>
                </div>
              </div>
              <button className="kdChunkModalClose" onClick={closeChunkDetail}>
                <XCircle size={20} />
              </button>
            </div>

            {/* 引用信息 */}
            <div className="kdChunkCitationInfo">
              {chunkDetail.page_number && (
                <div className="kdChunkCitationItem">
                  <MapPin size={13} />
                  <span>第 {chunkDetail.page_number} 页</span>
                </div>
              )}
              {chunkDetail.position_str && (
                <div className="kdChunkCitationItem">
                  <Quote size={13} />
                  <span>{chunkDetail.position_str}</span>
                </div>
              )}
              {chunkDetail.score !== undefined && chunkDetail.score > 0 && (
                <div className="kdChunkCitationItem">
                  <Hash size={13} />
                  <span>相关度: {(chunkDetail.score * 100).toFixed(1)}%</span>
                </div>
              )}
            </div>

            <div className="kdChunkModalContent">
              {chunkDetail.content}
            </div>

            {chunkDetail.keywords && chunkDetail.keywords.length > 0 && (
              <div className="kdChunkModalKeywords">
                <span className="kdChunkModalKeywordsLabel">关键词</span>
                <div className="kdChunkModalKeywordList">
                  {chunkDetail.keywords.map((k, i) => (
                    <span key={i} className="kdChunkModalKeyword">{k}</span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
