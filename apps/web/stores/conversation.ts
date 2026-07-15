/**
 * Conversation Store（多轮对话管理）。
 * 管理对话历史消息，支持新对话、追问、上下文。
 */

import { create } from 'zustand'

let activitySeq = 0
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

export interface GenerationActivity {
  id: string
  title: string
  detail: string
  kind: 'start' | 'info' | 'analysis' | 'success' | 'error' | 'heartbeat' | 'subagent' | 'tool'
  stepId?: string
  timestamp: number
}

interface ConversationStore {
  messages: Message[]
  isGenerating: boolean
  workflowId: string | null
  conversationId: string | null
  contextKey: string
  generationSteps: GenerationStep[]
  generationActivities: GenerationActivity[]

  addUserMessage: (content: string) => void
  addAssistantMessage: (content: string, meta?: Pick<Message, 'toolCalls' | 'workflowDiff' | 'metadata'>) => void
  updateLastAssistantMessage: (content: string, meta?: Pick<Message, 'toolCalls' | 'workflowDiff' | 'metadata'>) => void
  editUserMessage: (messageId: string) => string | null
  setWorkflowContext: (workflowId: string | null, conversationId?: string | null) => void
  replaceMessages: (messages: Message[]) => void
  setGenerating: (v: boolean) => void
  setGenerationSteps: (steps: GenerationStep[]) => void
  updateGenerationStep: (stepId: string, update: Partial<GenerationStep>) => void
  upsertGenerationStep: (step: GenerationStep) => void
  appendGenerationActivity: (activity: Omit<GenerationActivity, 'id'>) => void
  clearGenerationSteps: () => void
  clear: () => void
}

let msgId = 0

type ConversationSnapshot = {
  messages: Message[]
  conversationId: string | null
  workflowId: string | null
  isGenerating: boolean
  generationSteps: GenerationStep[]
  generationActivities: GenerationActivity[]
}

const contextSnapshots: Record<string, ConversationSnapshot> = {}

function getContextKey(workflowId: string | null) {
  const workspaceId = typeof window === 'undefined'
    ? 'default'
    : localStorage.getItem('qianzhi_workspace_id') || 'default'
  return workflowId
    ? `workspace:${workspaceId}:workflow:${workflowId}`
    : `workspace:${workspaceId}:chat`
}

function snapshotState(state: ConversationStore): ConversationSnapshot {
  return {
    messages: state.messages,
    conversationId: state.conversationId,
    workflowId: state.workflowId,
    isGenerating: state.isGenerating,
    generationSteps: state.generationSteps,
    generationActivities: state.generationActivities,
  }
}

export const useConversationStore = create<ConversationStore>()((set, get) => ({
  messages: [],
  isGenerating: false,
  workflowId: null,
  conversationId: null,
  contextKey: 'workspace:default:chat',
  generationSteps: [],
  generationActivities: [],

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

  updateLastAssistantMessage: (content, meta) => {
    const messages = get().messages
    const lastIdx = messages.length - 1
    if (lastIdx >= 0 && messages[lastIdx].role === 'assistant') {
      const updated = [...messages]
      updated[lastIdx] = {
        ...updated[lastIdx],
        content,
        toolCalls: meta?.toolCalls ?? updated[lastIdx].toolCalls,
        workflowDiff: meta?.workflowDiff ?? updated[lastIdx].workflowDiff,
        metadata: meta?.metadata ? { ...updated[lastIdx].metadata, ...meta.metadata } : updated[lastIdx].metadata,
      }
      set({ messages: updated })
    } else {
      const msg: Message = {
        id: `msg-${++msgId}`,
        role: 'assistant',
        content,
        timestamp: Date.now(),
        toolCalls: meta?.toolCalls,
        workflowDiff: meta?.workflowDiff,
        metadata: meta?.metadata,
      }
      set({ messages: [...messages, msg] })
    }
  },

  editUserMessage: (messageId) => {
    const messages = get().messages
    const idx = messages.findIndex((m) => m.id === messageId)
    if (idx < 0) return null
    const content = messages[idx].content
    // 移除该消息及之后的所有消息（编辑后重新发送）
    set({ messages: messages.slice(0, idx) })
    return content
  },

  setWorkflowContext: (workflowId, conversationId) => {
    const current = get()
    const nextKey = getContextKey(workflowId)
    if (current.contextKey !== nextKey) {
      contextSnapshots[current.contextKey] = snapshotState(current)
      const cached = contextSnapshots[nextKey]
      msgId = cached?.messages.length || 0
      set({
        contextKey: nextKey,
        workflowId,
        conversationId: conversationId !== undefined ? conversationId : cached?.conversationId ?? null,
        messages: cached?.messages ?? [],
        isGenerating: cached?.isGenerating ?? false,
        generationSteps: cached?.generationSteps ?? [],
        generationActivities: cached?.generationActivities ?? [],
      })
      return
    }
    set({
      workflowId,
      conversationId: conversationId !== undefined ? conversationId : current.conversationId,
    })
  },

  replaceMessages: (messages) => {
    msgId = messages.length
    set({ messages })
  },

  setGenerating: (v) => set({ isGenerating: v }),

  setGenerationSteps: (steps) => set({ generationSteps: steps }),

  updateGenerationStep: (stepId, update) => {
    const steps = get().generationSteps.map((s) => (s.stepId === stepId ? { ...s, ...update } : s))
    set({ generationSteps: steps })
  },

  upsertGenerationStep: (step) => {
    const steps = get().generationSteps
    const index = steps.findIndex((item) => item.stepId === step.stepId)
    if (index >= 0) {
      const next = [...steps]
      next[index] = {
        ...next[index],
        ...step,
        label: step.label || next[index].label,
        description: step.description || next[index].description,
      }
      set({ generationSteps: next })
      return
    }
    set({ generationSteps: [...steps, step] })
  },

  appendGenerationActivity: (activity) => {
    const current = get().generationActivities
    const nextActivity: GenerationActivity = {
      ...activity,
      id: `gen-${Date.now()}-${++activitySeq}`,
    }
    const shouldCoalesce = activity.kind === 'heartbeat' || activity.kind === 'info' || activity.kind === 'analysis'
    if (shouldCoalesce) {
      const existingIndex = [...current].reverse().findIndex((item) => (
        item.kind === activity.kind &&
        item.title === activity.title &&
        (item.stepId || '') === (activity.stepId || '')
      ))
      if (existingIndex >= 0) {
        const index = current.length - 1 - existingIndex
        const next = [...current]
        next[index] = { ...next[index], ...activity, timestamp: activity.timestamp }
        set({ generationActivities: next })
        return
      }
    }
    const trimmed = [...current, nextActivity].slice(-18)
    set({ generationActivities: trimmed })
  },

  clearGenerationSteps: () => set({ generationSteps: [], generationActivities: [] }),

  clear: () => {
    msgId = 0
    const key = get().contextKey
    delete contextSnapshots[key]
    set({ messages: [], isGenerating: false, conversationId: null, generationActivities: [], generationSteps: [] })
  },
}))
