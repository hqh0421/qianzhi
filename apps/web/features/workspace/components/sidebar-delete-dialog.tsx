import { Trash2, X } from 'lucide-react'
import type { SidebarDeleteTarget } from '@/features/workspace/model/workspace-page'

export function SidebarDeleteDialog({ deleting, onCancel, onConfirm, target }: { deleting: boolean; onCancel: () => void; onConfirm: () => void; target: SidebarDeleteTarget | null }) {
  if (!target) return null
  return (
    <div
      className="sidebarDeleteOverlay"
      onMouseDown={() => {
        if (!deleting) onCancel()
      }}
    >
      <section
        aria-modal="true"
        className="sidebarDeleteDialog"
        onMouseDown={(event) => event.stopPropagation()}
        role="alertdialog"
      >
        <button
          className="sidebarDeleteClose"
          disabled={deleting}
          onClick={onCancel}
          title="关闭"
          type="button"
        >
          <X size={16} />
        </button>
        <div className="sidebarDeleteIcon"><Trash2 size={20} /></div>
        <div className="sidebarDeleteBody">
          <h2>删除{target.kind === 'conversation' ? '对话记录' : '工作流'}？</h2>
          <p>“{target.name}”将被永久删除，无法恢复。</p>
        </div>
        <footer>
          <button disabled={deleting} onClick={onCancel} type="button">取消</button>
          <button className="danger" disabled={deleting} onClick={onConfirm} type="button">
            {deleting ? '删除中...' : '删除'}
          </button>
        </footer>
      </section>
    </div>
  )
}
