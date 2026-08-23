import { Pin } from 'lucide-react'
import { displayConversationTitle, type SidebarConversation } from '@/features/conversations/model/sidebar-conversation'

type Props = {
  conversation: SidebarConversation
  currentConversationId: string | null
  menuOpen: boolean
  renaming: boolean
  renamingTitle: string
  onCancelRename: () => void
  onDelete: (conversation: SidebarConversation) => void
  onRenamingTitleChange: (title: string) => void
  onSelect: (conversation: SidebarConversation) => void
  onStartRename: (conversation: SidebarConversation) => void
  onSubmitRename: (conversation: SidebarConversation) => Promise<void>
  onToggleMenu: (conversation: SidebarConversation) => void
  onTogglePinned: (conversation: SidebarConversation) => void
}

export function SidebarConversationRow({
  conversation: conv,
  currentConversationId,
  menuOpen,
  renaming,
  renamingTitle,
  onCancelRename,
  onDelete,
  onRenamingTitleChange,
  onSelect,
  onStartRename,
  onSubmitRename,
  onToggleMenu,
  onTogglePinned,
}: Props) {
  return (
    <div
      className={`sidebarConversationItem ${currentConversationId === conv.id ? 'active' : ''}${menuOpen ? ' menuOpen' : ''}`}
      data-conversation-menu
    >
      {renaming ? (
        <form
          className="sidebarConversationRename"
          onSubmit={(event) => {
            event.preventDefault()
            void onSubmitRename(conv)
          }}
        >
          {conv.pinned ? <Pin size={13} className="sidebarConversationPin" /> : <img className="homeSidebarListIcon" src="/home-ui/conversation-record.png" alt="" />}
          <input
            aria-label="会话名称"
            autoFocus
            maxLength={200}
            onBlur={() => void onSubmitRename(conv)}
            onChange={(event) => onRenamingTitleChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                void onSubmitRename(conv)
              } else if (event.key === 'Escape') {
                onCancelRename()
                event.currentTarget.blur()
              }
            }}
            value={renamingTitle}
          />
        </form>
      ) : (
        <button className="sidebarConversationBtn" onClick={() => onSelect(conv)} title={displayConversationTitle(conv.title)} type="button">
          {conv.pinned ? <Pin size={13} className="sidebarConversationPin" /> : <img className="homeSidebarListIcon" src="/home-ui/conversation-record.png" alt="" />}
          <span className="sidebarConversationTitle">{displayConversationTitle(conv.title)}</span>
        </button>
      )}
      {!renaming ? (
        <button
          aria-expanded={menuOpen}
          aria-label={`管理会话：${displayConversationTitle(conv.title)}`}
          className="sidebarConversationMore"
          onClick={(event) => {
            event.stopPropagation()
            onToggleMenu(conv)
          }}
          title="更多操作"
          type="button"
        >
          <img src={menuOpen ? '/home-ui/conversation-more-active.png' : '/home-ui/conversation-more.png'} alt="" />
        </button>
      ) : null}
      {menuOpen ? (
        <div className="sidebarConversationMenu" role="menu">
          <button onClick={() => onStartRename(conv)} role="menuitem" type="button"><img src="/home-ui/workflow-rename.png" alt="" />重命名</button>
          <button onClick={() => onTogglePinned(conv)} role="menuitem" type="button">
            <img src="/home-ui/workflow-pin.png" alt="" />
            {conv.pinned ? '取消置顶' : '置顶'}
          </button>
          <button className="danger" onClick={() => onDelete(conv)} role="menuitem" type="button"><img src="/home-ui/workflow-delete.png" alt="" />删除</button>
        </div>
      ) : null}
    </div>
  )
}
