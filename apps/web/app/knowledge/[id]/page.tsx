'use client'

import Link from 'next/link'
import { useEffect, useState, useCallback } from 'react'
import { useParams } from 'next/navigation'
import {
  ArrowLeft, Database, FileText, Upload, Plus, Trash2,
  RefreshCw, CheckCircle2, XCircle, Clock, Search, Eye,
  Settings, Loader2,
} from 'lucide-react'
import './page.css'

interface KnowledgeBase {
  id: string; name: string; description: string;
  embedding_model: string; indexing_technique: string;
  enabled: boolean; retrieval_config: Record<string, any>;
}
interface Doc { id: string; name: string; source_type: string; status: string; word_count: number; token_count: number; error_message: string; enabled: boolean; created_at: string; }
interface Seg { id: string; content: string; token_count: number; hit_count: number; enabled: boolean; position: number; created_at: string; }
type Tab = 'documents' | 'settings'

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
  const [showRetrieval, setShowRetrieval] = useState(false)
  const [retQuery, setRetQuery] = useState('')
  const [retResults, setRetResults] = useState<any[]>([])
  const [retLoading, setRetLoading] = useState(false)
  const [showManual, setShowManual] = useState(false)
  const [manualName, setManualName] = useState('')
  const [manualContent, setManualContent] = useState('')
  const [kbName, setKbName] = useState('')
  const [kbDesc, setKbDesc] = useState('')
  const [saving, setSaving] = useState(false)
  const [polling, setPolling] = useState(false)

  const loadKb = useCallback(async () => {
    try { const r = await fetch(`/api/knowledge/${kbId}`); if (r.ok) { const d = await r.json(); setKb(d); setKbName(d.name); setKbDesc(d.description) } } catch {}
  }, [kbId])
  const loadDocs = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    try {
      const r = await fetch(`/api/knowledge/${kbId}/documents`, { cache: 'no-store' })
      const d = await r.json()
      setDocs(d.items || [])
    } catch {} finally {
      if (!silent) setLoading(false)
    }
  }, [kbId])

  useEffect(() => { loadKb(); loadDocs() }, [loadKb, loadDocs])

  useEffect(() => {
    const shouldPoll = docs.some(doc => doc.status === 'pending' || doc.status === 'processing')
    setPolling(shouldPoll)
    if (!shouldPoll) return

    const timer = window.setInterval(() => {
      loadDocs(true)
    }, 2000)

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

  async function doRetrieval() {
    if (!retQuery.trim()) return; setRetLoading(true)
    try { const r = await fetch(`/api/knowledge/${kbId}/retrieve`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ query: retQuery, search_method: 'hybrid_search', top_k: 5 }) }); const d = await r.json(); setRetResults(d.results || []) }
    catch { setRetResults([]) } finally { setRetLoading(false) }
  }

  async function saveSettings() {
    setSaving(true)
    try { await fetch(`/api/knowledge/${kbId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: kbName, description: kbDesc }) }); loadKb() }
    finally { setSaving(false) }
  }

  function badge(s: string) {
    if (s === 'completed') return <span className="kdBadge kdBadgeDone"><CheckCircle2 size={11} /> 已完成</span>
    if (s === 'processing') return <span className="kdBadge kdBadgeProcessing"><RefreshCw size={11} /> 处理中</span>
    if (s === 'pending') return <span className="kdBadge kdBadgePending"><Clock size={11} /> 等待中</span>
    if (s === 'error') return <span className="kdBadge kdBadgeError"><XCircle size={11} /> 错误</span>
    return <span>{s}</span>
  }

  if (!kb) return <div className="kdLoader"><div className="kbSpinner" /></div>

  return (
    <div className="kbDetailPage">
      <div className="kbDetailShell">
        <div className="kdBreadcrumb">
          <Link href="/"><ArrowLeft size={14} /> 工作区</Link><span>/</span>
          <Link href="/knowledge">知识库</Link><span>/</span>
          <span className="current">{kb.name}</span>
        </div>

        <div className="kdHeader">
          <div className="kdHeaderLeft">
            <div className="kdHeaderIcon"><Database size={20} /></div>
            <div>
              <h1 className="kdHeaderTitle">{kb.name}</h1>
              {kb.description && <p className="kdHeaderDesc">{kb.description}</p>}
            </div>
          </div>
          <div className="kdHeaderBtns">
            <button className={`kdBtn kdBtnOutline ${showRetrieval ? 'active' : ''}`} onClick={() => setShowRetrieval(!showRetrieval)}>
              <Search size={14} /> 检索测试
            </button>
            <label className="kdBtn kdBtnPrimary" style={{ cursor: 'pointer' }}>
              <Upload size={14} /> {uploading ? '上传中...' : '上传文件'}
              <input type="file" accept=".txt,.md,.pdf,.docx,.xlsx,.html,.csv" onChange={uploadFile} style={{ display: 'none' }} />
            </label>
            <button className="kdBtn kdBtnOutline" onClick={() => setShowManual(true)}>
              <Plus size={14} /> 手动添加
            </button>
          </div>
        </div>

        {showRetrieval && (
          <div className="kdRetrieval">
            <h3>检索测试</h3>
            <div className="kdRetrievalInput">
              <input value={retQuery} onChange={e => setRetQuery(e.target.value)} onKeyDown={e => e.key === 'Enter' && doRetrieval()} placeholder="输入查询内容..." />
              <button className="kdBtn kdBtnPrimary" onClick={doRetrieval} disabled={retLoading}>{retLoading ? '搜索中...' : '搜索'}</button>
            </div>
            {retResults.length > 0 && (
              <div className="kdRetrievalResults">
                <p>找到 {retResults.length} 条结果：</p>
                {retResults.map((r, i) => (
                  <div key={i} className="kdRetrievalItem">
                    <div className="kdRetrievalMeta">
                      <span className="kdRetrievalScore">分数: {r.score?.toFixed(3) || 'N/A'}</span>
                      <span className="kdRetrievalSource">{r.document_name}</span>
                    </div>
                    <p className="kdRetrievalContent">{r.content}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        <div className="kdTabs">
          <button className={`kdTab ${tab === 'documents' ? 'active' : ''}`} onClick={() => setTab('documents')}>
            <FileText size={13} style={{ verticalAlign: -2, marginRight: 4 }} />文档
          </button>
          <button className={`kdTab ${tab === 'settings' ? 'active' : ''}`} onClick={() => setTab('settings')}>
            <Settings size={13} style={{ verticalAlign: -2, marginRight: 4 }} />设置
          </button>
        </div>

        {tab === 'documents' && (
          <div className="kdContent">
            <div className="kdDocList">
              <div className="kdDocListHeader">文档列表 ({docs.length}){polling ? ' · 自动刷新中' : ''}</div>
              {loading ? (
                <div className="kdLoader"><div className="kbSpinner" /></div>
              ) : docs.length === 0 ? (
                <div className="kdEmpty"><FileText size={36} /><p>暂无文档，上传文件或手动添加</p></div>
              ) : docs.map(doc => (
                <div key={doc.id} className={`kdDocItem ${selDoc?.id === doc.id ? 'selected' : ''}`} onClick={() => viewSegs(doc)}>
                  <div className="kdDocItemTop">
                    <div className="kdDocItemInfo">
                      <div className="kdDocItemName">{doc.name} {badge(doc.status)}</div>
                      <div className="kdDocItemMeta">
                        <span>{doc.source_type === 'upload' ? '文件上传' : '手动添加'}</span>
                        <span>{doc.word_count} 字</span>
                        <span>{new Date(doc.created_at).toLocaleDateString('zh-CN')}</span>
                      </div>
                      {doc.error_message && <div style={{ marginTop: 6, padding: '6px 8px', background: '#fef2f2', borderRadius: 6, fontSize: 12, color: '#dc2626' }}>{doc.error_message}</div>}
                    </div>
                    <button className="kdDocItemDelete" onClick={e => { e.stopPropagation(); delDoc(doc.id) }}><Trash2 size={14} /></button>
                  </div>
                </div>
              ))}
            </div>

            {selDoc && (
              <div className="kdSegPanel">
                <div className="kdSegPanelHeader">
                  <span><Eye size={13} style={{ verticalAlign: -2, marginRight: 4 }} />片段 - {selDoc.name}</span>
                  <button className="kdSegPanelClose" onClick={() => setSelDoc(null)}><XCircle size={14} /></button>
                </div>
                <div className="kdSegList">
                  {segsLoading ? <div className="kdLoader" style={{ minHeight: 120 }}><div className="kbSpinner" /></div>
                    : segs.length === 0 ? <div className="kdEmpty" style={{ padding: 24 }}><p>暂无片段</p></div>
                    : segs.map(s => (
                      <div key={s.id} className="kdSegItem">
                        <div className="kdSegItemHead">
                          <span className="kdSegItemPos">#{s.position + 1}</span>
                          <span className="kdSegItemTokens">{s.token_count} tokens</span>
                        </div>
                        <div className="kdSegItemContent">{s.content}</div>
                      </div>
                    ))
                  }
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'settings' && (
          <div className="kdSettings">
            <h3>知识库设置</h3>
            <div className="kdField"><label>名称</label><input value={kbName} onChange={e => setKbName(e.target.value)} /></div>
            <div className="kdField"><label>描述</label><textarea value={kbDesc} onChange={e => setKbDesc(e.target.value)} rows={3} style={{ resize: 'none' }} /></div>
            <div className="kdFieldGrid">
              <div className="kdField"><label>嵌入模型</label><div className="kdFieldReadonly">{kb.embedding_model || '未配置'}</div></div>
              <div className="kdField"><label>索引技术</label><div className="kdFieldReadonly">{kb.indexing_technique === 'high_quality' ? '高质量' : '经济'}</div></div>
            </div>
            <div style={{ marginTop: 8 }}>
              <button className="kdBtn kdBtnPrimary" onClick={saveSettings} disabled={saving}>{saving ? '保存中...' : '保存设置'}</button>
            </div>
          </div>
        )}
      </div>

      {showManual && (
        <div className="kdModal" onClick={() => setShowManual(false)}>
          <div className="kdModalBox" onClick={e => e.stopPropagation()}>
            <h2 className="kdModalTitle">手动添加文档</h2>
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
