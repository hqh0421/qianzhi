import type { Dispatch, SetStateAction } from 'react'
import { AlertTriangle, Pencil, Trash2, X } from 'lucide-react'
import type { TableDialog } from '@/features/tables/model/table-detail'

export function TableDetailDialog({
  confirmDialogAction,
  dialog,
  dialogBusy,
  dialogValue,
  setDialog,
  setDialogValue,
}: {
  confirmDialogAction: () => void
  dialog: TableDialog
  dialogBusy: boolean
  dialogValue: string
  setDialog: Dispatch<SetStateAction<TableDialog | null>>
  setDialogValue: Dispatch<SetStateAction<string>>
}) {
  return (
    <div className="qtDialogOverlay" onMouseDown={() => !dialogBusy && setDialog(null)}>
      <section className="qtDialog" role={dialog.mode === 'confirm' ? 'alertdialog' : 'dialog'} aria-modal="true" onMouseDown={(event) => event.stopPropagation()}>
        <button className="qtDialogClose" disabled={dialogBusy} onClick={() => setDialog(null)} title="关闭" type="button"><X size={16} /></button>
        <div className={`qtDialogIcon ${dialog.mode === 'confirm' && dialog.danger ? 'danger' : dialog.mode}`}>
          {dialog.mode === 'confirm' && dialog.danger ? <Trash2 size={20} /> : dialog.mode === 'error' ? <AlertTriangle size={20} /> : <Pencil size={20} />}
        </div>
        <div className="qtDialogBody">
          <h2>{dialog.title}</h2>
          {dialog.mode === 'input' ? (
            <label>
              <span>{dialog.label}</span>
              <input autoFocus value={dialogValue} onChange={(event) => setDialogValue(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter') void confirmDialogAction() }} />
            </label>
          ) : (
            <p>{dialog.message}</p>
          )}
        </div>
        <footer>
          {dialog.mode === 'error' ? (
            <button className="qtButton qtPrimary" onClick={() => setDialog(null)} type="button">知道了</button>
          ) : (
            <>
              <button className="qtButton" disabled={dialogBusy} onClick={() => setDialog(null)} type="button">取消</button>
              <button className={`qtButton ${dialog.mode === 'confirm' && dialog.danger ? 'qtDangerButton' : 'qtPrimary'}`} disabled={dialogBusy || (dialog.mode === 'input' && !dialogValue.trim())} onClick={() => void confirmDialogAction()} type="button">
                {dialogBusy ? '处理中...' : dialog.confirmLabel}
              </button>
            </>
          )}
        </footer>
      </section>
    </div>
  )
}
