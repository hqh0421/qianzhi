'use client'

import { X } from 'lucide-react'
import type { Message } from '@/stores/conversation'

export function ConversationInputHistory({
  messages,
  activeMessageId,
  open,
  onClose,
  onSelect,
}: {
  messages: Message[]
  activeMessageId: string | null
  open: boolean
  onClose: () => void
  onSelect: (messageId: string) => void
}) {
  const userMessages = messages.filter((message) => message.role === 'user' && message.content.trim())

  return (
    <>
      {open ? <button className="chatHistoryBackdrop" onClick={onClose} aria-label="关闭输入历史" type="button" /> : null}
      <aside className={`chatInputHistory${open ? ' open' : ''}`} aria-label="本轮输入历史">
        <button className="chatInputHistoryClose" onClick={onClose} title="收起输入历史" type="button">
          <X size={16} />
        </button>

        <div className="chatInputHistoryList">
          {userMessages.map((message) => {
            const active = activeMessageId === message.id
            return (
              <div className={`chatInputHistoryItem${active ? ' active' : ''}`} key={message.id}>
                <button
                  className="chatInputHistoryJump"
                  aria-current={active ? 'step' : undefined}
                  onClick={() => onSelect(message.id)}
                  title={message.content}
                  type="button"
                >
                  <span className="chatInputHistoryText">{message.content}</span>
                </button>
                <span className="chatInputHistoryMarker" aria-hidden="true" />
              </div>
            )
          })}
          {userMessages.length === 0 ? <div className="chatInputHistoryEmpty">暂无输入</div> : null}
        </div>
      </aside>
    </>
  )
}
