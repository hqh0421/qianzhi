export type SidebarConversation = {
  id: string
  title: string
  surface: string
  pinned: boolean
  pinnedAt?: string | null
  createdAt: string
  updatedAt: string
}

export function displayConversationTitle(title: string) {
  const normalized = (title || '')
    .replace(/^\s*(?:#{1,6}\s*|\d+[.)、]\s*|[-+]\s*)/, '')
    .replace(/[*_`~]+/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  return normalized || '未命名对话'
}
