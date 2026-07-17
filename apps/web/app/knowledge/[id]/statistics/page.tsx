'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { useParams } from 'next/navigation'
import {
  ArrowLeft, Database, Target, FileText, Settings, Search,
  TrendingUp, BarChart3, Clock, PieChart, Loader2, Eye,
} from 'lucide-react'
import { formatDateTime } from '@/lib/datetime'
import '../page.css'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; indexing_technique: string;
}

interface QueryStats {
  total_queries: number;
  avg_hit_count: number;
  queries_by_source: Record<string, number>;
  top_queries: Array<{ query: string; count: number }>;
}

interface QueryRecord {
  id: string; content: string; source: string; created_at: string; hit_count: number;
  retrieval_config?: { vector_weight?: number; keyword_weight?: number; reranking_enabled?: boolean; reranking_model?: string; top_k?: number };
}

export default function QueryStatisticsPage() {
  const params = useParams()
  const kbId = params.id as string
  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [tab, setTab] = useState<'statistics' | 'records'>('statistics')

  const [stats, setStats] = useState<QueryStats | null>(null)
  const [statsLoading, setStatsLoading] = useState(true)

  const [records, setRecords] = useState<QueryRecord[]>([])
  const [recordsLoading, setRecordsLoading] = useState(false)
  const [recordsPage, setRecordsPage] = useState(1)
  const [recordsTotal, setRecordsTotal] = useState(0)

  function handleRecordClick(content: string) {
    window.location.href = `/knowledge/${kbId}/hit-testing?q=${encodeURIComponent(content)}`
  }

  const loadKb = useCallback(async () => {
    try { const r = await fetch(`/api/v1/knowledge-bases/${kbId}`); if (r.ok) { const d = await r.json(); setKb(d) } } catch {}
  }, [kbId])

  const loadStats = useCallback(async () => {
    setStatsLoading(true)
    try {
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}/queries/statistics`)
      if (r.ok) { const d = await r.json(); setStats(d) }
    } catch {} finally {
      setStatsLoading(false)
    }
  }, [kbId])

  const loadRecords = useCallback(async (page = 1) => {
    setRecordsLoading(true)
    try {
      const r = await fetch(`/api/v1/knowledge-bases/${kbId}/queries?page=${page}&page_size=20`)
      const d = await r.json()
      setRecords(d.items || [])
      setRecordsTotal(d.total || 0)
      setRecordsPage(page)
    } catch {} finally {
      setRecordsLoading(false)
    }
  }, [kbId])

  useEffect(() => { loadKb(); loadStats(); loadRecords() }, [loadKb, loadStats, loadRecords])

  function formatNum(n: number): string {
    if (n >= 10000) return `${(n / 10000).toFixed(1)}w`
    if (n >= 1000) return `${(n / 1000).toFixed(1)}k`
    return n.toString()
  }

  function sourceColor(source: string): string {
    const colors: Record<string, string> = {
      test: '#6366f1',
      api: '#10b981',
      workflow: '#f59e0b',
    }
    return colors[source] || '#6b7280'
  }

  if (!kb) return <div className="kdLoader"><div className="kbSpinner" /></div>

  return (
    <div className="kbDetailPage">
      <div className="kdTopBar">
        <div className="kdTopBarLeft">
          <Link href="/knowledge" className="kdTopBarBack"><ArrowLeft size={16} /></Link>
          <div className="kdTopBarIcon"><Database size={16} /></div>
          <div>
            <div className="kdTopBarTitle">{kb.name}</div>
            <div className="kdTopBarDesc">查询统计</div>
          </div>
        </div>
      </div>

      <div className="kdMainLayout">
        <div className="kdSidebar">
          <Link href={`/knowledge/${kbId}`} className="kdSidebarItem">
            <FileText size={16} /> 文档
          </Link>
          <Link href={`/knowledge/${kbId}/hit-testing`} className="kdSidebarItem">
            <Target size={16} /> 召回测试
          </Link>
          <Link href={`/knowledge/${kbId}/statistics`} className="kdSidebarItem active">
            <BarChart3 size={16} /> 查询统计
          </Link>
          <Link href={`/knowledge/${kbId}?tab=settings`} className="kdSidebarItem">
            <Settings size={16} /> 设置
          </Link>
        </div>

        <div className="kdStatContent">
          <div className="kdStatPage">
          {/* 统一 Tab 栏 */}
          <div className="kdStatToolbar">
            <div className="kdStatTabs">
              <button
                className={`kdStatTab ${tab === 'statistics' ? 'active' : ''}`}
                onClick={() => setTab('statistics')}
              >
                <TrendingUp size={14} /> 统计概览
              </button>
              <button
                className={`kdStatTab ${tab === 'records' ? 'active' : ''}`}
                onClick={() => setTab('records')}
              >
                <Clock size={14} /> 查询记录
              </button>
            </div>
          </div>

          {/* 统计概览 */}
          {tab === 'statistics' && (
            <>
              {statsLoading ? (
                <div className="kdLoader" style={{ minHeight: 300 }}><Loader2 size={24} className="kdSpin" /></div>
              ) : stats ? (
                <>
                  <div className="kdStatCards">
                    <div className="kdStatCard">
                      <div>
                        <div className="kdStatCardLabel">总查询次数</div>
                        <div className="kdStatCardValue">{formatNum(stats.total_queries)}</div>
                      </div>
                      <div className="kdStatCardRight" style={{ background: '#eef2ff' }}>
                        <Search size={18} style={{ color: '#6366f1' }} />
                      </div>
                    </div>
                    <div className="kdStatCard">
                      <div>
                        <div className="kdStatCardLabel">平均命中数</div>
                        <div className="kdStatCardValue">{stats.avg_hit_count?.toFixed(1) ?? '0.0'}</div>
                      </div>
                      <div className="kdStatCardRight" style={{ background: '#f0f9ff' }}>
                        <Target size={18} style={{ color: '#0284c7' }} />
                      </div>
                    </div>
                    <div className="kdStatCard">
                      <div>
                        <div className="kdStatCardLabel">数据源数</div>
                        <div className="kdStatCardValue">{Object.keys(stats.queries_by_source ?? {}).length}</div>
                      </div>
                      <div className="kdStatCardRight" style={{ background: '#f0fdf4' }}>
                        <Eye size={18} style={{ color: '#16a34a' }} />
                      </div>
                    </div>
                  </div>

                  <div className="kdStatGrid">
                    <div className="kdStatPanel">
                      <div className="kdStatPanelTitle">
                        <TrendingUp size={16} /> 热门查询 TOP 10
                      </div>
                      {(stats.top_queries?.length ?? 0) === 0 ? (
                        <div className="kdStatEmpty">暂无查询数据</div>
                      ) : (
                        <div className="kdTopQueryList">
                          {stats.top_queries.map((q, i) => (
                            <div key={i} className="kdTopQueryItem">
                              <div className="kdTopQueryRank">{i + 1}</div>
                              <div className="kdTopQueryContent" onClick={() => handleRecordClick(q.query)}>
                                {q.query}
                              </div>
                              <div className="kdTopQueryCount">{q.count}</div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="kdStatPanel">
                      <div className="kdStatPanelTitle">
                        <PieChart size={16} /> 来源分布
                      </div>
                      {Object.keys(stats.queries_by_source ?? {}).length === 0 ? (
                        <div className="kdStatEmpty">暂无数据</div>
                      ) : (
                        <div className="kdSourceList">
                          {Object.entries(stats.queries_by_source)
                            .sort((a, b) => b[1] - a[1])
                            .map(([source, count]) => {
                              const pct = stats.total_queries > 0
                                ? ((count / stats.total_queries) * 100).toFixed(1)
                                : '0'
                              return (
                                <div key={source} className="kdSourceItem">
                                  <div className="kdSourceInfo">
                                    <div className="kdSourceDot" style={{ background: sourceColor(source) }} />
                                    <span className="kdSourceName">
                                      {source === 'test' ? '召回测试' : source === 'api' ? 'API 调用' : source === 'workflow' ? '工作流' : source}
                                    </span>
                                  </div>
                                  <div className="kdSourceBar">
                                    <div className="kdSourceBarFill" style={{ width: `${pct}%`, background: sourceColor(source) }} />
                                  </div>
                                  <div className="kdSourceCount">
                                    {count} <span className="kdSourcePct">({pct}%)</span>
                                  </div>
                                </div>
                              )
                            })}
                        </div>
                      )}
                    </div>
                  </div>
                </>
              ) : (
                <div className="kdEmpty" style={{ padding: 40 }}>
                  <BarChart3 size={48} style={{ color: '#d1d5db' }} />
                  <p style={{ color: '#9ca3af', marginTop: 12 }}>暂无统计数据</p>
                </div>
              )}
            </>
          )}

          {/* 查询记录 */}
          {tab === 'records' && (
            <>
              {recordsLoading ? (
                <div className="kdLoader" style={{ minHeight: 200 }}><Loader2 size={24} className="kdSpin" /></div>
              ) : records.length === 0 ? (
                <div className="kdStatPanel">
                  <div className="kdStatEmpty">
                    <Clock size={32} style={{ color: '#d1d5db' }} />
                    <span>暂无查询记录</span>
                  </div>
                </div>
              ) : (
                <>
                  <div className="kdRecordTable">
                    <div className="kdRecordRow kdRecordHeader">
                      <div className="kdRecordCol kdRecordIdx">#</div>
                      <div className="kdRecordCol kdRecordQueryCol">查询内容</div>
                      <div className="kdRecordCol kdRecordConfigCol">检索设置</div>
                      <div className="kdRecordCol kdRecordHitsCol">命中数</div>
                      <div className="kdRecordCol kdRecordSourceCol">数据源</div>
                      <div className="kdRecordCol kdRecordTimeCol">时间</div>
                      <div className="kdRecordCol kdRecordActionCol">操作</div>
                    </div>
                    {records.map((r, i) => (
                      <div key={r.id} className="kdRecordRow">
                        <div className="kdRecordCol kdRecordIdx">{(recordsPage - 1) * 20 + i + 1}</div>
                        <div className="kdRecordCol kdRecordQueryCol">
                          <span className="kdRecordQuery" onClick={() => handleRecordClick(r.content)}>
                            {r.content}
                          </span>
                        </div>
                        <div className="kdRecordCol kdRecordConfigCol">
                          {r.retrieval_config ? (
                            <div className="kdRecordConfig" title={`向量 ${Number(r.retrieval_config.vector_weight ?? 0.7).toFixed(2)}；关键词 ${Number(r.retrieval_config.keyword_weight ?? 0.3).toFixed(2)}；Top K ${r.retrieval_config.top_k ?? 5}；重排：${r.retrieval_config.reranking_enabled ? (r.retrieval_config.reranking_model || '加权重排') : '未启用'}`}>
                              <span>向量 {Number(r.retrieval_config.vector_weight ?? 0.7).toFixed(2)}</span>
                              <span>关键词 {Number(r.retrieval_config.keyword_weight ?? 0.3).toFixed(2)}</span>
                              <span>Top K {r.retrieval_config.top_k ?? 5}</span>
                              <span>{r.retrieval_config.reranking_enabled ? `重排：${r.retrieval_config.reranking_model || '加权重排'}` : '未重排'}</span>
                            </div>
                          ) : <span className="kdRecordConfigEmpty">默认设置</span>}
                        </div>
                        <div className="kdRecordCol kdRecordHitsCol">
                          <span className="kdRecordHits">{r.hit_count || 0}</span>
                        </div>
                        <div className="kdRecordCol kdRecordSourceCol">
                          <div className="kdSourceBadge">
                            <div className="kdSourceBadgeDot" style={{ background: sourceColor(r.source) }} />
                            {r.source === 'test' ? '召回测试' : r.source === 'api' ? 'API' : r.source}
                          </div>
                        </div>
                        <div className="kdRecordCol kdRecordTimeCol">
                          {formatDateTime(r.created_at)}
                        </div>
                        <div className="kdRecordCol kdRecordActionCol">
                          <button className="kdRecordAction" onClick={() => handleRecordClick(r.content)} title="重新查询">
                            <Search size={14} />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>

                  {recordsTotal > 20 && (
                    <div className="kdPagination">
                      <button
                        className="kdPaginationBtn"
                        disabled={recordsPage <= 1}
                        onClick={() => loadRecords(recordsPage - 1)}
                      >
                        上一页
                      </button>
                      <span className="kdPaginationInfo">
                        {recordsPage} / {Math.ceil(recordsTotal / 20)} ({recordsTotal} 条)
                      </span>
                      <button
                        className="kdPaginationBtn"
                        disabled={recordsPage * 20 >= recordsTotal}
                        onClick={() => loadRecords(recordsPage + 1)}
                      >
                        下一页
                      </button>
                    </div>
                  )}
                </>
              )}
            </>
          )}
          </div>
        </div>
      </div>
    </div>
  )
}
