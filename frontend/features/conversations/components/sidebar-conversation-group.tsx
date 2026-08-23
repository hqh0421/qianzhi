import { SidebarConversationRow } from '@/features/conversations/components/sidebar-conversation-row'
import { SidebarConversationStatus } from '@/features/conversations/components/sidebar-conversation-status'
import type { SidebarConversation } from '@/features/conversations/model/sidebar-conversation'

type Props = {
  collapsed: boolean
  conversations: SidebarConversation[]
  currentConversationId: string | null
  error: string | null
  loading: boolean
  menuId: string | null
  renamingId: string | null
  renamingTitle: string
  onCancelRename: () => void
  onDelete: (conversation: SidebarConversation) => void
  onNewChat: () => void
  onRenamingTitleChange: (title: string) => void
  onRetry: () => void
  onSelect: (conversation: SidebarConversation) => void
  onStartRename: (conversation: SidebarConversation) => void
  onSubmitRename: (conversation: SidebarConversation) => Promise<void>
  onToggleCollapsed: () => void
  onToggleMenu: (conversation: SidebarConversation) => void
  onTogglePinned: (conversation: SidebarConversation) => void
}

export function SidebarConversationGroup({
  collapsed,
  conversations,
  currentConversationId,
  error,
  loading,
  menuId,
  renamingId,
  renamingTitle,
  onCancelRename,
  onDelete,
  onNewChat,
  onRenamingTitleChange,
  onRetry,
  onSelect,
  onStartRename,
  onSubmitRename,
  onToggleCollapsed,
  onToggleMenu,
  onTogglePinned,
}: Props) {
  return (
    <div className={`sidebarGroup sidebarConversationsGroup${collapsed ? ' collapsed' : ''}`}>
      <div className="groupHeader">
        <button
          aria-expanded={!collapsed}
          className="sidebarConversationToggle"
          onClick={onToggleCollapsed}
          title={collapsed ? '展开对话记录' : '收起对话记录'}
          type="button"
        >
          <img className={`homeSidebarDisclosure${collapsed ? ' collapsed' : ''}`} src="/home-ui/dropdown.png" alt="" />
          <span>对话记录</span>
        </button>
        <button aria-label="新建对话" className="sidebarGroupMore" onClick={onNewChat} title="新建对话" type="button">
          <img className="sidebarGroupAddIcon" src="/home-ui/add.png" alt="" />
        </button>
      </div>
      {!collapsed ? (
        <div className="sidebarConversationList">
          <SidebarConversationStatus error={error} isEmpty={conversations.length === 0} loading={loading} onRetry={onRetry} />
          {conversations.map((conversation) => (
            <SidebarConversationRow
              conversation={conversation}
              currentConversationId={currentConversationId}
              key={conversation.id}
              menuOpen={menuId === conversation.id}
              onCancelRename={onCancelRename}
              onDelete={onDelete}
              onRenamingTitleChange={onRenamingTitleChange}
              onSelect={onSelect}
              onStartRename={onStartRename}
              onSubmitRename={onSubmitRename}
              onToggleMenu={onToggleMenu}
              onTogglePinned={onTogglePinned}
              renaming={renamingId === conversation.id}
              renamingTitle={renamingTitle}
            />
          ))}
        </div>
      ) : null}
    </div>
  )
}
