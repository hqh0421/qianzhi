import type { ReactNode } from 'react'
import { ChevronDown } from 'lucide-react'
import type { NativeIntegrationProvider } from '@/features/integrations/api/integrations'

export function PluginConnectionSummary(props: {
  provider: NativeIntegrationProvider
  configured: boolean
  activeConnectionCount: number
  reauthConnectionCount: number
  expanded: boolean
  connectingProvider: NativeIntegrationProvider | ''
  acceptancePending: boolean
  startingGmailAuthorization: boolean
  startingGoogleCalendarAuthorization: boolean
  startingOutlookAuthorization: boolean
  startingGitHubAuthorization: boolean
  startingNotionAuthorization: boolean
  onGmailAuthorization: () => void
  onGoogleCalendarAuthorization: () => void
  onOutlookAuthorization: () => void
  onGitHubAuthorization: () => void
  onNotionAuthorization: () => void
  onWorkspaceConnection: () => void
  onToggle: () => void
  children: ReactNode
}) {
  const { provider, configured, activeConnectionCount, reauthConnectionCount } = props
  return <div className="marketplaceInstallationConnections">
    <div className="marketplaceInstallationConnectionSummary">
      <div>
        <strong>应用连接</strong>
        <span>{configured ? (activeConnectionCount ? `已连接 ${activeConnectionCount} 个账号` : reauthConnectionCount ? `${reauthConnectionCount} 个连接需要重新验证` : '应用已配置，等待建立连接') : '先完成应用配置，再建立账号连接'}</span>
      </div>
      <div className="marketplaceInstallationConnectionActions">
        {provider === 'gmail' && configured ? <button className="ghostButton primaryAction marketplaceConnectAction" disabled={props.startingGmailAuthorization} onClick={props.onGmailAuthorization} type="button">{props.startingGmailAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 Gmail 账号' : '连接 Gmail'}</button> : null}
        {provider === 'google-calendar' && configured ? <button className="ghostButton primaryAction marketplaceConnectAction" disabled={props.startingGoogleCalendarAuthorization} onClick={props.onGoogleCalendarAuthorization} type="button">{props.startingGoogleCalendarAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加日历账号' : '连接 Google 日历'}</button> : null}
        {provider === 'outlook' && configured ? <button className="ghostButton primaryAction marketplaceConnectAction" disabled={props.startingOutlookAuthorization} onClick={props.onOutlookAuthorization} type="button">{props.startingOutlookAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 Outlook 账号' : '连接 Outlook'}</button> : null}
        {provider === 'github' && configured ? <button className="ghostButton primaryAction marketplaceConnectAction" disabled={props.startingGitHubAuthorization} onClick={props.onGitHubAuthorization} type="button">{props.startingGitHubAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 GitHub 账号' : '连接 GitHub MCP'}</button> : null}
        {provider === 'notion' && configured ? <button className="ghostButton primaryAction marketplaceConnectAction" disabled={props.startingNotionAuthorization} onClick={props.onNotionAuthorization} type="button">{props.startingNotionAuthorization ? '正在跳转授权…' : activeConnectionCount ? '添加 Notion 工作区' : '连接 Notion MCP'}</button> : null}
        {provider !== 'gmail' && provider !== 'google-calendar' && provider !== 'outlook' && provider !== 'github' && provider !== 'notion' && configured && !activeConnectionCount ? <button className="ghostButton primaryAction marketplaceConnectAction" disabled={Boolean(props.connectingProvider) || props.acceptancePending} onClick={props.onWorkspaceConnection} type="button">{props.connectingProvider === provider ? '正在连接并验收…' : '连接并验收'}</button> : null}
        <button aria-expanded={props.expanded} className="ghostButton marketplaceConnectionToggle" onClick={props.onToggle} type="button">
          {activeConnectionCount ? `管理连接（${activeConnectionCount}）` : '查看连接'} <ChevronDown className={props.expanded ? 'rotated' : ''} size={16} />
        </button>
      </div>
    </div>
    {props.children}
  </div>
}
