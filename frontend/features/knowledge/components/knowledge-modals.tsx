import { CheckCircle2, XCircle } from 'lucide-react'

interface KnowledgeManualDocumentModalProps {
  name: string
  content: string
  onNameChange: (value: string) => void
  onContentChange: (value: string) => void
  onDismiss: () => void
  onCancel: () => void
  onAdd: () => void
}

export function KnowledgeManualDocumentModal({ name, content, onNameChange, onContentChange, onDismiss, onCancel, onAdd }: KnowledgeManualDocumentModalProps) {
  return (
    <div className="kdModal" onClick={onDismiss}>
      <div className="kdModalBox" onClick={(event) => event.stopPropagation()}>
        <h2 className="kdModalTitle">添加文本</h2>
        <div className="kdField"><label>文档名称 *</label><input value={name} onChange={(event) => onNameChange(event.target.value)} placeholder="例如：FAQ文档" /></div>
        <div className="kdField"><label>文档内容 *</label><textarea value={content} onChange={(event) => onContentChange(event.target.value)} placeholder="粘贴或输入文档内容..." rows={10} style={{ resize: 'none', fontFamily: 'monospace', fontSize: 13 }} /></div>
        <div className="kdModalBtns">
          <button className="kdBtn kdBtnOutline" onClick={onCancel}>取消</button>
          <button className="kdBtn kdBtnPrimary" onClick={onAdd} disabled={!name.trim() || !content.trim()}>添加</button>
        </div>
      </div>
    </div>
  )
}

export interface KnowledgeConfirmModalState {
  open: boolean
  title: string
  message: string
  type: 'success' | 'warning' | 'error'
  onConfirm?: () => void
  onSecondary?: () => void
  secondaryLabel?: string
}

interface KnowledgeConfirmModalProps {
  modal: KnowledgeConfirmModalState
  onDismiss: () => void
  onSecondary: () => void
  onConfirm: () => void
}

export function KnowledgeConfirmModal({ modal, onDismiss, onSecondary, onConfirm }: KnowledgeConfirmModalProps) {
  return (
    <div className="kdModal" onClick={onDismiss}>
      <div className="kdModalBox" style={{ maxWidth: 420 }} onClick={(event) => event.stopPropagation()}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12, marginBottom: 16 }}>
          <div style={{
            width: 36, height: 36, borderRadius: '50%', flexShrink: 0,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            background: modal.type === 'success' ? '#dcfce7' : modal.type === 'error' ? '#fee2e2' : '#fef3c7',
          }}>
            {modal.type === 'success' ? <CheckCircle2 size={20} style={{ color: '#16a34a' }} /> :
             modal.type === 'error' ? <XCircle size={20} style={{ color: '#dc2626' }} /> :
             <span style={{ fontSize: 18 }}>⚠</span>}
          </div>
          <div style={{ flex: 1 }}>
            <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600, color: '#171717' }}>{modal.title}</h3>
            <p style={{ margin: '8px 0 0', fontSize: 13, color: '#6b7280', lineHeight: 1.6 }}>{modal.message}</p>
          </div>
        </div>
        <div className="kdModalBtns" style={{ marginTop: 20 }}>
          {modal.type === 'warning' && modal.onSecondary && (
            <button className="kdBtn kdBtnOutline" onClick={onSecondary}>
              {modal.secondaryLabel || '取消'}
            </button>
          )}
          <button className="kdBtn kdBtnPrimary" onClick={onConfirm}>
            {modal.type === 'warning' ? '确认并重新向量化' : '确定'}
          </button>
        </div>
      </div>
    </div>
  )
}
