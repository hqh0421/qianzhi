import type { ReactNode } from 'react'

type Props = {
  content: ReactNode
  hydrated: boolean
  isFullscreen: boolean
  isSidebarCollapsed: boolean
  sidebar: ReactNode
}

export function WorkspaceShell({
  content,
  hydrated,
  isFullscreen,
  isSidebarCollapsed,
  sidebar,
}: Props) {
  if (!hydrated) return <main className="simShell" />

  return (
    <main className={`simShell${isSidebarCollapsed ? ' sidebarCollapsed' : ''}${isFullscreen ? ' canvasFullscreen' : ''}`}>
      {sidebar}
      {content}
    </main>
  )
}
