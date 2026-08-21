import { useCallback, useEffect, useRef, useState } from 'react'
import {
  deleteConversation,
  listConversationMessages,
  listWorkspaceAgentConversations,
  patchConversation,
  renameConversation,
} from '@/features/conversations/api/conversations'
import { getErrorMessage, sortPinnedItems, type SidebarConversation, type WorkspaceModule } from '@/features/workspace/model/workspace-page'
import { useConversationStore } from '@/stores/conversation'
import { useToastStore } from '@/stores/toast'
import { conversationPath, pushWorkspaceRecordPath } from '@/features/workspace/model/workspace-route'

type Options = {
  activeModule: WorkspaceModule
  setActiveModule: (module: WorkspaceModule) => void
}

export function useConversationListController({ activeModule, setActiveModule }: Options) {
  const [conversations, setConversations] = useState<SidebarConversation[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [menuId, setMenuId] = useState<string | null>(null)
  const [renamingId, setRenamingId] = useState<string | null>(null)
  const [renamingTitle, setRenamingTitle] = useState('')
  const renameCancelledRef = useRef(false)

  const loadConversations = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await listWorkspaceAgentConversations()
      setConversations(data.conversations || [])
    } catch (loadError) {
      setError(getErrorMessage(loadError, '加载对话记录失败'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (activeModule === 'chat') void loadConversations()
  }, [activeModule, loadConversations])

  useEffect(() => {
    if (!menuId) return
    function closeConversationMenu(event: PointerEvent) {
      if (!(event.target as HTMLElement).closest('[data-conversation-menu]')) setMenuId(null)
    }
    document.addEventListener('pointerdown', closeConversationMenu)
    return () => document.removeEventListener('pointerdown', closeConversationMenu)
  }, [menuId])

  const deleteConversationById = useCallback(async (conversationId: string) => {
    setMenuId(null)
    try {
      await deleteConversation(conversationId)
      setConversations((current) => current.filter((conversation) => conversation.id !== conversationId))
      const current = useConversationStore.getState()
      if (current.conversationId === conversationId) {
        current.clear()
        pushWorkspaceRecordPath('/chat/new')
      }
      return true
    } catch (deleteError) {
      useToastStore.getState().addToast('error', getErrorMessage(deleteError, '删除会话失败'))
      return false
    }
  }, [])

  const updateConversation = useCallback(async (
    conversation: SidebarConversation,
    patch: { title?: string; pinned?: boolean },
  ) => {
    try {
      const data = await patchConversation(conversation.id, patch)
      setConversations((current) => sortPinnedItems(
        current.map((item) => item.id === conversation.id ? data.conversation : item),
      ))
      return true
    } catch (updateError) {
      useToastStore.getState().addToast('error', getErrorMessage(updateError, '更新会话失败'))
      return false
    }
  }, [])

  const startRename = useCallback((conversation: SidebarConversation) => {
    renameCancelledRef.current = false
    setRenamingId(conversation.id)
    setRenamingTitle(conversation.title || '')
    setMenuId(null)
  }, [])

  const cancelRename = useCallback(() => {
    renameCancelledRef.current = true
  }, [])

  const submitRename = useCallback(async (conversation: SidebarConversation) => {
    if (renamingId !== conversation.id) return
    const cancelled = renameCancelledRef.current
    renameCancelledRef.current = false
    const title = renamingTitle.trim()
    setRenamingId(null)
    setRenamingTitle('')
    if (cancelled || !title || title === conversation.title) return
    await updateConversation(conversation, { title })
  }, [renamingId, renamingTitle, updateConversation])

  const renameConversationByPrompt = useCallback(async (conversationId: string) => {
    const conversation = conversations.find((item) => item.id === conversationId)
    if (!conversation) return
    const title = window.prompt('重命名对话', conversation.title || '未命名对话')?.trim()
    setMenuId(null)
    if (!title || title === conversation.title) return
    try {
      const data = await renameConversation(conversationId, title)
      setConversations((items) => items.map((item) => (
        item.id === conversationId
          ? { ...item, title: data.conversation.title, updatedAt: data.conversation.updatedAt }
          : item
      )))
    } catch {
      useToastStore.getState().addToast('error', '重命名对话失败，请稍后重试')
    }
  }, [conversations])

  const selectConversation = useCallback((conversation: { id: string; surface: string }) => {
    const conversationStore = useConversationStore.getState()
    conversationStore.setWorkflowContext(null, conversation.id)
    const targetContextKey = useConversationStore.getState().contextKey
    setActiveModule('chat')
    pushWorkspaceRecordPath(conversationPath(conversation.id))
    void (async () => {
      try {
        const data = await listConversationMessages(conversation.id)
        const latestStore = useConversationStore.getState()
        if (latestStore.getContextSnapshot(targetContextKey).isGenerating) return
        latestStore.replaceMessages(
          (data.messages || [])
            .filter((message) => message.role === 'user' || message.role === 'assistant')
            .map((message) => ({
              id: message.id,
              role: message.role as 'user' | 'assistant',
              content: message.content || '',
              timestamp: message.createdAt ? new Date(message.createdAt).getTime() : Date.now(),
              toolCalls: (message.toolCalls as any[]) || [],
              workflowDiff: (message.workflowDiff as any) || undefined,
              metadata: message.metadata || {},
            })),
          targetContextKey,
        )
      } catch {
        // 保留本地快照；后台流仍可能在该会话继续写入。
      }
    })()
  }, [setActiveModule])

  const toggleMenu = useCallback((conversation: SidebarConversation) => {
    setMenuId((current) => current === conversation.id ? null : conversation.id)
  }, [])

  const togglePinned = useCallback((conversation: SidebarConversation) => {
    setMenuId(null)
    void updateConversation(conversation, { pinned: !conversation.pinned })
  }, [updateConversation])

  const upsertConversation = useCallback((conversation: SidebarConversation) => {
    setConversations((current) => sortPinnedItems([
      conversation,
      ...current.filter((item) => item.id !== conversation.id),
    ]))
  }, [])

  return {
    cancelRename,
    conversations,
    deleteConversationById,
    error,
    loadConversations,
    loading,
    menuId,
    renameConversationByPrompt,
    renamingId,
    renamingTitle,
    selectConversation,
    setMenuId,
    setRenamingTitle,
    startRename,
    submitRename,
    toggleMenu,
    togglePinned,
    upsertConversation,
  }
}
