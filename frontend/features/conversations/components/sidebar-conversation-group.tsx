import { useMemo, useState } from 'react'
import { Search, X } from 'lucide-react'
import { SidebarConversationRow } from '@/features/conversations/components/sidebar-conversation-row'
import { SidebarConversationStatus } from '@/features/conversations/components/sidebar-conversation-status'
import { displayConversationTitle, type SidebarConversation } from '@/features/conversations/model/sidebar-conversation'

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

/** 时间分组阈值：超过这个数量才启用时间分组，短列表保持平铺 */
const GROUPING_THRESHOLD = 8
const DAY_MS = 24 * 60 * 60 * 1000

type TimeBucket = 'today' | 'week' | 'older'

function timeBucketOf(conversation: SidebarConversation): TimeBucket | null {
  const raw = conversation.updatedAt || conversation.createdAt
  const ts = raw ? Date.parse(raw) : Number.NaN
  if (Number.isNaN(ts)) return 'older'
  const startOfToday = new Date().setHours(0, 0, 0, 0)
  if (ts >= startOfToday) return 'today'
  if (ts >= startOfToday - 7 * DAY_MS) return 'week'
  return 'older'
}

const TIME_LABELS: Record<TimeBucket, string> = {
  today: '今天',
  week: '最近 7 天',
  older: '更早',
}
const TIME_ORDER: TimeBucket[] = ['today', 'week', 'older']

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
  // 组内搜索：输入即过滤本地标题，不打扰后端（10/FR-V2-2 侧边栏体验增强）
  const [searchOpen, setSearchOpen] = useState(false)
  const [searchText, setSearchText] = useState('')

  const filtered = useMemo(() => {
    const keyword = searchText.trim().toLowerCase()
    if (!keyword) return conversations
    return conversations.filter(
      (conversation) =>
        conversation.title.toLowerCase().includes(keyword) ||
        displayConversationTitle(conversation.title).toLowerCase().includes(keyword),
    )
  }, [conversations, searchText])

  /** 置顶恒置前；其余按更新时间分三档（今天 / 最近 7 天 / 更早）。短列表平铺不分档 */
  const grouped = useMemo(() => {
    if (searchText.trim() || filtered.length < GROUPING_THRESHOLD) return null
    const pinned: SidebarConversation[] = []
    const buckets: Record<TimeBucket, SidebarConversation[]> = { today: [], week: [], older: [] }
    for (const conversation of filtered) {
      if (conversation.pinned) {
        pinned.push(conversation)
        continue
      }
      const bucket = timeBucketOf(conversation)
      if (bucket) buckets[bucket].push(conversation)
    }
    return { pinned, buckets }
  }, [filtered, searchText])

  const renderRows = (items: SidebarConversation[]) =>
    items.map((conversation) => (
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
    ))

  const renderGroupedList = () => {
    if (!grouped) return null
    const sections: Array<{ label: string; items: SidebarConversation[] }> = []
    if (grouped.pinned.length) sections.push({ label: '置顶', items: grouped.pinned })
    for (const bucket of TIME_ORDER) {
      if (grouped.buckets[bucket].length) sections.push({ label: TIME_LABELS[bucket], items: grouped.buckets[bucket] })
    }
    return sections.map((section) => (
      <div className="sidebarTimeGroup" key={section.label}>
        <div className="sidebarTimeLabel">{section.label}</div>
        {renderRows(section.items)}
      </div>
    ))
  }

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
        {searchOpen ? (
          <button
            aria-label="关闭搜索"
            className="sidebarGroupMore"
            onClick={() => {
              setSearchOpen(false)
              setSearchText('')
            }}
            title="关闭搜索"
            type="button"
          >
            <X size={13} />
          </button>
        ) : (
          <button
            aria-label="搜索对话"
            className="sidebarGroupMore"
            onClick={() => setSearchOpen(true)}
            title="搜索对话"
            type="button"
          >
            <Search size={13} />
          </button>
        )}
        <button aria-label="新建对话" className="sidebarGroupMore" onClick={onNewChat} title="新建对话" type="button">
          <img className="sidebarGroupAddIcon" src="/home-ui/add.png" alt="" />
        </button>
      </div>
      {searchOpen && !collapsed ? (
        <div className="sidebarSearchRow">
          <input
            aria-label="搜索对话"
            autoFocus
            className="sidebarSearchInput"
            onChange={(event) => setSearchText(event.target.value)}
            placeholder="搜索对话标题"
            type="text"
            value={searchText}
          />
        </div>
      ) : null}
      {!collapsed ? (
        <div className="sidebarConversationList">
          <SidebarConversationStatus error={error} isEmpty={conversations.length === 0} loading={loading} onRetry={onRetry} />
          {searchText.trim() && filtered.length === 0 ? (
            <div className="sidebarTimeLabel">无匹配对话</div>
          ) : grouped ? (
            renderGroupedList()
          ) : (
            renderRows(filtered)
          )}
        </div>
      ) : null}
    </div>
  )
}
