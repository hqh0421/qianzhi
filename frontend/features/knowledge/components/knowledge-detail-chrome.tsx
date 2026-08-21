import Link from 'next/link'
import { ArrowLeft, BarChart3, Database, FileText, Settings, Target } from 'lucide-react'
import type { KnowledgeBase, KnowledgeDetailTab } from '@/features/knowledge/model/knowledge-detail'

export function KnowledgeDetailTopBar({ knowledgeBase }: { knowledgeBase: KnowledgeBase }) {
  return (
    <div className="kdTopBar">
      <div className="kdTopBarLeft">
        <Link href="/knowledge" className="kdTopBarBack"><ArrowLeft size={16} /></Link>
        <div className="kdTopBarIcon"><Database size={16} /></div>
        <div>
          <div className="kdTopBarTitle">{knowledgeBase.name}</div>
          <div className="kdTopBarDesc">{knowledgeBase.description || '知识库描述'}</div>
        </div>
      </div>
    </div>
  )
}

interface KnowledgeDetailSidebarProps {
  knowledgeBaseId: string
  tab: KnowledgeDetailTab
  onSelectDocuments: () => void
  onSelectSettings: () => void
}

export function KnowledgeDetailSidebar({
  knowledgeBaseId,
  tab,
  onSelectDocuments,
  onSelectSettings,
}: KnowledgeDetailSidebarProps) {
  return (
    <div className="kdSidebar">
      <button className={`kdSidebarItem ${tab === 'documents' ? 'active' : ''}`} onClick={onSelectDocuments}>
        <FileText size={16} /> 文档
      </button>
      <Link href={`/knowledge/${knowledgeBaseId}/hit-testing`} className={`kdSidebarItem ${tab === 'hitTesting' ? 'active' : ''}`}>
        <Target size={16} /> 召回测试
      </Link>
      <Link href={`/knowledge/${knowledgeBaseId}/statistics`} className={`kdSidebarItem ${tab === 'statistics' ? 'active' : ''}`}>
        <BarChart3 size={16} /> 查询统计
      </Link>
      <button className={`kdSidebarItem ${tab === 'settings' ? 'active' : ''}`} onClick={onSelectSettings}>
        <Settings size={16} /> 设置
      </button>
    </div>
  )
}
