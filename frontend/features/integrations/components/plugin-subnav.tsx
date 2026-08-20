import { ChevronDown, PackageOpen, Search, ShoppingBag } from 'lucide-react'
import type { PluginView } from '@/features/integrations/model/integrations'

export function PluginSubnav(props: {
  pluginView: PluginView
  query: string
  mineQuery: string
  category: string
  categories: string[]
  onMarketplace: () => void
  onMine: () => void
  onQueryChange: (value: string) => void
  onMineQueryChange: (value: string) => void
  onCategoryChange: (value: string) => void
}) {
  return <div className="marketplaceSubnav">
    <div className="marketplaceViewTabs" role="tablist" aria-label="插件视图">
      <button aria-selected={props.pluginView === 'marketplace'} className={props.pluginView === 'marketplace' ? 'active' : ''} onClick={props.onMarketplace} role="tab" type="button"><ShoppingBag size={16} />市场</button>
      <button aria-selected={props.pluginView === 'mine'} className={props.pluginView === 'mine' ? 'active' : ''} onClick={props.onMine} role="tab" type="button"><PackageOpen size={16} />我的</button>
    </div>
    <div className="marketplaceSideNavMeta">
      <span>插件中心</span>
      <small>{props.pluginView === 'marketplace' ? '浏览、安装和查看详情' : '管理已安装插件和连接'}</small>
    </div>
    <label className="marketplaceSideSearch">
      <Search size={16} />
      <input
        aria-label={props.pluginView === 'marketplace' ? '搜索插件' : '搜索我的插件'}
        onChange={(event) => props.pluginView === 'marketplace' ? props.onQueryChange(event.target.value) : props.onMineQueryChange(event.target.value)}
        placeholder={props.pluginView === 'marketplace' ? '搜索插件' : '搜索我的插件'}
        value={props.pluginView === 'marketplace' ? props.query : props.mineQuery}
      />
    </label>
    <div className="marketplaceFilters">
      <label>
        <span>插件分类</span>
        <div className="marketplaceCategorySelect">
          <select aria-label="按分类筛选" onChange={(event) => props.onCategoryChange(event.target.value)} value={props.category}>
            <option value="">全部分类</option>
            {props.categories.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
          <ChevronDown aria-hidden size={15} />
        </div>
      </label>
    </div>
  </div>
}
