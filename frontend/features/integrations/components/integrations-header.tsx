import Link from 'next/link'
import { ArrowLeft, PackageOpen } from 'lucide-react'
import type { PrimaryTab } from '@/features/integrations/model/integrations'

export function IntegrationsHeader({ primaryTab, onPrimaryTabChange }: {
  primaryTab: PrimaryTab
  onPrimaryTabChange: (tab: PrimaryTab) => void
}) {
  return <div className="integrationsTopbar">
    <nav className="integrationsBreadcrumb" aria-label="面包屑导航">
      <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
      <span>/</span>
      <span className="current">集成中心</span>
    </nav>

    <header className="marketplaceHeader">
      <div className="marketplacePrimaryTabs" role="tablist" aria-label="集成中心分类">
        <button aria-selected={primaryTab === 'plugins'} className={primaryTab === 'plugins' ? 'active' : ''} onClick={() => onPrimaryTabChange('plugins')} role="tab" type="button">插件</button>
        <button aria-selected={primaryTab === 'skills'} className={primaryTab === 'skills' ? 'active' : ''} onClick={() => onPrimaryTabChange('skills')} role="tab" type="button">技能</button>
        <button aria-selected={primaryTab === 'custom'} className={primaryTab === 'custom' ? 'active' : ''} onClick={() => onPrimaryTabChange('custom')} role="tab" type="button">自定义集成</button>
      </div>
      <div className="marketplaceHeaderContext">
        <PackageOpen size={17} />
        <span>{primaryTab === 'plugins' ? '发现并管理工作区插件' : primaryTab === 'skills' ? '管理 Agent 技能' : '连接内部服务与工具'}</span>
      </div>
    </header>
  </div>
}
