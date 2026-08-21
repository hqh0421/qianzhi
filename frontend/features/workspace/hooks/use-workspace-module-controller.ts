import { useEffect, useState } from 'react'
import type { WorkspaceModule } from '@/features/workspace/model/workspace-page'

type Options = {
  restoreSidebarCollapseState: () => void
}

export function useWorkspaceModuleController({ restoreSidebarCollapseState }: Options) {
  const [activeModule, setActiveModule] = useState<WorkspaceModule>('chat')
  const [hydrated, setHydrated] = useState(false)

  useEffect(() => {
    const saved = localStorage.getItem('qianzhi_activeModule')
    const requestedModule = new URLSearchParams(window.location.search).get('module')
    const requestedNewChat = window.location.pathname === '/chat/new'
    const requestedConversation = /^\/conversations\/[^/]+\/?$/.test(window.location.pathname)
    const requestedWorkflow = /^\/workflows\/[^/]+\/?$/.test(window.location.pathname)
    const requestedLogs = /^\/logs(?:\/[^/]+)?\/?$/.test(window.location.pathname)
    restoreSidebarCollapseState()
    if (requestedNewChat || requestedConversation) {
      setActiveModule('chat')
    } else if (requestedWorkflow || requestedModule === 'workflow') {
      setActiveModule('workflow')
    } else if (requestedLogs || requestedModule === 'logs') {
      setActiveModule('logs')
    } else if (saved === 'workflow' || saved === 'logs' || saved === 'chat') {
      setActiveModule(saved)
    } else if (saved === 'agents' || saved === 'integrations') {
      localStorage.setItem('qianzhi_activeModule', 'chat')
    }
    setHydrated(true)
  }, [restoreSidebarCollapseState])

  useEffect(() => {
    if (!hydrated) return
    localStorage.setItem('qianzhi_activeModule', activeModule)
  }, [activeModule, hydrated])

  return { activeModule, hydrated, setActiveModule }
}
