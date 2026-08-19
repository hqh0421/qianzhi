import { Copy, MoreHorizontal, Pencil, Pin, PinOff, Trash2 } from 'lucide-react'
import type { WorkflowDefinition } from '@/lib/workflows'

type Props = {
  active: boolean
  item: WorkflowDefinition
  menuOpen: boolean
  renaming: boolean
  renamingName: string
  onCancelRename: () => void
  onCopy: (item: WorkflowDefinition) => void
  onDelete: (item: WorkflowDefinition) => void
  onRenamingNameChange: (name: string) => void
  onSelect: (item: WorkflowDefinition) => void
  onStartRename: (item: WorkflowDefinition) => void
  onSubmitRename: (item: WorkflowDefinition) => Promise<void>
  onToggleMenu: (item: WorkflowDefinition) => void
  onTogglePinned: (item: WorkflowDefinition) => void
}

export function SidebarWorkflowRow({
  active,
  item,
  menuOpen,
  renaming,
  renamingName,
  onCancelRename,
  onCopy,
  onDelete,
  onRenamingNameChange,
  onSelect,
  onStartRename,
  onSubmitRename,
  onToggleMenu,
  onTogglePinned,
}: Props) {
  return (
    <div
      className={`${active ? 'active ' : ''}workflowListRow${menuOpen ? ' menuOpen' : ''}`}
      data-workflow-menu
    >
      {renaming ? (
        <form
          className="workflowRenameForm"
          onSubmit={(event) => {
            event.preventDefault()
            void onSubmitRename(item)
          }}
        >
          {item.pinned ? <Pin className="workflowPin" size={13} /> : <img className="homeSidebarListIcon" src="/home-ui/workflow-apps.png" alt="" />}
          <input
            aria-label="工作流名称"
            autoFocus
            maxLength={200}
            onBlur={() => void onSubmitRename(item)}
            onChange={(event) => onRenamingNameChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                void onSubmitRename(item)
              } else if (event.key === 'Escape') {
                onCancelRename()
                event.currentTarget.blur()
              }
            }}
            value={renamingName}
          />
        </form>
      ) : (
        <>
          <button className="workflowItem" onClick={() => onSelect(item)} title={item.name} type="button">
            {item.pinned ? <Pin className="workflowPin" size={13} /> : <img className="homeSidebarListIcon" src="/home-ui/workflow-apps.png" alt="" />}
            <span>{item.name}</span>
          </button>
          <button
            aria-expanded={menuOpen}
            aria-label={`管理工作流：${item.name}`}
            className="workflowMenuButton"
            onClick={(event) => {
              event.stopPropagation()
              onToggleMenu(item)
            }}
            title="更多操作"
            type="button"
          >
            <MoreHorizontal size={15} />
          </button>
        </>
      )}
      {menuOpen ? (
        <div className="workflowMenu" role="menu">
          <button onClick={() => onStartRename(item)} role="menuitem" type="button"><Pencil size={13} />重命名</button>
          <button onClick={() => onTogglePinned(item)} role="menuitem" type="button">
            {item.pinned ? <PinOff size={13} /> : <Pin size={13} />}
            {item.pinned ? '取消置顶' : '置顶'}
          </button>
          <button onClick={() => onCopy(item)} role="menuitem" type="button"><Copy size={13} />复制</button>
          <button className="danger" onClick={() => onDelete(item)} role="menuitem" type="button"><Trash2 size={13} />删除</button>
        </div>
      ) : null}
    </div>
  )
}
