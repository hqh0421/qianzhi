'use client'

import Link from 'next/link'
import { useEffect, useState } from 'react'
import {
  Database,
  FileText,
  Plus,
  Search,
  Trash2,
  ArrowLeft,
  Loader2,
} from 'lucide-react'
import CreateWizard from '@/components/knowledge/create-wizard'
import { apiDelete, apiGet } from '@/lib/api'
import { formatDate } from '@/lib/datetime'
import './page.css'

interface KnowledgeBase {
  id: string
  name: string
  description: string
  embedding_model: string
  document_count: number
  created_at: string
  enabled: boolean
  indexing_technique: string
  created_by?: string | null
  resource_scope?: 'team' | 'personal'
}

export default function KnowledgePage() {
  const [kbs, setKbs] = useState<KnowledgeBase[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [scopeFilter, setScopeFilter] = useState<'all' | 'team' | 'personal'>('all')
  const [showWizard, setShowWizard] = useState(false)

  useEffect(() => { loadKbs() }, [])

  async function loadKbs() {
    setLoading(true)
    try {
      const data = await apiGet<{ items?: KnowledgeBase[] }>('/knowledge-bases?page=1&page_size=50')
      setKbs(data.items || [])
    } catch {} finally {
      setLoading(false)
    }
  }

  async function deleteKb(id: string, e: React.MouseEvent) {
    e.preventDefault(); e.stopPropagation()
    if (!confirm('确定要删除该知识库吗？此操作不可恢复。')) return
    await apiDelete(`/knowledge-bases/${id}`)
    loadKbs()
  }

  const filtered = kbs.filter(kb =>
    (scopeFilter === 'all' || (kb.resource_scope || 'team') === scopeFilter) &&
    (kb.name.toLowerCase().includes(search.toLowerCase()) || (kb.description || '').toLowerCase().includes(search.toLowerCase()))
  )

  if (showWizard) {
    return <CreateWizard onCreated={() => { setShowWizard(false); loadKbs() }} onCancel={() => setShowWizard(false)} />
  }

  return (
    <div className="kbPage">
      <div className="kbShell">
        <div className="kbBreadcrumb">
          <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
          <span>/</span>
          <span className="current">知识库</span>
        </div>

        <div className="kbHeader">
          <div className="kbHeaderLeft">
            <div className="kbHeaderIcon"><Database size={20} /></div>
            <div>
              <h1 className="kbHeaderTitle">知识库</h1>
              <p className="kbHeaderDesc">管理你的知识库和文档</p>
            </div>
          </div>
          <button className="kbBtnPrimary" onClick={() => setShowWizard(true)}>
            <Plus size={16} /> 创建知识库
          </button>
        </div>

        <div className="kbSearchRow"><div className="kbSearch"><Search className="kbSearchIcon" size={16} /><input type="text" placeholder="搜索知识库..." value={search} onChange={e => setSearch(e.target.value)} /></div><select className="kbScopeSelect" value={scopeFilter} onChange={event => setScopeFilter(event.target.value as typeof scopeFilter)}><option value="all">全部归属</option><option value="team">团队共享</option><option value="personal">个人</option></select></div>

        {loading ? (
          <div className="kbLoader"><div className="kbSpinner" /></div>
        ) : filtered.length === 0 ? (
          <div className="kbEmpty">
            <Database size={40} />
            <p>{search ? '没有匹配的知识库' : '还没有知识库'}</p>
            {!search && (
              <button className="kbBtnPrimary" onClick={() => setShowWizard(true)}>创建第一个知识库</button>
            )}
          </div>
        ) : (
          <div className="kbGrid">
            {filtered.map(kb => (
              <Link key={kb.id} href={`/knowledge/${kb.id}`} className="kbCard">
                <div className="kbCardTop">
                  <div className="kbCardInfo">
                    <div className="kbCardIcon"><Database size={18} /></div>
                    <div>
                      <div className="kbCardTitle">{kb.name}</div>
                      <div className="kbCardStatus">
                        <span className={`kbStatusDot ${kb.enabled ? 'on' : 'off'}`} />
                        <span className="kbStatusText">{kb.enabled ? '已启用' : '已禁用'}</span>
                      </div>
                    </div>
                  </div>
                  <button className="kbCardDelete" onClick={e => deleteKb(kb.id, e)}>
                    <Trash2 size={14} />
                  </button>
                </div>
                <p className="kbCardDesc">{kb.description || '暂无描述'}</p>
                <div className="kbCardFooter">
                  <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                    <FileText size={12} /> {kb.document_count || 0} 个文档
                  </span>
                  <span>{kb.indexing_technique === 'high_quality' ? '高质量' : '经济'}索引</span>
                  <span>{formatDate(kb.created_at)}</span>
                  <span className="kbCreatorMark">{kb.resource_scope === 'personal' ? '个人' : '团队'} · {kb.created_by || '我'}</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
