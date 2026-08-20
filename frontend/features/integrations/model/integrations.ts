import type {
  IntegrationActionId,
  IntegrationAuthorizationMode,
  IntegrationCatalogAvailability,
  IntegrationCatalogItem,
  IntegrationConnection,
  IntegrationInstallation,
  IntegrationProvider,
  IntegrationProviderConfigOverview,
  IntegrationReleaseOperation,
  IntegrationSetupStatusItem,
  NativeIntegrationProvider,
} from '@/lib/integrations'

export type PrimaryTab = 'plugins' | 'skills' | 'custom'
export type PluginView = 'marketplace' | 'mine'
export type MineFilter = 'all' | 'needs_config' | 'connected' | 'disabled'

export const componentTypeLabels = { connector: 'Connector', mcp: 'MCP', skill: 'Skill' }
export const availabilityLabels: Record<IntegrationCatalogAvailability, string> = { available: '可安装', planned: '即将接入' }
export const riskLabels = { read: '受控读取', write: '受控写入', external: '外发需审批' }
export const installationStatusLabels = { configuration_required: '已安装', disabled: '已停用' }

export const releaseOperationErrorLabels: Record<string, string> = {
  archive_verification_failed: '发布物签名、扫描或归档校验失败', confirmation_required: '操作未完成显式确认',
  impact_conflict: '受影响资源已变化，需要重新审阅', internal_error: '内部执行失败，请检查服务日志后重试',
  invalid_target: '目标版本或发布通道无效', version_conflict: '安装版本已变化，需要重新获取预览',
}

export function releaseOperationStatus(operation: IntegrationReleaseOperation, now = Date.now()) {
  if (operation.status === 'succeeded') return { label: '已完成', tone: 'success' }
  if (operation.status === 'failed') return { label: '失败待复核', tone: 'failed' }
  const updatedAt = new Date(operation.updatedAt).getTime()
  const stale = Number.isFinite(updatedAt) && now - updatedAt > 5 * 60 * 1000
  return stale ? { label: '执行中断待复核', tone: 'failed' } : { label: '执行中', tone: 'pending' }
}

export const actionsByProvider: Record<NativeIntegrationProvider, Array<{ id: IntegrationActionId; label: string; approval: boolean }>> = {
  gmail: [{ id: 'gmail.search_messages', label: '搜索摘要', approval: false }, { id: 'gmail.read_message', label: '读取正文', approval: false }, { id: 'gmail.create_draft', label: '创建草稿', approval: true }, { id: 'gmail.send_message', label: '发送邮件', approval: true }],
  'google-calendar': [{ id: 'google-calendar.list_events', label: '查询日程', approval: false }, { id: 'google-calendar.find_free_time', label: '查询忙闲', approval: false }, { id: 'google-calendar.create_event', label: '创建日程', approval: true }, { id: 'google-calendar.update_event', label: '更新日程', approval: true }],
  outlook: [{ id: 'outlook.search_messages', label: '搜索摘要', approval: false }, { id: 'outlook.read_message', label: '读取正文', approval: false }, { id: 'outlook.create_draft', label: '创建草稿', approval: true }, { id: 'outlook.send_message', label: '发送邮件', approval: true }],
  github: [{ id: 'github.get_me', label: '读取当前账号', approval: false }, { id: 'github.search_repositories', label: '搜索仓库', approval: false }, { id: 'github.get_file_contents', label: '读取仓库文件', approval: false }, { id: 'github.list_issues', label: '列出 Issue', approval: false }],
  notion: [{ id: 'notion.get_self', label: '读取当前工作区', approval: false }, { id: 'notion.search', label: '搜索 Notion', approval: false }, { id: 'notion.fetch', label: '读取页面或数据源', approval: false }],
  feishu: [{ id: 'feishu.send_message', label: '发送消息', approval: true }, { id: 'feishu.bitable.list_records', label: '读取多维表格', approval: false }, { id: 'feishu.bitable.create_record', label: '新增表格记录', approval: true }, { id: 'feishu.bitable.update_record', label: '更新表格记录', approval: true }, { id: 'feishu.docs.read', label: '读取文档', approval: false }],
  dingtalk: [{ id: 'dingtalk.send_group_message', label: '机器人群消息', approval: true }, { id: 'dingtalk.create_todo', label: '创建待办', approval: true }],
}

export const authorizationModeLabels: Record<IntegrationAuthorizationMode, string> = { user_oauth: '用户 OAuth 授权', workspace_app: '工作区企业应用', api_key: '访问令牌 / API Key', webhook: 'Webhook / 回调凭据' }
export const providerNames: Record<IntegrationProvider, string> = { gmail: 'Gmail', feishu: '飞书', dingtalk: '钉钉', wecom: '企业微信', wechat: '微信公众号', outlook: 'Outlook', github: 'GitHub', slack: 'Slack', notion: 'Notion', 'google-calendar': 'Google Calendar', 'microsoft-teams': 'Microsoft Teams' }

export function filterMineInstallations(input: {
  installations: IntegrationInstallation[]; plugins: IntegrationCatalogItem[]; setupStatuses: IntegrationSetupStatusItem[];
  providerConfigs: IntegrationProviderConfigOverview[]; connections: IntegrationConnection[]; filter: MineFilter; query: string
}) {
  const setupByPlugin = new Map(input.setupStatuses.map((item) => [item.pluginId, item]))
  const configByProvider = new Map(input.providerConfigs.map((item) => [item.provider, item]))
  return input.installations.filter((installation) => {
    const plugin = input.plugins.find((item) => item.id === installation.pluginId)
    if (!plugin) return false
    const provider = plugin.id as IntegrationProvider
    const setup = setupByPlugin.get(plugin.id)
    const config = configByProvider.get(provider)
    const configured = setup?.configured ?? config?.configured === true
    const runtimeReady = setup?.runtimeReady ?? config?.runtimeReady ?? plugin.runtimeReady
    const connected = setup?.activeConnectionCount ? setup.activeConnectionCount > 0 : input.connections.some((item) => item.provider === provider && item.status === 'active')
    const setupComplete = configured && (!runtimeReady || connected)
    const matchesFilter = input.filter === 'all' || (input.filter === 'disabled' && !installation.enabled)
      || (input.filter === 'connected' && connected) || (input.filter === 'needs_config' && installation.enabled && !setupComplete)
    const searchable = `${plugin.name} ${plugin.publisher} ${plugin.category}`.toLowerCase()
    return matchesFilter && (!input.query.trim() || searchable.includes(input.query.trim().toLowerCase()))
  })
}
