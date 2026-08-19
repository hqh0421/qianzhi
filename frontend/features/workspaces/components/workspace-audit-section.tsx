import { Download } from 'lucide-react'
import type { WorkspaceAuditLog } from '@/features/workspaces/api/workspaces'
import {
  formatWorkspaceAuditTime,
  workspaceAuditActionLabel,
  workspaceAuditResourceLabel,
} from '@/features/workspaces/model/workspace-settings'

type Props = {
  action: string
  logs: WorkspaceAuditLog[]
  onActionChange: (action: string) => void
  onClearFilters: () => void
  onExport: () => void
  onResourceTypeChange: (resourceType: string) => void
  resourceType: string
}

export function WorkspaceAuditSection({
  action,
  logs,
  onActionChange,
  onClearFilters,
  onExport,
  onResourceTypeChange,
  resourceType,
}: Props) {
  return (
    <section className="settingsCard membersCard auditCard">
      <div className="cardHeading">
        <div><h2>安全审计</h2><p>仅展示当前工作区内的成员、模型、知识库与资源安全事件。</p></div>
        <button type="button" className="textLink auditExportButton" onClick={onExport}><Download size={15} />导出 CSV</button>
      </div>
      <div className="auditFilters" aria-label="审计筛选">
        <label>动作
          <select data-testid="audit-action-filter" value={action} onChange={event => onActionChange(event.target.value)}>
            <option value="">全部动作</option>
            <option value="workspace.member.removed">成员移除</option>
            <option value="workspace.owner.transferred">所有权转移</option>
            <option value="workspace.invitation.revoked">邀请撤销</option>
            <option value="auth.password_changed">密码修改</option>
            <option value="model.config.saved">模型配置保存</option>
            <option value="model.status.changed">模型启用状态更新</option>
            <option value="knowledge_base.deleted">知识库删除</option>
            <option value="knowledge_document.deleted">知识库文档删除</option>
          </select>
        </label>
        <label>资源
          <select data-testid="audit-resource-filter" value={resourceType} onChange={event => onResourceTypeChange(event.target.value)}>
            <option value="">全部资源</option>
            <option value="workspace_member">成员关系</option>
            <option value="workspace_invitation">邀请</option>
            <option value="user">用户</option>
            <option value="model_config">模型配置</option>
            <option value="model_catalog">模型目录</option>
            <option value="knowledge_base">知识库</option>
            <option value="knowledge_document">知识库文档</option>
            <option value="conversation">会话</option>
            <option value="workflow">工作流</option>
          </select>
        </label>
        {(action || resourceType) && <button type="button" className="textLink" onClick={onClearFilters}>清除筛选</button>}
      </div>
      <div className="inviteList auditList">
        {logs.length === 0 && <p className="emptyHint">暂无审计事件。</p>}
        {logs.map(log => (
          <div className="inviteRow" key={log.id}>
            <div className="emailAvatar">审</div>
            <div><b>{workspaceAuditActionLabel(log.action)}</b><span>{workspaceAuditResourceLabel(log.resource_type)} · {formatWorkspaceAuditTime(log.created_at)}</span></div>
          </div>
        ))}
      </div>
    </section>
  )
}
