import { ClipboardCheck } from 'lucide-react'
import type {
  IntegrationAcceptanceResponse,
  IntegrationActionBinding,
  IntegrationActionExecution,
  IntegrationActionId,
  IntegrationConnection,
  NativeIntegrationProvider,
} from '@/features/integrations/api/integrations'
import { actionsByProvider, providerNames } from '@/features/integrations/model/integrations'

export function PluginConnectionRows(props: {
  provider: NativeIntegrationProvider
  connections: IntegrationConnection[]
  actionBindings: IntegrationActionBinding[]
  changingConnectionId: string
  acceptanceConnectionId: string
  connectionFeedback: Record<string, string>
  acceptanceByConnectionId: Record<string, IntegrationAcceptanceResponse>
  outlookExecutionsByConnectionId: Record<string, IntegrationActionExecution[]>
  loadingOutlookExecutionsConnectionId: string
  reconcilingOutlookExecutionId: string
  onActionBinding: (connection: IntegrationConnection, actionId: IntegrationActionId) => void
  onAcceptance: (connection: IntegrationConnection) => void
  onOpenMailbox: (connectionId: string) => void
  onLoadOutlookExecutions: (connectionId: string) => void
  onRefresh: (connection: IntegrationConnection) => void
  onDisconnect: (connection: IntegrationConnection) => void
  onReconcile: (connection: IntegrationConnection, execution: IntegrationActionExecution, succeeded: boolean) => void
}) {
  const providerConnections = props.connections.filter((connection) => connection.provider === props.provider)
  const bindingByConnectionAction = new Map(props.actionBindings.map((binding) => [`${binding.connectionId}:${binding.actionId}`, binding]))
  return <div className="marketplaceInlineConnections">
    {providerConnections.length === 0 ? <div className="marketplaceConnectionEmpty">还没有连接，完成应用配置后即可建立连接。</div> : null}
    {providerConnections.map((connection) => {
      const pending = props.changingConnectionId === connection.id
      const acceptancePending = props.acceptanceConnectionId === connection.id
      const acceptance = props.acceptanceByConnectionId[connection.id]
      const outlookExecutions = props.outlookExecutionsByConnectionId[connection.id] || []
      const outlookExecutionsPending = props.loadingOutlookExecutionsConnectionId === connection.id
      const reauthRequired = connection.status === 'reauth_required'
      return <div className="marketplaceConnectionRow" key={connection.id}>
        <div className="marketplaceConnectionIdentity"><strong>{connection.displayName}</strong><span>{reauthRequired ? '需要重新验证' : `${providerNames[connection.provider]} · ${connection.authMode === 'user_oauth' ? '个人连接' : '工作区共享连接'}`}</span>{props.connectionFeedback[connection.id] ? <span className="marketplaceConnectionFeedback" role="status">{props.connectionFeedback[connection.id]}</span> : null}</div>
        <span className={`marketplaceStatus ${reauthRequired ? 'disabled' : 'configuration_required'}`}>{reauthRequired ? '需重连' : '已连接'}</span>
        <div className="marketplaceConnectionActions" aria-label={`${connection.displayName} 可用动作`}>
          {actionsByProvider[connection.provider].map((action) => {
            const binding = bindingByConnectionAction.get(`${connection.id}:${action.id}`)
            return <label className="marketplaceActionToggle" key={action.id}><input aria-label={`${action.label} ${connection.displayName}`} checked={Boolean(binding?.enabled)} disabled={pending || reauthRequired} onChange={() => props.onActionBinding(connection, action.id)} type="checkbox" /><span>{action.label}{action.approval ? <small>每次审批</small> : null}</span></label>
          })}
        </div>
        <div className="marketplaceConnectionCommands" aria-label={`${connection.displayName} 操作`}>
          <button className="ghostButton" disabled={pending || acceptancePending || reauthRequired} onClick={() => props.onAcceptance(connection)} type="button"><ClipboardCheck size={15} />{acceptancePending ? '验收中' : '租户验收'}</button>
          {connection.provider === 'gmail' ? <button className="ghostButton" disabled={pending || reauthRequired} onClick={() => props.onOpenMailbox(connection.id)} type="button">查看邮件</button> : null}
          {connection.provider === 'outlook' ? <button className="ghostButton" disabled={pending || outlookExecutionsPending} onClick={() => props.onLoadOutlookExecutions(connection.id)} type="button">{outlookExecutionsPending ? '加载中…' : '待核销写入'}</button> : null}
          <button className="ghostButton" disabled={pending} onClick={() => props.onRefresh(connection)} type="button">{pending ? '验证中…' : '验证'}</button>
          <button className="ghostButton danger" disabled={pending} onClick={() => props.onDisconnect(connection)} type="button">断开</button>
        </div>
        {acceptance ? <section className={`marketplaceAcceptanceReport ${acceptance.status}`} aria-label={`${connection.displayName} 租户验收报告`}><header><strong>真实租户验收 · {acceptance.status === 'passed' ? '通过' : '未通过'}</strong><time>{new Date(acceptance.checkedAt).toLocaleString()}</time></header><div>{acceptance.checks.map((check) => <span className={`marketplaceAcceptanceCheck ${check.status}`} key={check.id}><b>{check.status === 'passed' ? '通过' : check.status === 'failed' ? '失败' : '跳过'}</b>{check.label}：{check.message}</span>)}</div></section> : null}
        {outlookExecutions.length ? <section className="marketplaceReconciliationReport" aria-label={`${connection.displayName} 待人工核销写入`}><header><strong>Outlook 待人工核销 · {outlookExecutions.length} 条</strong></header><p>请先人工检查草稿箱或已发送；此处不展示收件人、主题、正文和执行键。</p><div>{outlookExecutions.map((execution) => {
          const actionLabel = execution.actionId === 'outlook.create_draft' ? '创建草稿' : '发送邮件'
          const executionPending = props.reconcilingOutlookExecutionId === execution.id
          return <article className="marketplaceReconciliationItem" key={execution.id}><div><b>{actionLabel}</b><span>{execution.status === 'uncertain' ? '远端结果不确定' : '执行中断待确认'} · 尝试 {execution.attemptCount} 次</span><time>{new Date(execution.updatedAt).toLocaleString()}</time></div>{execution.canReconcile ? <div className="marketplaceReconciliationActions"><button className="ghostButton" disabled={Boolean(props.reconcilingOutlookExecutionId)} onClick={() => props.onReconcile(connection, execution, true)} type="button">{executionPending ? '提交中…' : '确认已执行'}</button><button className="ghostButton danger" disabled={Boolean(props.reconcilingOutlookExecutionId)} onClick={() => props.onReconcile(connection, execution, false)} type="button">确认未执行</button></div> : <small>保护期内不可核销{execution.reconcileAfter ? `，请于 ${new Date(execution.reconcileAfter).toLocaleString()} 后重试` : ''}</small>}</article>
        })}</div></section> : null}
      </div>
    })}
  </div>
}
