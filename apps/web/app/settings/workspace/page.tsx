'use client'

import { useRouter } from 'next/navigation'
import { WorkspaceConfirmationDialog } from '@/features/workspaces/components/workspace-confirmation-dialog'
import { WorkspaceInvitationsSection } from '@/features/workspaces/components/workspace-invitations-section'
import { WorkspaceMembersSection } from '@/features/workspaces/components/workspace-members-section'
import { WorkspaceAuditSection } from '@/features/workspaces/components/workspace-audit-section'
import { WorkspaceSettingsShell } from '@/features/workspaces/components/workspace-settings-shell'
import { useWorkspaceSettingsController } from '@/features/workspaces/hooks/use-workspace-settings-controller'
import './workspace.css'

export default function WorkspaceSettingsPage() {
  const router = useRouter()
  const {
    auditAction,
    auditLogs,
    auditResourceType,
    canManageMembers,
    canReadAudit,
    canRemoveMembers,
    canTransferOwner,
    cancelConfirmation,
    changeMemberRole,
    confirmation,
    confirming,
    current,
    currentUser,
    executeConfirmation,
    exportAuditLogs,
    invitationUrl,
    invite,
    leaveWorkspace,
    memberQuery,
    members,
    notice,
    pendingInvitations,
    requestRemoveMember,
    requestRevokeInvitation,
    resendInvitation,
    section,
    setAuditAction,
    setAuditResourceType,
    setMemberQuery,
    setSection,
    setWorkspaceMenuOpen,
    showInvitationUrl,
    switchTo,
    transfer,
    visibleMembers,
    workspaceId,
    workspaceMenuOpen,
    workspaces,
  } = useWorkspaceSettingsController({ onLeaveWorkspace: () => router.replace('/') })

  return (
    <main className="workspaceSettingsPage">
      <WorkspaceSettingsShell
        canReadAudit={canReadAudit}
        current={current}
        memberCount={members.length}
        notice={notice}
        onBack={() => router.push('/')}
        onLeaveWorkspace={() => void leaveWorkspace()}
        onSectionChange={setSection}
        onSelectWorkspace={(id) => { setWorkspaceMenuOpen(false); void switchTo(id) }}
        onToggleWorkspaceMenu={() => setWorkspaceMenuOpen(open => !open)}
        section={section}
        workspaceId={workspaceId}
        workspaceMenuOpen={workspaceMenuOpen}
        workspaces={workspaces}
      >
          {section === 'members' && canManageMembers && (
            <WorkspaceInvitationsSection
              invitationUrl={invitationUrl}
              onCopyInvitationUrl={() => void navigator.clipboard.writeText(invitationUrl)}
              onInvite={invite}
              onOpenInvitationUrl={() => window.open(invitationUrl, '_blank', 'noopener,noreferrer')}
              onResendInvitation={(invitation) => void resendInvitation(invitation)}
              onRevokeInvitation={requestRevokeInvitation}
              pendingInvitations={pendingInvitations}
              showInvitationUrl={showInvitationUrl}
            />
          )}

          {section === 'members' && (
            <WorkspaceMembersSection
              canManageMembers={canManageMembers}
              canRemoveMembers={canRemoveMembers}
              canTransferOwner={canTransferOwner}
              currentUserId={currentUser?.id}
              currentWorkspaceRole={current?.role}
              memberCount={members.length}
              memberQuery={memberQuery}
              members={visibleMembers}
              onMemberQueryChange={setMemberQuery}
              onRemoveMember={requestRemoveMember}
              onRoleChange={(member, role) => void changeMemberRole(member, role)}
              onTransferOwner={(member) => void transfer(member)}
            />
          )}

          {section === 'security' && canReadAudit && (
            <WorkspaceAuditSection
              action={auditAction}
              logs={auditLogs}
              onActionChange={setAuditAction}
              onClearFilters={() => { setAuditAction(''); setAuditResourceType('') }}
              onExport={() => void exportAuditLogs()}
              onResourceTypeChange={setAuditResourceType}
              resourceType={auditResourceType}
            />
          )}
      </WorkspaceSettingsShell>
      <WorkspaceConfirmationDialog
        confirmation={confirmation}
        confirming={confirming}
        onCancel={cancelConfirmation}
        onConfirm={() => void executeConfirmation()}
      />
    </main>
  )
}
