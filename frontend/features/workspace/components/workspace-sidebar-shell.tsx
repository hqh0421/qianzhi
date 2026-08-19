import type { ComponentProps } from 'react'
import { SidebarConversationGroup } from '@/features/conversations/components/sidebar-conversation-group'
import { SidebarWorkflowGroup } from '@/features/workflows/components/sidebar-workflow-group'
import { SidebarAccountFooter } from '@/features/workspace/components/sidebar-account-footer'
import { SidebarFlowAppsLink } from '@/features/workspace/components/sidebar-flow-apps-link'
import { SidebarPrimaryNav } from '@/features/workspace/components/sidebar-primary-nav'
import { SidebarResourceLinks } from '@/features/workspace/components/sidebar-resource-links'
import { WorkspacePicker } from '@/features/workspace/components/workspace-picker'

type Props = {
  accountFooterProps: ComponentProps<typeof SidebarAccountFooter>
  conversationGroupProps: ComponentProps<typeof SidebarConversationGroup>
  primaryNavProps: ComponentProps<typeof SidebarPrimaryNav>
  resourceLinksProps: ComponentProps<typeof SidebarResourceLinks>
  workflowGroupProps: ComponentProps<typeof SidebarWorkflowGroup>
  workspacePickerProps: ComponentProps<typeof WorkspacePicker>
}

export function WorkspaceSidebarShell({
  accountFooterProps,
  conversationGroupProps,
  primaryNavProps,
  resourceLinksProps,
  workflowGroupProps,
  workspacePickerProps,
}: Props) {
  return (
    <aside className="simSidebar">
      <WorkspacePicker {...workspacePickerProps} />

      <div className="sidebarBody">
      <SidebarPrimaryNav {...primaryNavProps} />

      <SidebarConversationGroup {...conversationGroupProps} />

      <SidebarFlowAppsLink />

      <SidebarResourceLinks {...resourceLinksProps} />

      <SidebarWorkflowGroup {...workflowGroupProps} />
      </div>

      <SidebarAccountFooter {...accountFooterProps} />
    </aside>
  )
}
