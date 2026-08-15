import { useCallback, useState } from 'react'

const CONVERSATIONS_COLLAPSED_KEY = 'qianzhi_sidebar_conversations_collapsed'
const WORKFLOWS_COLLAPSED_KEY = 'qianzhi_sidebar_workflows_collapsed'

export function useSidebarCollapseState() {
  const [isConversationHistoryCollapsed, setIsConversationHistoryCollapsed] = useState(false)
  const [isWorkflowListCollapsed, setIsWorkflowListCollapsed] = useState(false)

  const restoreSidebarCollapseState = useCallback(() => {
    setIsConversationHistoryCollapsed(localStorage.getItem(CONVERSATIONS_COLLAPSED_KEY) === 'true')
    setIsWorkflowListCollapsed(localStorage.getItem(WORKFLOWS_COLLAPSED_KEY) === 'true')
  }, [])

  const toggleConversationHistory = useCallback(() => {
    setIsConversationHistoryCollapsed((current) => {
      const next = !current
      localStorage.setItem(CONVERSATIONS_COLLAPSED_KEY, String(next))
      return next
    })
  }, [])

  const toggleWorkflowList = useCallback(() => {
    setIsWorkflowListCollapsed((current) => {
      const next = !current
      localStorage.setItem(WORKFLOWS_COLLAPSED_KEY, String(next))
      return next
    })
  }, [])

  return {
    isConversationHistoryCollapsed,
    isWorkflowListCollapsed,
    restoreSidebarCollapseState,
    toggleConversationHistory,
    toggleWorkflowList,
  }
}
