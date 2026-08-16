import { FileText, Loader2, Save, X } from 'lucide-react'

type Props = {
  content: string
  fileName: string
  onClose: () => void
  onContentChange: (value: string) => void
  onSave: () => void
  open: boolean
  saving: boolean
}

export function FilesEditorDialog({
  content,
  fileName,
  onClose,
  onContentChange,
  onSave,
  open,
  saving,
}: Props) {
  if (!open) return null

  return (
    <div className="filesEditorOverlay" onClick={onClose}>
      <div className="filesEditorModal" onClick={(event) => event.stopPropagation()}>
        <div className="filesEditorHeader">
          <div className="filesEditorTitle"><FileText size={16} /><span>编辑：{fileName}</span></div>
          <div className="filesEditorActions">
            <button className="filesEditorSave" onClick={onSave} disabled={saving} type="button">
              {saving ? <Loader2 size={14} className="spin" /> : <Save size={14} />}
              保存
            </button>
            <button className="filesEditorClose" onClick={onClose} type="button"><X size={16} /></button>
          </div>
        </div>
        <textarea className="filesEditorContent" value={content} onChange={(event) => onContentChange(event.target.value)} spellCheck={false} />
      </div>
    </div>
  )
}
