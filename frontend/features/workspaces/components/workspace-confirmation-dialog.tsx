import { AlertTriangle, X } from 'lucide-react'

export type WorkspaceConfirmation = {
  title: string
  description: string
  confirmLabel: string
  onConfirm: () => Promise<void>
}

type Props = {
  confirmation: WorkspaceConfirmation | null
  confirming: boolean
  onCancel: () => void
  onConfirm: () => void
}

export function WorkspaceConfirmationDialog({ confirmation, confirming, onCancel, onConfirm }: Props) {
  if (!confirmation) return null

  return (
    <div className="workspaceModalOverlay" role="presentation" onMouseDown={() => !confirming && onCancel()}>
      <section className="workspaceConfirmModal" role="dialog" aria-modal="true" aria-labelledby="workspace-confirm-title" onMouseDown={event => event.stopPropagation()}>
        <button className="workspaceModalClose" aria-label="关闭" disabled={confirming} onClick={onCancel}><X size={18} /></button>
        <div className="workspaceModalIcon"><AlertTriangle size={20} /></div>
        <h2 id="workspace-confirm-title">{confirmation.title}</h2>
        <p>{confirmation.description}</p>
        <div className="workspaceModalActions">
          <button className="workspaceModalCancel" disabled={confirming} onClick={onCancel}>取消</button>
          <button data-testid="workspace-confirm" className="workspaceModalConfirm" disabled={confirming} onClick={onConfirm}>{confirming ? '处理中…' : confirmation.confirmLabel}</button>
        </div>
      </section>
    </div>
  )
}
