import type { WorkspaceInvitation, WorkspaceMember } from '@/features/workspaces/api/workspaces'

export const workspaceRoles: Record<string, string> = {
  owner: '所有者',
  admin: '管理员',
  editor: '编辑者',
  member: '成员',
  viewer: '观察者',
}

const auditActionLabels: Record<string, string> = {
  'auth.password_reset_requested': '请求重置密码',
  'auth.password_reset_completed': '完成重置密码',
  'auth.password_changed': '修改密码',
  'auth.profile_updated': '更新个人资料',
  'auth.session_revoked': '撤销登录会话',
  'workspace.created': '创建工作区',
  'workspace.switched': '切换工作区',
  'workspace.member.added': '添加成员',
  'workspace.member.role_changed': '修改成员角色',
  'workspace.member.left': '退出工作区',
  'workspace.member.removed': '移除成员',
  'workspace.owner.transferred': '转移所有权',
  'workspace.invitation.created': '创建邀请',
  'workspace.invitation.accepted': '接受邀请',
  'workspace.invitation.resent': '重新发送邀请',
  'workspace.invitation.revoked': '撤销邀请',
  'workflow.saved': '保存工作流',
  'workflow.deleted': '删除工作流',
  'workflow.run': '运行工作流',
  'conversation.created': '创建会话',
  'conversation.message_added': '发送会话消息',
  'conversation.deleted': '删除会话',
  'model.config.saved': '保存模型配置',
  'model.catalog.saved': '保存模型目录',
  'model.default.changed': '切换默认模型',
  'model.status.changed': '更新模型启用状态',
  'knowledge_base.created': '创建知识库',
  'knowledge_base.updated': '更新知识库',
  'knowledge_base.deleted': '删除知识库',
  'knowledge_base.reindex_requested': '请求批量重建索引',
  'knowledge_base.process_rule_updated': '更新知识库处理规则',
  'knowledge_document.uploaded': '上传知识库文档',
  'knowledge_document.created': '创建手工文档',
  'knowledge_document.deleted': '删除知识库文档',
  'knowledge_document.reindexed': '重建文档索引',
  'audit.exported': '导出审计日志',
}

const auditResourceLabels: Record<string, string> = {
  user: '用户',
  workspace: '工作区',
  workspace_member: '成员关系',
  workspace_invitation: '邀请',
  workflow: '工作流',
  conversation: '会话',
  model_config: '模型配置',
  model_catalog: '模型目录',
  knowledge_base: '知识库',
  knowledge_document: '知识库文档',
  auth_session: '登录会话',
  audit_log: '审计日志',
}

export function formatWorkspaceAuditTime(value?: string) {
  if (!value) return '-'
  try {
    return new Intl.DateTimeFormat('zh-CN', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    }).format(new Date(value))
  } catch {
    return value
  }
}

export function workspaceAuditActionLabel(action: string) {
  return auditActionLabels[action] || action
}

export function workspaceAuditResourceLabel(resourceType: string) {
  return auditResourceLabels[resourceType] || resourceType
}

export function safeWorkspaceDownloadName(value?: string) {
  return (value || '当前工作区').replace(/[\\/:*?"<>|]/g, '_').slice(0, 60)
}

export function buildWorkspaceAuditSearch(limit: number, action: string, resourceType: string) {
  const params = new URLSearchParams({ limit: String(limit) })
  if (action) params.set('action', action)
  if (resourceType) params.set('resource_type', resourceType)
  return params.toString()
}

export function filterWorkspaceMembers(members: WorkspaceMember[], query: string) {
  const normalizedQuery = query.trim().toLocaleLowerCase()
  if (!normalizedQuery) return members
  return members.filter((member) => `${member.name} ${member.email}`.toLocaleLowerCase().includes(normalizedQuery))
}

export function workspaceMemberAvatarLabel(name?: string, email?: string) {
  const source = (name || email?.split('@')[0] || '').trim()
  if (!source) return '?'

  const leadingLetters = source.match(/^[A-Za-z]+/)?.[0]
  if (leadingLetters) {
    return leadingLetters[0].toUpperCase() + leadingLetters.slice(1, 2).toLowerCase()
  }

  return Array.from(source.replace(/\s+/g, '')).slice(0, 2).join('') || '?'
}

export function getPendingWorkspaceInvitations(invitations: WorkspaceInvitation[]) {
  return invitations.filter((invitation) => !invitation.acceptedAt && !invitation.revokedAt)
}

export function isWorkspaceMemberRoleDisabled({
  canManageMembers,
  currentUserId,
  currentWorkspaceRole,
  member,
}: {
  canManageMembers: boolean
  currentUserId?: string
  currentWorkspaceRole?: string
  member: WorkspaceMember
}) {
  return !canManageMembers
    || member.role === 'owner'
    || (currentWorkspaceRole === 'admin' && (member.id === currentUserId || member.role === 'admin'))
}
