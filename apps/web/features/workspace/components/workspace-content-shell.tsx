import type { ReactNode } from 'react'
import type { WorkspaceModule } from '@/features/workspace/model/workspace-page'

type Props = {
  activeModule: WorkspaceModule
  chatContent: ReactNode
  deleteDialog: ReactNode
  logsContent: ReactNode
  publishDialog: ReactNode
  runDialog: ReactNode
  toastContainer: ReactNode
  workflowContent: ReactNode
}

export function WorkspaceContentShell({
  activeModule,
  chatContent,
  deleteDialog,
  logsContent,
  publishDialog,
  runDialog,
  toastContainer,
  workflowContent,
}: Props) {
  return (
    <>
      {activeModule === 'workflow' ? workflowContent : null}
      {runDialog}
      {publishDialog}
      {activeModule === 'chat' && <div className="chatModule">{chatContent}</div>}
      {activeModule === 'logs' ? logsContent : null}
      {deleteDialog}
      {toastContainer}
    </>
  )
}
