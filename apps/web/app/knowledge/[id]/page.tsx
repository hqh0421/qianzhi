'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { useParams } from 'next/navigation'
import {
  ArrowLeft, Database, FileText, Upload, Plus, Trash2,
  CheckCircle2, XCircle, Clock, Search, Eye,
  Settings, Loader2, FileDown, Target, MoreHorizontal,
  RefreshCw,
} from 'lucide-react'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; indexing_technique: string;
  enabled: boolean; retrieval_config: Record<string, any>;
}
interface Doc {
  id: string; name: string; source_type: string; status: string;
  word_count: number; token_count: number; hit_count: number;
  error_message: string; enabled: boolean; created_at: string; path: string;
}
interface Seg { id: string; content: string; token_count: number; hit_count: number; enabled: boolean; position: number; created_at: string; }
type Tab = 'documents' | 'hitTesting' | 'settings'

export default function KnowledgeDetailPage() {
  const params = useParams()
  const kbId = params.id as string
  const [kb, setKb] = useState<KnowledgeBase | null>(null)
  const [docs, setDocs] = useState<Doc[]>([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [tab, setTab] = useState<Tab>('documents')
  const [selDoc, setSelDoc] = useState<Doc | null>(null)
  const [segs, setSegs] = useState<Seg[]>([])
  const [segsLoading, setSegsLoading] = useState(false)
  const [showManual, setShowManual] = useState(false)
  const [manualName, setManualName] = useState('')
  const [manualContent, setManualContent] = useState('')
  const [kbName, setKbName] = useState('')
  const [kbDesc, setKbDesc] = useState('')
  const [saving, setSaving] = useState(false)
  const [polling, setPolling] = useState(false)
  const [docPage, setDocPage] = useState(1)
  const [docTotal, setDocTotal] = useState(0)

  // Reindex
  const [reindexing, setReindexing] = useState(false)
  const [reindexResult, setReindexResult] = useState<{ ok: boolean; reindexed?: number; total?: number; error?: string } | null>(null)

  const loadKb = useCallback(async () => {
    try { const r = await fetch(`/api/knowledge/${kbId}`); if (r.ok) { const d = await r.json(); setKb(d); setKbName(d.name); setKbDesc(d.description) } } catch {}
  }, [kbId])
  const loadDocs = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    try {
      const r = await fetch(`/api/knowledge/${kbId}/documents`, { cache: 'no-store' })
      const d = await r.json()
      setDocs(d.items || [])
      setDocTotal(d.total || 0)
    } catch {} finally {
      if (!silent) setLoading(false)
    }
  }, [kbId])

  useEffect(() => { loadKb(); loadDocs() }, [loadKb, loadDocs])

  useEffect(() => {
    const shouldPoll = docs.some(doc => doc.status === 'pending' || doc.status === 'processing')
    setPolling(shouldPoll)
    if (!shouldPoll) return
    const timer = window.setInterval(() => { loadDocs(true) }, 2000)
    return () => window.clearInterval(timer)
  }, [docs, loadDocs])

  async function uploadFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]; if (!file) return
    setUploading(true)
    try { const fd = new FormData(); fd.append('file', file); await fetch(`/api/knowledge/${kbId}/documents`, { method: 'POST', body: fd }); await loadDocs(true) }
    finally { setUploading(false); e.target.value = '' }
  }

  async function addManual() {
    if (!manualName.trim() || !manualContent.trim()) return
    await fetch(`/api/knowledge/${kbId}/documents/manual`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: manualName, content: manualContent }),
    })
    setShowManual(false); setManualName(''); setManualContent(''); await loadDocs(true)
  }

  async function delDoc(id: string) {
    if (!confirm('确定删除该文档？')) return
    await fetch(`/api/knowledge/${kbId}/documents/${id}`, { method: 'DELETE' })
    await loadDocs(true)
  }

  async function viewSegs(doc: Doc) {
    setSelDoc(doc); setSegsLoading(true)
    try { const r = await fetch(`/api/knowledge/documents/${doc.id}/segments`); const d = await r.json(); setSegs(d.items || []) }
    catch { setSegs([]) } finally { setSegsLoading(false) }
  }

  function downloadFile(doc: Doc) {
    window.open(`/api/knowledge/${kbId}/documents/${doc.id}/download`, '_blank')
  }

  async function saveSettings() {
    setSaving(true)
    try { await fetch(`/api/knowledge/${kbId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: kbName, description: kbDesc }) }); loadKb() }
    finally { setSaving(false) }
  }

  async function reindexAll() {
    if (!confirm('确定要重新索引所有文档吗？这将删除旧的向量数据并重新生成。')) return
    setReindexing(true)
    setReindexResult(null)
    try {
      const res = await fetch(`/api/knowledge/${kbId}/reindex-all`, { method: 'POST' })
      const data = await res.json()
      if (res.ok) {
        setReindexResult({ ok: true, reindexed: data.reindexed, total: data.total })
      } else {
        setReindexResult({ ok: false, error: data.error || '重新索引失败' })
      }
    } catch {
      setReindexResult({ ok: false, error: '网络错误' })
    } finally {
      setReindexing(false)
    }
  }

  function badge(s: string) {
    if (s === 'completed') return <span className="kdBadge kdBadgeDone"><CheckCircle2 size={11} /> 可用</span>
    if (s === 'processing') return <span className="kdBadge kdBadgeProcessing"><RefreshCw size={11} /> 处理中</span>
    if (s === 'pending') return <span className="kdBadge kdBadgePending"><Clock size={11} /> 等待中</span>
    if (s === 'error') return <span className="kdBadge kdBadgeError"><XCircle size={11} /> 错误</span>
    return <span>{s}</span>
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
            <div className="kdTopBarDesc">{kb.description || '知识库描述'}</div>
          </div>
        </div>
        <div className="kdTopBarRight">
          <label className="kdBtn kdBtnPrimary" style={{ cursor: 'pointer' }}>
            <Upload size={14} /> {uploading ? '上传中...' : '添加文件'}
            <input type="file" accept=".txt,.md,.pdf,.docx,.xlsx,.html,.csv" onChange={uploadFile} style={{ display: 'none' }} />
          </label>
        </div>
      </div>

      <div className="kdMainLayout">
        {/* Left Sidebar */}
        <div className="kdSidebar">
          <button className={`kdSidebarItem ${tab === 'documents' ? 'active' : ''}`} onClick={() => { setTab('documents'); setSelDoc(null) }}>
            <FileText size={16} /> 文档
          </button>
          <Link href={`/knowledge/${kbId}/hit-testing`} className={`kdSidebarItem ${tab === 'hitTesting' ? 'active' : ''}`}>
            <Target size={16} /> 召回测试
          </Link>
          <button className={`kdSidebarItem ${tab === 'settings' ? 'active' : ''}`} onClick={() => setTab('settings')}>
            <Settings size={16} /> 设置
          </button>
        </div>

        {/* Main Content */}
        <div className="kdContentArea">
          {tab === 'documents' && (
            <div className="kdDocPage">
              <div className="kdDocToolbar">
                <div className="kdDocSearch">
                  <Search size={14} />
                  <input placeholder="搜索" />
                </div>
                <div className="kdDocActions">
                  <button className="kdBtn kdBtnOutline" onClick={() => setShowManual(true)}>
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
                ) : docs.length === 0 ? (
                  <div className="kdEmpty">
                    <FileText size={48} style={{ color: '#d1d5db' }} />
                    <p style={{ color: '#9ca3af', marginTop: 12 }}>暂无文档</p>
                    <p style={{ color: '#d1d5db', fontSize: 12, marginTop: 4 }}>点击「添加文件」或「添加文本」开始</p>
                  </div>
                ) : (
                  docs.map(doc => (
                    <div key={doc.id} className="kdDocTableRow">
                      <div className="kdDocCol" style={{ width: 40 }}>
                        <input type="checkbox" className="kdCheckbox" />
                      </div>
                      <div className="kdDocCol" style={{ flex: 1 }}>
                        <div className="kdDocFileName" onClick={() => viewSegs(doc)} style={{ cursor: 'pointer' }}>
                          <FileText size={14} style={{ color: '#6366f1', flexShrink: 0 }} />
                          <span className="kdDocName">{doc.name}</span>
                        </div>
                      </div>
                      <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>
                        {kb.retrieval_config?.processing_rule?.mode === 'custom' ? '自定义' : '通用'}
                      </div>
                      <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>{doc.word_count}</div>
                      <div className="kdDocCol" style={{ width: 80, fontSize: 12, color: '#6b7280' }}>{doc.hit_count || 0}</div>
                      <div className="kdDocCol" style={{ width: 160, fontSize: 12, color: '#6b7280' }}>{new Date(doc.created_at).toLocaleString('zh-CN')}</div>
                      <div className="kdDocCol" style={{ width: 80 }}>{badge(doc.status)}</div>
                      <div className="kdDocCol" style={{ width: 100 }}>
                        <div className="kdDocRowActions">
                          <button className="kdRowAction" onClick={() => viewSegs(doc)} title="查看片段"><Eye size={14} /></button>
                          {doc.source_type === 'upload' && doc.path && (
                            <button className="kdRowAction" onClick={() => downloadFile(doc)} title="预览/下载"><FileDown size={14} /></button>
                          )}
                          <button className="kdRowAction" onClick={() => delDoc(doc.id)} title="删除"><Trash2 size={14} /></button>
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>

              {docTotal > 20 && (
                <div className="kdPagination">
                  <button className="kdBtn kdBtnOutline" disabled={docPage <= 1} onClick={() => { setDocPage(p => p - 1); loadDocs(true) }}>上一页</button>
                  <span>{docPage} / {Math.ceil(docTotal / 20)}</span>
                  <button className="kdBtn kdBtnOutline" disabled={docPage * 20 >= docTotal} onClick={() => { setDocPage(p => p + 1); loadDocs(true) }}>下一页</button>
                </div>
              )}
            </div>
          )}

          {tab === 'settings' && (
            <div className="kdSettingsPage">
              <h3 className="kdSettingsTitle">知识库设置</h3>
              <div className="kdSettingsSection">
                <h4>基本信息</h4>
                <div className="kdField"><label>名称</label><input value={kbName} onChange={e => setKbName(e.target.value)} /></div>
                <div className="kdField"><label>描述</label><textarea value={kbDesc} onChange={e => setKbDesc(e.target.value)} rows={3} style={{ resize: 'none' }} /></div>
                <div style={{ marginTop: 8 }}>
                  <button className="kdBtn kdBtnPrimary" onClick={saveSettings} disabled={saving}>{saving ? '保存中...' : '保存'}</button>
                </div>
              </div>
              <div className="kdSettingsSection">
                <h4>模型配置</h4>
                <div className="kdFieldGrid">
                  <div className="kdField"><label>嵌入模型</label><div className="kdFieldReadonly">{kb.embedding_model || '未配置'}</div></div>
                  <div className="kdField"><label>索引技术</label><div className="kdFieldReadonly">{kb.indexing_technique === 'high_quality' ? '高质量' : '经济'}</div></div>
                </div>
              </div>
              <div className="kdSettingsSection">
                <h4>索引维护</h4>
                <p style={{ fontSize: 13, color: '#6b7280', marginBottom: 12 }}>
                  如果召回测试中显示的文件名不正确（如临时文件名），可以重新索引文档以更新向量元数据。
                </p>
                <button className="kdBtn kdBtnOutline" onClick={reindexAll} disabled={reindexing}>
                  {reindexing ? '重新索引中...' : '重新索引所有文档'}
                </button>
                {reindexResult && (
                  <div style={{ marginTop: 12, padding: 12, background: reindexResult.ok ? '#dcfce7' : '#fee2e2', borderRadius: 8, fontSize: 13 }}>
                    {reindexResult.ok
                      ? `成功重新索引 ${reindexResult.reindexed} / ${reindexResult.total} 个文档`
                      : `重新索引失败: ${reindexResult.error}`
                    }
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Right Panel - Segments */}
        {selDoc && (
          <div className="kdRightPanel">
            <div className="kdRightPanelHeader">
              <span className="kdRightPanelTitle">
                <Eye size={14} style={{ marginRight: 6 }} />
                {selDoc.name}
              </span>
              <button className="kdRightPanelClose" onClick={() => setSelDoc(null)}><XCircle size={16} /></button>
            </div>
            <div className="kdRightPanelContent">
              {segsLoading ? <div className="kdLoader" style={{ minHeight: 200 }}><div className="kbSpinner" /></div>
                : segs.length === 0 ? <div className="kdEmpty" style={{ padding: 24 }}><p>暂无片段</p></div>
                : segs.map(s => (
                  <div key={s.id} className="kdSegCard">
                    <div className="kdSegCardHeader">
                      <span className="kdSegCardPos">段落 #{s.position + 1}</span>
                      <span className="kdSegCardTokens">{s.token_count} tokens</span>
                    </div>
                    <div className="kdSegCardContent">{s.content}</div>
                  </div>
                ))
              }
            </div>
          </div>
        )}
      </div>

      {showManual && (
        <div className="kdModal" onClick={() => setShowManual(false)}>
          <div className="kdModalBox" onClick={e => e.stopPropagation()}>
            <h2 className="kdModalTitle">添加文本</h2>
            <div className="kdField"><label>文档名称 *</label><input value={manualName} onChange={e => setManualName(e.target.value)} placeholder="例如：FAQ文档" /></div>
            <div className="kdField"><label>文档内容 *</label><textarea value={manualContent} onChange={e => setManualContent(e.target.value)} placeholder="粘贴或输入文档内容..." rows={10} style={{ resize: 'none', fontFamily: 'monospace', fontSize: 13 }} /></div>
            <div className="kdModalBtns">
              <button className="kdBtn kdBtnOutline" onClick={() => { setShowManual(false); setManualName(''); setManualContent('') }}>取消</button>
              <button className="kdBtn kdBtnPrimary" onClick={addManual} disabled={!manualName.trim() || !manualContent.trim()}>添加</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
