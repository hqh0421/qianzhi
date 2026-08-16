import { Trash2 } from 'lucide-react'
import { isFolder, type FileItem } from '@/features/files/model/files'

type Props = {
  onClose: () => void
  onDelete: (target: FileItem) => void
  target: FileItem | null
}

export function FilesDeleteDialog({ onClose, onDelete, target }: Props) {
  if (!target) return null

  return (
    <div className="filesCreateOverlay" onMouseDown={onClose}>
      <section className="filesDeleteModal" role="alertdialog" aria-modal="true" onMouseDown={event => event.stopPropagation()}>
        <div className="filesDeleteIcon"><Trash2 size={19} /></div>
        <div><h2>删除{isFolder(target) ? '文件夹' : '文件'}？</h2><p>“{target.name}”将被永久删除，无法恢复。</p></div>
        <div className="filesCreateActions"><button className="filesChip" onClick={onClose} type="button">取消</button><button className="filesDeleteButton" onClick={() => onDelete(target)} type="button">删除</button></div>
      </section>
    </div>
  )
}
