/**
 * Conversation Store（多轮对话管理）。
 * 管理对话历史消息，支持新对话、追问、上下文。
 */

import { create } from 'zustand'

export type MessageRole = 'user' | 'assistant' | 'system'

export interface Message {
  id: string
  role: MessageRole
  content: string
  timestamp: number
}

interface ConversationStore {
  messages: Message[]
  isGenerating: boolean

  addUserMessage: (content: string) => void
  addAssistantMessage: (content: string) => void
  setGenerating: (v: boolean) => void
  clear: () => void
}

let msgId = 0

export const useConversationStore = create<ConversationStore>()((set, get) => ({
  messages: [],
  isGenerating: false,

  addUserMessage: (content) => {
    const msg: Message = {
      id: `msg-${++msgId}`,
      role: 'user',
      content,
      timestamp: Date.now(),
    }
    set({ messages: [...get().messages, msg] })
  },

  addAssistantMessage: (content) => {
    const msg: Message = {
      id: `msg-${++msgId}`,
      role: 'assistant',
      content,
      timestamp: Date.now(),
    }
    set({ messages: [...get().messages, msg] })
  },

  setGenerating: (v) => set({ isGenerating: v }),

  clear: () => {
    msgId = 0
    set({ messages: [], isGenerating: false })
  },
}))
