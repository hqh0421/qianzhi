import { useCallback, useState, type PointerEvent as ReactPointerEvent } from 'react'

export function useWorkspaceLayoutState() {
  const [rightTab, setRightTab] = useState<'copilot' | 'config'>('copilot')
  const [rightPanelWidth, setRightPanelWidth] = useState(414)
  const [terminalHeight, setTerminalHeight] = useState(258)
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false)

  const resizeRightPanel = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault()
    const startX = event.clientX
    const startWidth = rightPanelWidth
    const studio = event.currentTarget.closest<HTMLElement>('.workflowStudio')
    let nextWidth = startWidth
    const onMove = (moveEvent: PointerEvent) => {
      nextWidth = Math.max(340, Math.min(720, startWidth - (moveEvent.clientX - startX)))
      studio?.style.setProperty('--right-panel-width', `${nextWidth}px`)
    }
    const onUp = () => {
      setRightPanelWidth(nextWidth)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }, [rightPanelWidth])

  const resizeTerminal = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault()
    const startY = event.clientY
    const startHeight = terminalHeight
    const canvasPane = event.currentTarget.closest<HTMLElement>('.canvasPane')
    let nextHeight = startHeight
    const onMove = (moveEvent: PointerEvent) => {
      const maxHeight = Math.max(280, Math.min(560, window.innerHeight * .68))
      nextHeight = Math.max(180, Math.min(maxHeight, startHeight - (moveEvent.clientY - startY)))
      canvasPane?.style.setProperty('--terminal-height', `${nextHeight}px`)
    }
    const onUp = () => {
      setTerminalHeight(nextHeight)
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerup', onUp)
    }
    document.body.style.cursor = 'row-resize'
    document.body.style.userSelect = 'none'
    window.addEventListener('pointermove', onMove)
    window.addEventListener('pointerup', onUp)
  }, [terminalHeight])

  return {
    isSidebarCollapsed,
    resizeRightPanel,
    resizeTerminal,
    rightPanelWidth,
    rightTab,
    setIsSidebarCollapsed,
    setRightTab,
    terminalHeight,
  }
}
