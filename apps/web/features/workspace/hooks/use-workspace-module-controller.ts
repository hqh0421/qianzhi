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
    restoreSidebarCollapseState()
    if (requestedNewChat) {
      setActiveModule('chat')
    } else if (requestedModule === 'workflow') {
      setActiveModule('workflow')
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
