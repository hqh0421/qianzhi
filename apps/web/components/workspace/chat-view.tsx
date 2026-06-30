'use client'

/**
 * 独立聊天界面（参考 Sim "New chat" 视图）。
 * 居中问候 + 输入框 + 建议操作 + 消息历史。
 */

import { FormEvent, useEffect, useRef } from 'react'
import { ArrowUp, Bot, Mic, Paperclip, Plus, Sparkles, Slash, User } from 'lucide-react'
import { useConversationStore, type Message } from '@/stores/conversation'
import { MarkdownRenderer } from '@/components/ui/markdown'
import { LiveGenerationMessage } from '@/components/workspace/copilot-panel'

const suggestedActions = [
  { icon: '🔗', label: '接入企业微信通知' },
  { icon: '📚', label: '增加知识库检索节点' },
  { icon: '⏰', label: '改成工作日 9 点运行' },
  { icon: '📊', label: '把结果写入客户表' },
]

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === 'user'
  return (
    <div className={`chatMessage ${isUser ? 'chatMessageUser' : 'chatMessageAssistant'}`}>
      <div className={`chatMessageAvatar ${isUser ? 'chatAvatarUser' : 'chatAvatarAssistant'}`}>
        {isUser ? <User size={16} /> : <Bot size={16} />}
      </div>
      <div className="chatMessageBody">
        <div className="chatMessageText">
          {isUser ? message.content : <MarkdownRenderer content={message.content} />}
        </div>
        <div className="chatMessageTime">
          {new Date(message.timestamp).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}
        </div>
      </div>
    </div>
  )
}

export function ChatView({
  onSend,
  isGenerating,
}: {
  onSend: (prompt: string) => void
  isGenerating: boolean
}) {
  const messages = useConversationStore((s) => s.messages)
  const generationSteps = useConversationStore((s) => s.generationSteps)
  const generationActivities = useConversationStore((s) => s.generationActivities)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const hasMessages = messages.length > 0

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isGenerating, generationSteps, generationActivities])

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const input = inputRef.current
    if (!input || !input.value.trim() || isGenerating) return
    onSend(input.value.trim())
    input.value = ''
  }

  function handleSuggestionClick(label: string) {
    if (isGenerating) return
    onSend(label)
  }

  function handleInputKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    const input = inputRef.current
    if (!input || !input.value.trim() || isGenerating) return
    onSend(input.value.trim())
    input.value = ''
  }

  return (
    <div className="chatView">
      {/* ── 消息列表（有消息时显示）── */}
      {hasMessages && (
        <div className="chatMessages">
          {messages.map((msg) => (
            <MessageBubble key={msg.id} message={msg} />
          ))}
          {isGenerating && (
            generationSteps.length > 0 || generationActivities.length > 0 ? (
              <LiveGenerationMessage activities={generationActivities} />
            ) : (
              <div className="chatMessage chatMessageAssistant">
                <div className="chatMessageAvatar chatAvatarAssistant">
                  <Sparkles size={16} />
                </div>
                <div className="chatMessageBody">
                  <div className="chatMessageText chatTyping">
                    <span className="typingDot" />
                    <span className="typingDot" />
                    <span className="typingDot" />
                  </div>
                </div>
              </div>
            )
          )}
          <div ref={messagesEndRef} />
        </div>
      )}

      {/* ── 居中问候（无消息时）── */}
      {!hasMessages && (
        <div className="chatGreeting">
          <h1>千智，能帮你做什么？</h1>
          <p>描述你想自动化的业务流程，我会为你生成工作流。</p>
        </div>
      )}

      {/* ── 输入区 ── */}
      <div className="chatInputArea">
        <form className="chatInputForm" id="chat-form" onSubmit={handleSubmit}>
          <textarea
            ref={inputRef}
            className="chatInput"
            disabled={isGenerating}
            onKeyDown={handleInputKeyDown}
            placeholder="给千智发送消息，描述你要自动化的业务流程"
            rows={2}
          />
        </form>
        <div className="chatInputToolbar">
          <div className="chatToolbarLeft">
            <button type="button" className="chatToolbarBtn" title="添加"><Plus size={17} /></button>
            <button type="button" className="chatToolbarBtn" title="附件"><Paperclip size={17} /></button>
            <button type="button" className="chatToolbarBtn" title="斜杠命令"><Slash size={17} /></button>
          </div>
          <div className="chatToolbarRight">
            <button type="button" className="chatToolbarBtn" title="语音"><Mic size={17} /></button>
            <button
              type="submit"
              className="chatSendCircle"
              disabled={isGenerating}
              form="chat-form"
              title="发送"
              onClick={handleSubmit}
            >
              <ArrowUp size={18} strokeWidth={2.5} />
            </button>
          </div>
        </div>

        {/* ── 建议操作 ── */}
        {!hasMessages && (
          <div className="chatSuggestions">
            <span className="chatSuggestionsLabel">建议操作</span>
            <div className="chatSuggestionsGrid">
              {suggestedActions.map((action) => (
                <button
                  key={action.label}
                  className="chatSuggestionItem"
                  disabled={isGenerating}
                  onClick={() => handleSuggestionClick(action.label)}
                  type="button"
                >
                  <span>{action.icon}</span>
                  <span>{action.label}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
