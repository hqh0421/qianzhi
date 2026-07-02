'use client'

/**
 * 对话历史列表组件。
 * 展示 workspace_agent / file_agent / knowledge_agent 的历史会话。
 * 支持切换会话和新建对话。
 */

import { useEffect, useState } from 'react'
import { MessageSquare, Plus } from 'lucide-react'
import { apiGet } from '@/lib/api'

interface ConversationInfo {
  id: string
  title: string
  surface: string
  scopeType: string
  scopeId?: string
  createdAt: string
  updatedAt: string
}

interface ConversationHistoryProps {
  surface?: string
  currentConversationId?: string | null
  onSelectConversation: (conversation: ConversationInfo) => void
  onNewConversation: () => void
}

export function ConversationHistory({
  surface = 'workspace_agent',
  currentConversationId,
  onSelectConversation,
  onNewConversation,
}: ConversationHistoryProps) {
  const [conversations, setConversations] = useState<ConversationInfo[]>([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    void loadConversations()
  }, [surface])

  async function loadConversations() {
    setLoading(true)
    try {
      const data = await apiGet<{ conversations: ConversationInfo[] }>(
        `/conversations/conversations?surface=${encodeURIComponent(surface)}&limit=30`,
      )
      setConversations(data.conversations || [])
    } catch {
      setConversations([])
    } finally {
      setLoading(false)
    }
  }

  function formatTime(dateStr: string) {
    if (!dateStr) return ''
    const d = new Date(dateStr)
    const now = new Date()
    const diff = now.getTime() - d.getTime()
    const hours = Math.floor(diff / 3600000)
    if (hours < 1) return '刚刚'
    if (hours < 24) return `${hours}小时前`
    const days = Math.floor(hours / 24)
    if (days < 7) return `${days}天前`
    return d.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
  }

  return (
    <div className="conversationHistory">
      <div className="conversationHistoryHeader">
        <span>对话历史</span>
        <button className="conversationHistoryNew" onClick={onNewConversation} title="新对话" type="button">
          <Plus size={14} />
        </button>
      </div>

      <div className="conversationHistoryList">
        {loading && conversations.length === 0 && (
          <div className="conversationHistoryEmpty">加载中...</div>
        )}
        {!loading && conversations.length === 0 && (
          <div className="conversationHistoryEmpty">暂无对话记录</div>
        )}
        {conversations.map((conv) => (
          <button
            key={conv.id}
            className={`conversationHistoryItem ${currentConversationId === conv.id ? 'active' : ''}`}
            onClick={() => onSelectConversation(conv)}
            type="button"
          >
            <MessageSquare size={14} className="conversationHistoryIcon" />
            <div className="conversationHistoryContent">
              <span className="conversationHistoryTitle">{conv.title || '未命名对话'}</span>
              <span className="conversationHistoryTime">{formatTime(conv.updatedAt || conv.createdAt)}</span>
            </div>
          </button>
        ))}
      </div>
    </div>
  )
}
