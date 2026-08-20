import { type KeyboardEvent, useState } from 'react'
import { BookOpenText, BriefcaseBusiness, CalendarDays, Clock3, Mail, MessageCircle, MessagesSquare, Plus, Search, ShieldCheck, ShoppingBag, type LucideIcon } from 'lucide-react'
import type { IntegrationCatalogItem, IntegrationCatalogResponse, IntegrationInstallation } from '@/features/integrations/api/integrations'
import { availabilityLabels, installationStatusLabels } from '@/features/integrations/model/integrations'

const iconByKey: Record<string, LucideIcon> = {
  'book-open-text': BookOpenText, 'calendar-days': CalendarDays, mail: Mail, 'message-circle': MessageCircle,
  'messages-square': MessagesSquare, 'shopping-bag': ShoppingBag,
}
const nativeLogoByPlugin: Record<string, string> = {
  gmail: 'gmail', feishu: 'lark', dingtalk: 'dingtalk', wechat: 'wechat', outlook: 'microsoftoutlook', github: 'github',
  slack: 'slack', notion: 'notion', 'google-calendar': 'googlecalendar', 'microsoft-teams': 'microsoftteams',
}

export function IntegrationBrandIcon({ pluginId, iconKey, size = 28 }: { pluginId: string; iconKey: string; size?: number }) {
  const [nativeIconFailed, setNativeIconFailed] = useState(false)
  const Icon = iconByKey[iconKey] || BriefcaseBusiness
  const logo = nativeLogoByPlugin[pluginId]
  if (!logo || nativeIconFailed) return <Icon size={size} />
  return <img alt="" height={size} onError={() => setNativeIconFailed(true)} src={`https://cdn.simpleicons.org/${logo}`} width={size} />
}

export function PluginCatalog({ catalog, catalogError, loadingCatalog, installationByPlugin, onRetry, onOpen }: {
  catalog: IntegrationCatalogResponse | null
  catalogError: string
  loadingCatalog: boolean
  installationByPlugin: Map<string, IntegrationInstallation>
  onRetry: () => void
  onOpen: (plugin: IntegrationCatalogItem) => void
}) {
  function openFromKeyboard(event: KeyboardEvent<HTMLElement>, plugin: IntegrationCatalogItem) {
    if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onOpen(plugin) }
  }
  return <>
    <div className="marketplaceTitleRow"><div><p>精选</p><h1>{catalog ? `${catalog.totalCount} 个插件` : '插件市场'}</h1></div></div>
    {catalogError ? <div className="marketplaceFeedback" role="alert"><p>{catalogError}</p><button onClick={onRetry} type="button">重试</button></div> : null}
    {loadingCatalog ? <div className="marketplaceLoading">正在加载插件目录</div> : null}
    {!loadingCatalog && !catalogError && catalog?.items.length === 0 ? <div className="marketplaceEmpty"><Search size={22} /><p>没有找到匹配的插件</p></div> : null}
    {!loadingCatalog && !catalogError && catalog?.items.length ? <div className="marketplaceGrid">
      {catalog.items.map((plugin) => {
        const installation = installationByPlugin.get(plugin.id)
        return <article className="marketplaceCard" key={plugin.id} onClick={() => onOpen(plugin)} onKeyDown={(event) => openFromKeyboard(event, plugin)} role="button" tabIndex={0}>
          <div className="marketplaceCardTop"><span className={`marketplacePluginIcon icon-${plugin.id}`}><IntegrationBrandIcon iconKey={plugin.iconKey} pluginId={plugin.id} size={36} /></span><div className="marketplaceCardTitle"><h2>{plugin.name}</h2><span>{plugin.publisher}</span></div></div>
          <p className="marketplaceCardDescription">{plugin.description}</p>
          <div className="marketplaceCardFooter"><div className="marketplaceCardMeta"><span>{plugin.category}</span><span>{plugin.actionCount} 个{plugin.runtimeReady ? '可用' : '规划'}动作</span></div><span className={`marketplaceStatus marketplaceCardState ${installation?.status || (plugin.availability === 'available' ? 'available' : 'planned')}`}>{installation ? (installation.status === 'disabled' ? <Clock3 size={13} /> : <ShieldCheck size={13} />) : plugin.availability === 'available' ? <Plus size={13} /> : <Clock3 size={13} />}{installation ? installationStatusLabels[installation.status] : availabilityLabels[plugin.availability]}</span></div>
        </article>
      })}
    </div> : null}
  </>
}
