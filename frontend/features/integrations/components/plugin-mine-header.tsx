import { CheckCircle2, SlidersHorizontal } from 'lucide-react'
import type { MineFilter } from '@/features/integrations/model/integrations'

export function PluginMineHeader({ installedCount, disabledCount, connectedCount, filter, onFilterChange }: {
  installedCount: number
  disabledCount: number
  connectedCount: number
  filter: MineFilter
  onFilterChange: (filter: MineFilter) => void
}) {
  return <>
    <div className="marketplaceMineHeader">
      <div><p className="marketplaceEyebrow">我的插件</p><h1>已安装插件</h1><p>集中查看配置进度、连接状态和动作权限。</p></div>
      <div className="marketplaceMineStats" aria-label="插件状态概览">
        <span><b>{installedCount}</b>已安装</span><span><b>{disabledCount}</b>已停用</span><span><b>{connectedCount}</b>已连接</span>
      </div>
    </div>
    <div className="marketplaceMineToolbar">
      <div className="marketplaceMineFilters" role="tablist" aria-label="我的插件筛选">
        <button aria-selected={filter === 'all'} className={filter === 'all' ? 'active' : ''} onClick={() => onFilterChange('all')} role="tab" type="button">全部</button>
        <button aria-selected={filter === 'needs_config'} className={filter === 'needs_config' ? 'active' : ''} onClick={() => onFilterChange('needs_config')} role="tab" type="button"><SlidersHorizontal size={14} />待配置</button>
        <button aria-selected={filter === 'connected'} className={filter === 'connected' ? 'active' : ''} onClick={() => onFilterChange('connected')} role="tab" type="button"><CheckCircle2 size={14} />已连接</button>
        <button aria-selected={filter === 'disabled'} className={filter === 'disabled' ? 'active' : ''} onClick={() => onFilterChange('disabled')} role="tab" type="button">已停用</button>
      </div>
    </div>
  </>
}
