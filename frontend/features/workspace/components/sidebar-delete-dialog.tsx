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
        <div className="sidebarDeleteIcon"><img src="/home-ui/delete-task.png" alt="" /></div>
        <div className="sidebarDeleteBody">
          <h2>删除任务</h2>
          <p>确认后将从列表中删除“{target.name}”任务，请确认是否删除。</p>
        </div>
        <footer>
          <button disabled={deleting} onClick={onCancel} type="button">取消</button>
          <button className="danger" disabled={deleting} onClick={onConfirm} type="button">
            {deleting ? '删除中...' : '确认删除'}
          </button>
        </footer>
      </section>
    </div>
  )
}
