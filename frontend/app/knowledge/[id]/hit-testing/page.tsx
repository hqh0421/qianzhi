'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import { csrfHeaders } from '@/lib/api'
import {
  ArrowLeft, Database, Search, Target, FileText,
  XCircle, Loader2, ChevronDown, ChevronUp,
  Settings, Quote, MapPin, Hash, BarChart3,
} from 'lucide-react'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; indexing_technique: string;
  retrieval_config?: Record<string, any>;
}
interface RetrievalResult {
  content: string; score: number; document_id: string;
  document_name: string; metadata: Record<string, any>;
}

function renderResultContent(content: string) {
  if (/<table[\s>]/i.test(content)) {
    return <div className="htResultTable" dangerouslySetInnerHTML={{ __html: content }} />
  }
  return content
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
interface RerankModel {
  id: string;
  name: string;
  provider: string;
  model: string;
  is_default: boolean;
}

export default function HitTestingPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const kbId = params.id as string
  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [query, setQuery] = useState(searchParams.get('q') || '')
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState<RetrievalResult[]>([])

  // 检索配置
  const [searchMethod, setSearchMethod] = useState('hybrid_search')
  const [topK, setTopK] = useState(5)
  const [scoreThreshold, setScoreThreshold] = useState(0.2)
  const [scoreThresholdEnabled, setScoreThresholdEnabled] = useState(false)
  const [vectorSimilarityWeight, setVectorSimilarityWeight] = useState(0.3)

  // Rerank 配置
  const [rerankingEnabled, setRerankingEnabled] = useState(false)
  const [rerankModelId, setRerankModelId] = useState('')
  const [rerankModels, setRerankModels] = useState<RerankModel[]>([])
  const [vectorWeight, setVectorWeight] = useState(0.7)
  const [keywordWeight, setKeywordWeight] = useState(0.3)

  // 展开状态
  const [expandedResults, setExpandedResults] = useState<Set<number>>(new Set())
  const [chunkDetail, setChunkDetail] = useState<ChunkDetail | null>(null)

  function toggleResult(index: number) {
    setExpandedResults(prev => {
      const next = new Set(prev)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  function openChunkDetail(result: RetrievalResult, index: number) {
    const keywords = result.metadata?.keywords || []
    // 优先使用后端返回的 document_name，其次使用 metadata 中的 source
    const docName = result.document_name ||
                    result.metadata?.source ||
                    result.metadata?.document_name ||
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

  function closeChunkDetail() {
    setChunkDetail(null)
  }

  // 向量权重变化时自动调整关键词权重
  function handleVectorWeightChange(val: number) {
    setVectorWeight(val)
    setKeywordWeight(+(1 - val).toFixed(2))
  }

  const loadKb = useCallback(async () => {
    try { const r = await fetch(`/api/v1/knowledge-bases/${kbId}`); if (r.ok) {
      const d = await r.json(); setKb(d)
      const config = d.retrieval_config || {}
      setSearchMethod(config.retrieval_method || 'hybrid_search')
      setTopK(config.top_k || 5)
      setScoreThreshold(Number(config.score_threshold || 0))
      setScoreThresholdEnabled(Boolean(config.score_threshold_enabled))
      setVectorWeight(Number(config.vector_weight ?? 0.7))
      setKeywordWeight(Number(config.keyword_weight ?? 0.3))
      setRerankingEnabled(Boolean(config.reranking?.reranking_enabled))
      setRerankModelId(config.reranking?.reranking_model_id || '')
    } } catch {}
  }, [kbId])

  const loadRerankModels = useCallback(async () => {
    try {
      const r = await fetch('/api/v1/model/rerank-models')
      if (r.ok) {
        const d = await r.json()
        const models: RerankModel[] = d.models || []
        setRerankModels(models)
        // 自动选择默认模型
        const defaultModel = models.find(m => m.is_default)
        if (defaultModel) {
          setRerankModelId(defaultModel.id)
        }
      }
    } catch {}
  }, [])

  useEffect(() => { loadKb(); loadRerankModels() }, [loadKb, loadRerankModels])

  async function doTest() {
    if (!query.trim()) return
    setLoading(true)
    try {
      const body: any = {
        query,
        search_method: searchMethod,
        top_k: topK,
        score_threshold: scoreThresholdEnabled ? scoreThreshold : 0.0,
        score_threshold_enabled: scoreThresholdEnabled,
      }
      if (rerankingEnabled) {
        // 根据是否有模型 ID 自动判断重排模式
        const mode = rerankModelId ? 'reranking_model' : 'weighted_score'
        body.reranking_config = {
          reranking_enabled: true,
          reranking_mode: mode,
          vector_weight: vectorWeight,
          keyword_weight: keywordWeight,
          reranking_model_id: rerankModelId,
        }
      }
      const r = await fetch(`/api/knowledge/${kbId}/retrieve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
        body: JSON.stringify(body),
      })
      const d = await r.json()
      setResults(d.results || [])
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
          <Link href={`/knowledge/${kbId}/statistics`} className="kdSidebarItem">
            <BarChart3 size={16} /> 查询统计
          </Link>
          <Link href={`/knowledge/${kbId}?tab=settings`} className="kdSidebarItem">
            <Settings size={16} /> 设置
          </Link>
        </div>

        {/* Main Content - Hit Testing */}
        <div className="htMainLayout">
          {/* Left: Query + Settings */}
          <div className="htLeftPanel">
            {/* Query Input Section */}
            <div className="htQuerySection">
              <textarea
                className="htTextarea"
                value={query}
                onChange={e => setQuery(e.target.value.slice(0, 2000))}
                placeholder="输入查询文本，测试知识库的召回效果..."
                rows={6}
              />
              <div className="htQueryFooter">
                <span className="htCharCount">{query.length}/2000</span>
                <button className="htTestBtn" onClick={doTest} disabled={loading || !query.trim()}>
                  {loading ? <><Loader2 size={14} className="kdSpin" /> 测试中...</> : <><Search size={14} /> 开始测试</>}
                </button>
              </div>
            </div>

            {/* Test Settings Section */}
            <div className="htSettingsSection">
              <div className="htSectionHeader">
                <h3 className="htSectionTitle">测试设置</h3>
              </div>
              <div className="htSectionContent">
                {/* 相似度阈值 */}
                <div className="htSettingGroup">
                  <div className="htSettingLabelRow">
                    <label className="htSettingLabel">相似度阈值</label>
                    <label className="htToggleSwitch">
                      <input
                        type="checkbox"
                        checked={scoreThresholdEnabled}
                        onChange={e => setScoreThresholdEnabled(e.target.checked)}
                      />
                      <span className="htToggleSlider"></span>
                    </label>
                  </div>
                  {scoreThresholdEnabled && (
                    <div className="htSliderRow">
                      <input
                        type="range"
                        className="htSlider"
                        min={0} max={1} step={0.01}
                        value={scoreThreshold}
                        onChange={e => setScoreThreshold(Number(e.target.value))}
                      />
                      <span className="htSliderValue">{scoreThreshold.toFixed(2)}</span>
                    </div>
                  )}
                </div>

                {/* 向量相似度权重 */}
                <div className="htSettingGroup">
                  <label className="htSettingLabel">向量相似度权重</label>
                  <div className="htWeightRow">
                    <div className="htWeightLabels">
                      <span className="htWeightLabel">vector</span>
                      <span className="htWeightValue">{vectorWeight.toFixed(2)}</span>
                    </div>
                    <div className="htWeightLabels">
                      <span className="htWeightLabel">full-text</span>
                      <span className="htWeightValue">{keywordWeight.toFixed(2)}</span>
                    </div>
                  </div>
                  <div className="htSliderRow">
                    <input
                      type="range"
                      className="htSlider"
                      min={0} max={1} step={0.01}
                      value={vectorWeight}
                      onChange={e => handleVectorWeightChange(Number(e.target.value))}
                    />
                  </div>
                </div>

                {/* Rerank 模型 */}
                <div className="htSettingGroup">
                  <div className="htSettingLabelRow">
                    <label className="htSettingLabel">Rerank 模型</label>
                    <label className="htToggleSwitch">
                      <input
                        type="checkbox"
                        checked={rerankingEnabled}
                        onChange={e => setRerankingEnabled(e.target.checked)}
                      />
                      <span className="htToggleSlider"></span>
                    </label>
                  </div>
                  {rerankingEnabled && (
                    <div className="htRerankConfig">
                      <div className="htFormField">
                        <label>选择模型</label>
                        <select
                          value={rerankModelId}
                          onChange={e => setRerankModelId(e.target.value)}
                        >
                          {rerankModels.length === 0 ? (
                            <option value="">暂无可用模型</option>
                          ) : (
                            rerankModels.map(m => (
                              <option key={m.id} value={m.id}>
                                {m.name} {m.is_default ? '(默认)' : ''}
                              </option>
                            ))
                          )}
                        </select>
                      </div>
                    </div>
                  )}
                </div>

                {/* Top K */}
                <div className="htSettingGroup">
                  <label className="htSettingLabel">Top K</label>
                  <div className="htSliderRow">
                    <input
                      type="range"
                      className="htSlider"
                      min={1} max={20} step={1}
                      value={topK}
                      onChange={e => setTopK(Number(e.target.value))}
                    />
                    <span className="htSliderValue">{topK}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Right: Results */}
          <div className="htRightPanel">
            <div className="htResultsHeader">
              <span className="htResultsTitle">测试结果</span>
              <span className="htResultsCount">共 {results.length} 条</span>
            </div>
            {results.length === 0 && !loading ? (
              <div className="kdEmpty">
                <Target size={56} style={{ color: '#e5e7eb' }} />
                <p style={{ color: '#9ca3af', marginTop: 16, fontSize: 14 }}>输入查询文本并点击「开始测试」查看召回结果</p>
              </div>
            ) : (
              <div className="htResultsList">
                {results.map((r, i) => {
                  const isExpanded = expandedResults.has(i)
                  const hitChildId = r.metadata?.child_chunks?.[0]?.doc_id || (r.metadata?.chunk_type === 'child' ? r.metadata?.doc_id : '')
                  const hitChildren = r.metadata?.child_chunks || []
                  return (
                    <div key={i} className="htResultCard" onClick={() => openChunkDetail(r, i)} style={{ cursor: 'pointer' }}>
                      {/* 相似度信息 */}
                      <div className="htResultSimilarity">
                        <span className="htSimScore">{(r.score * 100).toFixed(1)}%</span>
                        <span className="htSimLabel">相似度</span>
                      </div>
                      {/* 内容 */}
                      <div className={`htResultContent ${isExpanded ? '' : 'htResultContentCollapsed'}`}>
                        {renderResultContent(r.content)}
                      </div>
                      {hitChildren.length > 0 && <div className="htChildHits">
                        <div className="htChildHitsTitle">命中的子块（检索命中点）· 返回以下父块上下文</div>
                        {hitChildren.map((child: any, childIndex: number) => <div className="htChildHit" key={child.doc_id || childIndex}>
                          <span className="htChildHitBadge">子块 #{childIndex + 1}</span><span className="htChildHitText">{child.content}</span><span className="htChildHitScore">{(Number(child.score || 0) * 100).toFixed(1)}%</span>
                        </div>)}
                      </div>}
                      {/* 元信息 */}
                      <div className="htResultMeta">
                        <div className="htResultSource">
                          <FileText size={12} style={{ color: '#6366f1' }} />
                          <span className="htDocName">{r.document_name}</span>
                        </div>
                        {r.document_id && hitChildId && <Link href={`/knowledge/${kbId}/documents/${r.document_id}?highlight=${hitChildId}&hitCount=${r.metadata?.child_chunks?.length || 1}`} onClick={e => e.stopPropagation()} style={{ fontSize: 11, color: '#2563eb' }}>定位命中块</Link>}
                        <button className="htExpandBtn" onClick={(e) => { e.stopPropagation(); toggleResult(i) }}>
                          {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                        </button>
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
