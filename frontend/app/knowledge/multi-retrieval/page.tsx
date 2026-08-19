'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { csrfHeaders } from '@/lib/api'
import {
  ArrowLeft, Database, Search, Layers, FileText,
  CheckCircle2, Loader2, ChevronDown, ChevronUp, X,
  Plus, Settings, BarChart3, Eye, Target,
} from 'lucide-react'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; indexing_technique: string;
  enabled: boolean;
}

interface RetrievalResult {
  content: string; score: number; document_id: string;
  document_name: string; metadata: Record<string, any>;
  source_kb_id?: string;
  source_kb_name?: string;
}

export default function MultiRetrievalPage() {
  const [kbs, setKbs] = useState<KnowledgeBase[]>([])
  const [kbsLoading, setKbsLoading] = useState(true)

  // 选中的知识库
  const [selectedKbs, setSelectedKbs] = useState<string[]>([])
  const [selectAll, setSelectAll] = useState(false)

  // 查询
  const [query, setQuery] = useState('')
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState<RetrievalResult[]>([])
  const [searchMethod, setSearchMethod] = useState('hybrid_search')
  const [topK, setTopK] = useState(5)
  const [scoreThreshold, setScoreThreshold] = useState(0.0)

  // 展开状态
  const [expandedResults, setExpandedResults] = useState<Set<number>>(new Set())

  // 分块详情
  const [chunkDetail, setChunkDetail] = useState<RetrievalResult | null>(null)

  const loadKbs = useCallback(async () => {
    setKbsLoading(true)
    try {
      const r = await fetch('/api/v1/knowledge-bases')
      const d = await r.json()
      setKbs(d.items || [])
    } catch {} finally {
      setKbsLoading(false)
    }
  }, [])

  useEffect(() => { loadKbs() }, [loadKbs])

  function toggleKb(id: string) {
    setSelectedKbs(prev =>
      prev.includes(id) ? prev.filter(k => k !== id) : [...prev, id]
    )
  }

  function handleSelectAll() {
    if (selectAll) {
      setSelectedKbs([])
    } else {
      setSelectedKbs(kbs.map(kb => kb.id))
    }
    setSelectAll(!selectAll)
  }

  function toggleResult(index: number) {
    setExpandedResults(prev => {
      const next = new Set(prev)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  async function doTest() {
    if (!query.trim() || selectedKbs.length === 0) return
    setLoading(true)
    try {
      // 并行检索各知识库
      const promises = selectedKbs.map(async (kbId) => {
        try {
          const r = await fetch(`/api/v1/knowledge-bases/${kbId}/retrieve`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
            body: JSON.stringify({
              query,
              search_method: searchMethod,
              top_k: topK,
              score_threshold: scoreThreshold,
            }),
          })
          const d = await r.json()
          const kb = kbs.find(k => k.id === kbId)
          return (d.results || []).map((res: any) => ({
            ...res,
            source_kb_id: kbId,
            source_kb_name: kb?.name || kbId,
          }))
        } catch {
          return []
        }
      })

      const allResults = await Promise.all(promises)
      let flatResults = allResults.flat()

      // 去重
      const seen = new Set<string>()
      flatResults = flatResults.filter(r => {
        const key = `${r.source_kb_id}:${r.document_id}`
        if (seen.has(key)) return false
        seen.add(key)
        return true
      })

      // 按分数排序
      flatResults.sort((a, b) => b.score - a.score)

      // 按知识库打散
      const grouped: Record<string, RetrievalResult[]> = {}
      for (const r of flatResults) {
        const kbName = r.source_kb_name || 'unknown'
        if (!grouped[kbName]) grouped[kbName] = []
        grouped[kbName].push(r)
      }

      const shuffled: RetrievalResult[] = []
      const kbNames = Object.keys(grouped)
      let maxLen = 0
      for (const name of kbNames) {
        maxLen = Math.max(maxLen, grouped[name].length)
      }
      for (let i = 0; i < maxLen; i++) {
        for (const name of kbNames) {
          if (i < grouped[name].length) {
            shuffled.push(grouped[name][i])
          }
        }
      }

      setResults(shuffled.slice(0, topK))
    } catch {
      setResults([])
    } finally {
      setLoading(false)
    }
  }

  function getKbColor(kbName: string): string {
    const colors = [
      '#6366f1', '#10b981', '#f59e0b', '#ef4444',
      '#8b5cf6', '#06b6d4', '#ec4899', '#84cc16',
    ]
    let hash = 0
    for (let i = 0; i < kbName.length; i++) {
      hash = kbName.charCodeAt(i) + ((hash << 5) - hash)
    }
    return colors[Math.abs(hash) % colors.length]
  }

  return (
    <div className="kbDetailPage">
      {/* Top Header */}
      <div className="kdTopBar">
        <div className="kdTopBarLeft">
          <Link href="/knowledge" className="kdTopBarBack"><ArrowLeft size={16} /></Link>
          <div className="kdTopBarIcon"><Layers size={16} /></div>
          <div>
            <div className="kdTopBarTitle">多知识库检索</div>
            <div className="kdTopBarDesc">同时检索多个知识库并合并结果</div>
          </div>
        </div>
      </div>

      <div className="kdMainLayout">
        {/* Left Sidebar */}
        <div className="kdSidebar">
          <Link href="/knowledge" className="kdSidebarItem">
            <Database size={16} /> 知识库列表
          </Link>
          <Link href="/knowledge/multi-retrieval" className="kdSidebarItem active">
            <Layers size={16} /> 多库检索
          </Link>
        </div>

        {/* Main Content */}
        <div className="kdMultiRetContent">
          <div className="kdMultiRetLayout">
            {/* Left: KB Selection + Query */}
            <div className="kdMultiRetLeft">
              {/* KB Selection */}
              <div className="kdMultiRetKbSelector">
                <div className="kdMultiRetKbHeader">
                  <span>选择知识库</span>
                  <div className="kdMultiRetKbActions">
                    <button
                      className="kdMultiRetSelectAll"
                      onClick={handleSelectAll}
                    >
                      {selectAll ? '取消全选' : '全选'}
                    </button>
                    <span className="kdMultiRetKbCount">
                      {selectedKbs.length}/{kbs.length}
                    </span>
                  </div>
                </div>

                {kbsLoading ? (
                  <div className="kdLoader" style={{ minHeight: 80 }}>
                    <Loader2 size={16} className="kdSpin" />
                  </div>
                ) : kbs.length === 0 ? (
                  <div className="kdStatEmpty">暂无知识库</div>
                ) : (
                  <div className="kdMultiRetKbList">
                    {kbs.map(kb => (
                      <div
                        key={kb.id}
                        className={`kdMultiRetKbItem ${selectedKbs.includes(kb.id) ? 'selected' : ''}`}
                        onClick={() => toggleKb(kb.id)}
                      >
                        <input
                          type="checkbox"
                          className="kdCheckbox"
                          checked={selectedKbs.includes(kb.id)}
                          onChange={() => {}}
                        />
                        <div className="kdMultiRetKbInfo">
                          <div className="kdMultiRetKbName">{kb.name}</div>
                          <div className="kdMultiRetKbDesc">
                            {kb.embedding_model || '未配置模型'}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Query Input */}
              <div className="kdHitTestQueryBox">
                <div className="kdHitTestQueryHeader">
                  <span>查询文本</span>
                  <span className="kdHitTestCharCount">{query.length}/2000</span>
                </div>
                <textarea
                  className="kdHitTestTextarea"
                  value={query}
                  onChange={e => setQuery(e.target.value.slice(0, 2000))}
                  placeholder="输入查询文本，同时检索选中的知识库..."
                  rows={6}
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
                <button
                  className="kdBtn kdBtnPrimary kdHitTestBtn"
                  onClick={doTest}
                  disabled={loading || !query.trim() || selectedKbs.length === 0}
                >
                  {loading ? <><Loader2 size={14} className="kdSpin" /> 检索中...</> : <><Layers size={14} /> 检索所有知识库</>}
                </button>
              </div>
            </div>

            {/* Right: Results */}
            <div className="kdHitTestResults">
              <div className="kdHitTestResultsHeader">
                <span>{results.length} 个召回段落</span>
              </div>
              {results.length === 0 && !loading ? (
                <div className="kdEmpty" style={{ padding: 40 }}>
                  <Layers size={48} style={{ color: '#d1d5db' }} />
                  <p style={{ color: '#9ca3af', marginTop: 12 }}>选择知识库并输入查询文本</p>
                </div>
              ) : (
                <div className="kdHitTestResultsList">
                  {results.map((r, i) => {
                    const isExpanded = expandedResults.has(i)
                    return (
                      <div
                        key={i}
                        className="kdHitTestResultItem"
                        onClick={() => setChunkDetail(r)}
                        style={{ cursor: 'pointer' }}
                      >
                        <div className="kdHitTestResultHeader">
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            <span className="kdHitTestResultChunk">段落 #{i + 1}</span>
                            <span
                              className="kdMultiRetKbTag"
                              style={{ background: getKbColor(r.source_kb_name || '') }}
                            >
                              {r.source_kb_name}
                            </span>
                          </div>
                          <button
                            className="kdHitTestExpandBtn"
                            onClick={(e) => { e.stopPropagation(); toggleResult(i) }}
                          >
                            {isExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                          </button>
                        </div>
                        <div className={`kdHitTestResultContent ${isExpanded ? '' : 'kdHitTestResultContentCollapsed'}`}>
                          {r.content}
                        </div>
                        <div className="kdHitTestResultMeta">
                          <div className="kdHitTestResultSource">
                            <FileText size={12} style={{ color: '#6366f1' }} />
                            <span>{r.document_name}</span>
                          </div>
                          <div className="kdHitTestResultTags">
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
      </div>

      {/* 分块详情模态框 */}
      {chunkDetail && (
        <div className="kdChunkModal" onClick={() => setChunkDetail(null)}>
          <div className="kdChunkModalBox" onClick={e => e.stopPropagation()}>
            <div className="kdChunkModalHeader">
              <div>
                <h3 className="kdChunkModalTitle">段落详情</h3>
                <div className="kdChunkModalMeta">
                  <span className="kdChunkModalKbTag" style={{ borderColor: getKbColor(chunkDetail.source_kb_name || '') }}>
                    {chunkDetail.source_kb_name}
                  </span>
                  <span className="kdChunkModalDoc">
                    <FileText size={12} />
                    {chunkDetail.document_name}
                  </span>
                </div>
              </div>
              <button className="kdChunkModalClose" onClick={() => setChunkDetail(null)}>
                <X size={20} />
              </button>
            </div>
            <div className="kdChunkModalContent">{chunkDetail.content}</div>
          </div>
        </div>
      )}
    </div>
  )
}
