import { SidebarWorkflowRow } from '@/features/workflows/components/sidebar-workflow-row'
import type { WorkflowDefinition } from '@/lib/workflows'

type Props = {
  activeWorkflowId: string | null
  collapsed: boolean
  menuId: string | null
  renamingId: string | null
  renamingName: string
  workflows: WorkflowDefinition[]
  onCancelRename: () => void
  onCopy: (item: WorkflowDefinition) => void
  onCreate: () => void
  onDelete: (item: WorkflowDefinition) => void
  onRenamingNameChange: (name: string) => void
  onSelect: (item: WorkflowDefinition) => void
  onStartRename: (item: WorkflowDefinition) => void
  onSubmitRename: (item: WorkflowDefinition) => Promise<void>
  onToggleCollapsed: () => void
  onToggleMenu: (item: WorkflowDefinition) => void
  onTogglePinned: (item: WorkflowDefinition) => void
}

export function SidebarWorkflowGroup({
  activeWorkflowId,
  collapsed,
  menuId,
  renamingId,
  renamingName,
  workflows,
  onCancelRename,
  onCopy,
  onCreate,
  onDelete,
  onRenamingNameChange,
  onSelect,
  onStartRename,
  onSubmitRename,
  onToggleCollapsed,
  onToggleMenu,
  onTogglePinned,
}: Props) {
  return (
    <div className={`sidebarGroup workflowsGroup${collapsed ? ' collapsed' : ''}`}>
      <div className="groupHeader">
        <button
          aria-expanded={!collapsed}
          className="sidebarWorkflowToggle"
          onClick={onToggleCollapsed}
          title={collapsed ? '展开工作流列表' : '收起工作流列表'}
          type="button"
        >
          <img className={`homeSidebarDisclosure${collapsed ? ' collapsed' : ''}`} src="/home-ui/dropdown.png" alt="" />
          <span>工作流列表</span>
        </button>
        <button aria-label="新建工作流" className="sidebarGroupMore" onClick={onCreate} title="新建工作流" type="button">
          <img className="sidebarGroupAddIcon" src="/home-ui/add.png" alt="" />
        </button>
      </div>
      {!collapsed ? (
        <div className="sidebarWorkflowList">
          {workflows.length ? workflows.map((item) => (
            <SidebarWorkflowRow
              active={activeWorkflowId === item.id}
              item={item}
              key={item.id}
              menuOpen={menuId === item.id}
              onCancelRename={onCancelRename}
              onCopy={onCopy}
              onDelete={onDelete}
              onRenamingNameChange={onRenamingNameChange}
              onSelect={onSelect}
              onStartRename={onStartRename}
              onSubmitRename={onSubmitRename}
              onToggleMenu={onToggleMenu}
              onTogglePinned={onTogglePinned}
              renaming={renamingId === item.id}
              renamingName={renamingName}
            />
          )) : <div className="active workflowListRow"><button className="workflowItem" onClick={onCreate} type="button">新建空白画布</button></div>}
        </div>
      ) : null}
    </div>
  )
}
