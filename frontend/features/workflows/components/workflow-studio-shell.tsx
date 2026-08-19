import type { CSSProperties, PointerEventHandler, ReactNode } from 'react'

type Props = {
  canvasToolbar: ReactNode
  isFullscreen: boolean
  onResizeRightPanel: PointerEventHandler<HTMLDivElement>
  onResizeTerminal: PointerEventHandler<HTMLDivElement>
  rightPanel: ReactNode
  rightPanelWidth: number
  runProgressBar: ReactNode
  terminalPanel: ReactNode
  terminalHeight: number
  workflowCanvas: ReactNode
}

export function WorkflowStudioShell({
  canvasToolbar,
  isFullscreen,
  onResizeRightPanel,
  onResizeTerminal,
  rightPanel,
  rightPanelWidth,
  runProgressBar,
  terminalPanel,
  terminalHeight,
  workflowCanvas,
}: Props) {
  return (
    <div className="workflowStudio" style={{ '--right-panel-width': `${rightPanelWidth}px` } as CSSProperties}>
      <div className="canvasPane" style={{ '--terminal-height': `${terminalHeight}px` } as CSSProperties}>
        <div className="workflowMainGrid blockLibraryCollapsed">
          <section className="reactFlowCanvasPane">
            {canvasToolbar}
            {runProgressBar}
            {workflowCanvas}
          </section>
        </div>
        <div aria-label="调整运行日志高度" className="terminalResizeHandle" onPointerDown={onResizeTerminal} role="separator" />
        {terminalPanel}
      </div>
      {!isFullscreen && (
        <>
        <div aria-label="调整右侧面板宽度" className="rightPanelResizeHandle" onPointerDown={onResizeRightPanel} role="separator" />
        {rightPanel}
        </>
      )}
    </div>
  )
}
