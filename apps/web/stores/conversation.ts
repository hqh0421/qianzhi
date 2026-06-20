/**
 * Conversation Store（多轮对话管理）。
 * 管理对话历史消息，支持新对话、追问、上下文。
 */

import { create } from 'zustand'
import type { WorkflowCopilotToolCall, WorkflowDiff } from '@/lib/workflows'

export type MessageRole = 'user' | 'assistant' | 'system'

export interface Message {
  id: string
  role: MessageRole
  content: string
  timestamp: number
  toolCalls?: WorkflowCopilotToolCall[]
  workflowDiff?: WorkflowDiff
  metadata?: Record<string, unknown>
}

export interface GenerationStep {
  stepId: string
  label: string
  description: string
  status: 'pending' | 'running' | 'completed' | 'error'
  detail?: string
  error?: string
}

interface ConversationStore {
  messages: Message[]
  isGenerating: boolean
  workflowId: string | null
  conversationId: string | null
  generationSteps: GenerationStep[]

  addUserMessage: (content: string) => void
  addAssistantMessage: (content: string, meta?: Pick<Message, 'toolCalls' | 'workflowDiff' | 'metadata'>) => void
  updateLastAssistantMessage: (content: string) => void
  setWorkflowContext: (workflowId: string | null, conversationId?: string | null) => void
  setGenerating: (v: boolean) => void
  setGenerationSteps: (steps: GenerationStep[]) => void
  updateGenerationStep: (stepId: string, update: Partial<GenerationStep>) => void
  clearGenerationSteps: () => void
  clear: () => void
}

let msgId = 0

export const useConversationStore = create<ConversationStore>()((set, get) => ({
  messages: [],
  isGenerating: false,
  workflowId: null,
  conversationId: null,
  generationSteps: [],

  addUserMessage: (content) => {
    const msg: Message = {
      id: `msg-${++msgId}`,
      role: 'user',
      content,
      timestamp: Date.now(),
    }
    set({ messages: [...get().messages, msg] })
  },

  addAssistantMessage: (content, meta) => {
    const msg: Message = {
      id: `msg-${++msgId}`,
      role: 'assistant',
      content,
      timestamp: Date.now(),
      toolCalls: meta?.toolCalls,
      workflowDiff: meta?.workflowDiff,
      metadata: meta?.metadata,
    }
    set({ messages: [...get().messages, msg] })
  },

  updateLastAssistantMessage: (content) => {
    const messages = get().messages
    const lastIdx = messages.length - 1
    if (lastIdx >= 0 && messages[lastIdx].role === 'assistant') {
      const updated = [...messages]
      updated[lastIdx] = { ...updated[lastIdx], content }
      set({ messages: updated })
    } else {
      const msg: Message = { id: `msg-${++msgId}`, role: 'assistant', content, timestamp: Date.now() }
      set({ messages: [...messages, msg] })
    }
  },

  setWorkflowContext: (workflowId, conversationId) => {
    const current = get()
    if (current.workflowId && workflowId && current.workflowId !== workflowId) {
      msgId = 0
      set({ workflowId, conversationId: conversationId ?? null, messages: [], isGenerating: false })
      return
    }
    set({ workflowId, conversationId: conversationId ?? current.conversationId })
  },

  setGenerating: (v) => set({ isGenerating: v }),

  setGenerationSteps: (steps) => set({ generationSteps: steps }),

  updateGenerationStep: (stepId, update) => {
    const steps = get().generationSteps.map((s) => (s.stepId === stepId ? { ...s, ...update } : s))
    set({ generationSteps: steps })
  },

  clearGenerationSteps: () => set({ generationSteps: [] }),

  clear: () => {
    msgId = 0
    set({ messages: [], isGenerating: false, conversationId: null })
  },
}))
