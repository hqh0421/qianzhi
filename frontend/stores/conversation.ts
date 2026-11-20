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

/** 工具折叠台账时长（模块 20 FR-6）：来自 SSE tool:completed 的协议时长 */
export type ToolDurationMap = Record<string, { totalMs: number; count: number }>

interface ConversationStore {
  messages: Message[]
  isGenerating: boolean
  workflowId: string | null
  conversationId: string | null
  contextKey: string
  generationSteps: GenerationStep[]
  generationActivities: GenerationActivity[]
  reasoningDraft: string
  toolDurations: ToolDurationMap

  addUserMessage: (content: string, contextKey?: string) => void
  addAssistantMessage: (content: string, meta?: Pick<Message, 'toolCalls' | 'workflowDiff' | 'metadata'>, contextKey?: string) => void
  updateLastAssistantMessage: (content: string, meta?: Pick<Message, 'toolCalls' | 'workflowDiff' | 'metadata'>, contextKey?: string) => void
  editUserMessage: (messageId: string) => string | null
  setWorkflowContext: (workflowId: string | null, conversationId?: string | null) => void
  startNewChatContext: () => void
  setConversationId: (conversationId: string | null, contextKey?: string) => void
  promoteChatContext: (conversationId: string, contextKey: string) => string
  getContextSnapshot: (contextKey: string) => ConversationSnapshot
  replaceMessages: (messages: Message[], contextKey?: string) => void
  setGenerating: (v: boolean, contextKey?: string) => void
  setGenerationSteps: (steps: GenerationStep[], contextKey?: string) => void
  updateGenerationStep: (stepId: string, update: Partial<GenerationStep>, contextKey?: string) => void
  upsertGenerationStep: (step: GenerationStep, contextKey?: string) => void
  appendGenerationActivity: (activity: Omit<GenerationActivity, 'id'>, contextKey?: string) => void
  appendReasoningDelta: (text: string, contextKey?: string) => void
  clearReasoningDraft: (contextKey?: string) => void
  recordToolDuration: (tool: string, durationMs: number | null, contextKey?: string) => void
  clearGenerationSteps: (contextKey?: string) => void
  clear: () => void
}

let msgId = 0

export type ConversationSnapshot = {
  messages: Message[]
  conversationId: string | null
  workflowId: string | null
  isGenerating: boolean
  generationSteps: GenerationStep[]
  generationActivities: GenerationActivity[]
  reasoningDraft: string
  toolDurations: ToolDurationMap
}

const contextSnapshots: Record<string, ConversationSnapshot> = {}
const activeChatContextKeys: Record<string, string> = {}
let draftContextSeq = 0

function getWorkspaceId() {
  return typeof window === 'undefined'
    ? 'default'
    : localStorage.getItem('qianzhi_workspace_id') || 'default'
}

function getWorkflowContextKey(workflowId: string) {
  return `workspace:${getWorkspaceId()}:workflow:${workflowId}`
}

function getConversationContextKey(conversationId: string) {
  return `workspace:${getWorkspaceId()}:chat:${conversationId}`
}

function createDraftContextKey() {
  return `workspace:${getWorkspaceId()}:chat:draft:${Date.now()}-${++draftContextSeq}`
}

function snapshotState(state: ConversationStore): ConversationSnapshot {
  return {
    messages: state.messages,
    conversationId: state.conversationId,
    workflowId: state.workflowId,
    isGenerating: state.isGenerating,
    generationSteps: state.generationSteps,
    generationActivities: state.generationActivities,
    reasoningDraft: state.reasoningDraft,
    toolDurations: state.toolDurations,
  }
}

function emptySnapshot(contextKey: string): ConversationSnapshot {
  const workflowMarker = ':workflow:'
  const markerIndex = contextKey.indexOf(workflowMarker)
  return {
    messages: [],
    conversationId: null,
    workflowId: markerIndex >= 0 ? contextKey.slice(markerIndex + workflowMarker.length) : null,
    isGenerating: false,
    generationSteps: [],
    generationActivities: [],
    reasoningDraft: '',
    toolDurations: {},
  }
}

type SnapshotUpdater = (snapshot: ConversationSnapshot) => ConversationSnapshot

export const useConversationStore = create<ConversationStore>()((set, get) => {
  const updateContext = (contextKey: string | undefined, updater: SnapshotUpdater) => {
    const current = get()
    const targetKey = contextKey ?? current.contextKey
    if (targetKey === current.contextKey) {
      set(updater(snapshotState(current)))
      return
    }
    contextSnapshots[targetKey] = updater(contextSnapshots[targetKey] ?? emptySnapshot(targetKey))
  }

  return {
  messages: [],
  isGenerating: false,
  workflowId: null,
  conversationId: null,
  contextKey: 'workspace:default:chat:draft:initial',
  generationSteps: [],
  generationActivities: [],
  reasoningDraft: '',
  toolDurations: {},

  addUserMessage: (content, contextKey) => {
    const msg: Message = {
      id: `msg-${++msgId}`,
      role: 'user',
      content,
      timestamp: Date.now(),
    }
    updateContext(contextKey, (snapshot) => ({ ...snapshot, messages: [...snapshot.messages, msg] }))
  },

  addAssistantMessage: (content, meta, contextKey) => {
    const msg: Message = {
      id: `msg-${++msgId}`,
      role: 'assistant',
      content,
      timestamp: Date.now(),
      toolCalls: meta?.toolCalls,
      workflowDiff: meta?.workflowDiff,
      metadata: meta?.metadata,
    }
    updateContext(contextKey, (snapshot) => ({ ...snapshot, messages: [...snapshot.messages, msg] }))
  },

  updateLastAssistantMessage: (content, meta, contextKey) => {
    updateContext(contextKey, (snapshot) => {
      const messages = snapshot.messages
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
        return { ...snapshot, messages: updated }
      }
      const msg: Message = {
        id: `msg-${++msgId}`,
        role: 'assistant',
        content,
        timestamp: Date.now(),
        toolCalls: meta?.toolCalls,
        workflowDiff: meta?.workflowDiff,
        metadata: meta?.metadata,
      }
      return { ...snapshot, messages: [...messages, msg] }
    })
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
    const workspaceId = getWorkspaceId()
    let nextKey: string
    if (workflowId) {
      nextKey = getWorkflowContextKey(workflowId)
    } else if (conversationId) {
      nextKey = getConversationContextKey(conversationId)
      activeChatContextKeys[workspaceId] = nextKey
    } else if (
      current.workflowId === null &&
      current.contextKey.startsWith(`workspace:${workspaceId}:chat:`)
    ) {
      nextKey = current.contextKey
      activeChatContextKeys[workspaceId] = nextKey
    } else {
      nextKey = activeChatContextKeys[workspaceId] ?? createDraftContextKey()
      activeChatContextKeys[workspaceId] = nextKey
    }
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

  startNewChatContext: () => {
    const current = get()
    const workspaceId = getWorkspaceId()
    const nextKey = createDraftContextKey()
    contextSnapshots[current.contextKey] = snapshotState(current)
    activeChatContextKeys[workspaceId] = nextKey
    set({
      contextKey: nextKey,
      workflowId: null,
      conversationId: null,
      messages: [],
      isGenerating: false,
      generationSteps: [],
      generationActivities: [],
    })
  },

  setConversationId: (conversationId, contextKey) => {
    updateContext(contextKey, (snapshot) => ({ ...snapshot, conversationId }))
  },

  promoteChatContext: (conversationId, contextKey) => {
    const current = get()
    const workspaceId = getWorkspaceId()
    const nextKey = getConversationContextKey(conversationId)
    const snapshot = current.contextKey === contextKey
      ? snapshotState(current)
      : contextSnapshots[contextKey] ?? emptySnapshot(contextKey)
    const promoted = { ...snapshot, conversationId }
    delete contextSnapshots[contextKey]
    if (
      current.contextKey === contextKey ||
      activeChatContextKeys[workspaceId] === contextKey
    ) {
      activeChatContextKeys[workspaceId] = nextKey
    }
    if (current.contextKey === contextKey) {
      set({ ...promoted, contextKey: nextKey })
      return nextKey
    }
    contextSnapshots[nextKey] = promoted
    return nextKey
  },

  getContextSnapshot: (contextKey) => {
    const current = get()
    return current.contextKey === contextKey
      ? snapshotState(current)
      : contextSnapshots[contextKey] ?? emptySnapshot(contextKey)
  },

  replaceMessages: (messages, contextKey) => {
    msgId = messages.length
    updateContext(contextKey, (snapshot) => ({ ...snapshot, messages }))
  },

  setGenerating: (v, contextKey) => {
    updateContext(contextKey, (snapshot) => ({ ...snapshot, isGenerating: v }))
  },

  setGenerationSteps: (steps, contextKey) => {
    updateContext(contextKey, (snapshot) => ({ ...snapshot, generationSteps: steps }))
  },

  updateGenerationStep: (stepId, update, contextKey) => {
    updateContext(contextKey, (snapshot) => ({
      ...snapshot,
      generationSteps: snapshot.generationSteps.map((step) => (
        step.stepId === stepId ? { ...step, ...update } : step
      )),
    }))
  },

  upsertGenerationStep: (step, contextKey) => {
    updateContext(contextKey, (snapshot) => {
      const index = snapshot.generationSteps.findIndex((item) => item.stepId === step.stepId)
      if (index >= 0) {
        const next = [...snapshot.generationSteps]
        next[index] = {
          ...next[index],
          ...step,
          label: step.label || next[index].label,
          description: step.description || next[index].description,
        }
        return { ...snapshot, generationSteps: next }
      }
      return { ...snapshot, generationSteps: [...snapshot.generationSteps, step] }
    })
  },

  appendGenerationActivity: (activity, contextKey) => {
    const nextActivity: GenerationActivity = {
      ...activity,
      id: `gen-${Date.now()}-${++activitySeq}`,
    }
    updateContext(contextKey, (snapshot) => {
      const current = snapshot.generationActivities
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
          return { ...snapshot, generationActivities: next }
        }
      }
      return { ...snapshot, generationActivities: [...current, nextActivity].slice(-18) }
    })
  },

  appendReasoningDelta: (text, contextKey) => {
    if (!text) return
    updateContext(contextKey, (snapshot) => ({
      ...snapshot,
      reasoningDraft: snapshot.reasoningDraft + text,
    }))
  },

  clearReasoningDraft: (contextKey) => {
    updateContext(contextKey, (snapshot) => ({ ...snapshot, reasoningDraft: '' }))
  },

  recordToolDuration: (tool, durationMs, contextKey) => {
    if (!tool) return
    updateContext(contextKey, (snapshot) => {
      const current = snapshot.toolDurations[tool] ?? { totalMs: 0, count: 0 }
      return {
        ...snapshot,
        toolDurations: {
          ...snapshot.toolDurations,
          [tool]: {
            totalMs: current.totalMs + (typeof durationMs === 'number' ? durationMs : 0),
            count: current.count + 1,
          },
        },
      }
    })
  },

  clearGenerationSteps: (contextKey) => {
    updateContext(contextKey, (snapshot) => ({
      ...snapshot,
      generationSteps: [],
      generationActivities: [],
      reasoningDraft: '',
      toolDurations: {},
    }))
  },

  clear: () => {
    msgId = 0
    const key = get().contextKey
    delete contextSnapshots[key]
    set({
      messages: [],
      isGenerating: false,
      conversationId: null,
      generationActivities: [],
      generationSteps: [],
      reasoningDraft: '',
      toolDurations: {},
    })
  },
  }
})
