import type { IntegrationCatalogItem, IntegrationInstallation } from '@/features/integrations/api/integrations'
import { installationStatusLabels } from '@/features/integrations/model/integrations'
import { IntegrationBrandIcon } from '@/features/integrations/components/plugin-catalog'

export function PluginInstallationSummary(props: {
  installation: IntegrationInstallation
  plugin: IntegrationCatalogItem
  pending: boolean
  configured: boolean
  runtimeReady: boolean
  activeConnectionCount: number
  reauthConnectionCount: number
  releaseOperationsExpanded: boolean
  onConfigure: () => void
  onUpgrade: () => void
  onRollback: () => void
  onToggleReleaseOperations: () => void
  onToggleEnabled: () => void
  onUninstall: () => void
}) {
  const { installation, plugin } = props
  return <>
    <span className={`marketplacePluginIcon icon-${plugin.id}`}><IntegrationBrandIcon iconKey={plugin.iconKey} pluginId={plugin.id} size={32} /></span>
    <div className="marketplaceInstallationCopy">
      <h2>{plugin.name}</h2>
      <div className="marketplaceSetupChecklist" aria-label={`${plugin.name} 配置进度`}>
        <span className="done">✓ 安装</span>
        <span className={props.configured ? 'done' : 'pending'}>{props.configured ? '✓ 应用已配置' : '应用待配置'}</span>
        <span className={props.runtimeReady && props.activeConnectionCount ? 'done' : 'pending'}>
          {props.runtimeReady
            ? props.activeConnectionCount
              ? `✓ 已连接 ${props.activeConnectionCount}`
              : props.reauthConnectionCount
                ? `${props.reauthConnectionCount} 个连接需重连`
                : '账号待连接'
            : '运行连接待接入'}
        </span>
      </div>
      <p>
        {installation.updateAvailable
          ? `v${installation.version} → v${installation.latestVersion} · 有可用更新`
          : installation.enabled
            ? `v${installation.version} · 官方插件已安装`
            : `v${installation.version} · 插件已停用`}
        {' · '}
        {installation.releaseSignatureStatus === 'verified' ? '发布签名已验证' : '发布签名异常'}
      </p>
    </div>
    <span className={`marketplaceStatus ${installation.status}`}>{installationStatusLabels[installation.status]}</span>
    <div className="marketplaceInstallationActions">
      <button className="ghostButton primaryAction" disabled={props.pending} onClick={props.onConfigure} type="button">
        {props.configured ? '应用设置' : '配置应用'}
      </button>
      <div className="marketplaceInstallationLifecycle">
        {installation.updateAvailable ? <button className="ghostButton marketplaceUpgradeButton" disabled={props.pending} onClick={props.onUpgrade} type="button">升级至 v{installation.latestVersion}</button> : null}
        {installation.rollbackAvailable && installation.rollbackTargetVersion ? <button className="ghostButton" disabled={props.pending} onClick={props.onRollback} type="button">回滚至 v{installation.rollbackTargetVersion}</button> : null}
        <button className="ghostButton" disabled={props.pending} onClick={props.onToggleReleaseOperations} type="button">{props.releaseOperationsExpanded ? '收起发布记录' : '发布记录'}</button>
        <button className="ghostButton" disabled={props.pending} onClick={props.onToggleEnabled} type="button">{installation.enabled ? '停用' : '启用'}</button>
        <button className="ghostButton danger" disabled={props.pending} onClick={props.onUninstall} type="button">卸载</button>
      </div>
    </div>
  </>
}
