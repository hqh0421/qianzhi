import {
  Download,
  Eye,
  File,
  FileCode,
  FileText,
  Files,
  Folder,
  FolderPlus,
  Image,
  Loader2,
  Trash2,
  Upload,
} from 'lucide-react'
import { formatDate } from '@/lib/datetime'
import { filePaths } from '@/features/files/api/files'
import {
  formatFileSize,
  getFileKind,
  getTypeInfo,
  isEditable,
  isFolder,
  type FileItem,
} from '@/features/files/model/files'

type Props = {
  items: FileItem[]
  loading: boolean
  onDelete: (item: FileItem) => void
  onNewFolder: () => void
  onOpenEditor: (item: FileItem) => void
  onOpenFolder: (item: FileItem) => void
  onPreview?: (item: FileItem) => void
  onUpload: () => void
  search: string
  typeFilter: string
}

function getFileIcon(item: FileItem) {
  const kind = getFileKind(item)
  if (kind === 'folder') return <Folder size={18} />
  if (kind === 'image') return <Image size={18} />
  if (kind === 'code' || kind === 'data') return <FileCode size={18} />
  if (kind === 'document') return <FileText size={18} />
  return <File size={18} />
}

export function FilesList({
  items,
  loading,
  onDelete,
  onNewFolder,
  onOpenEditor,
  onOpenFolder,
  onPreview,
  onUpload,
  search,
  typeFilter,
}: Props) {
  if (loading) return <div className="filesLoader"><Loader2 size={24} className="spin" /></div>

  if (items.length === 0) {
    return (
      <div className="filesEmpty">
        <Files size={38} />
        <p>{search || typeFilter !== 'all' ? '没有匹配的文件' : '这里还没有文件'}</p>
        {!search && typeFilter === 'all' ? (
          <div className="filesEmptyActions">
            <button className="filesChip filesChipPrimary" onClick={onUpload} type="button"><Upload size={14} />上传文件</button>
            <button className="filesChip" onClick={onNewFolder} type="button"><FolderPlus size={14} />新建文件夹</button>
          </div>
        ) : null}
      </div>
    )
  }

  return (
    <div className="filesCards filesList">
      <div className="filesListHeader" role="row">
        <span className="filesListNameHeader">名称</span>
        <span>类型</span>
        <span>大小</span>
        <span>归属</span>
        <span>更新时间</span>
        <span>操作</span>
      </div>
      {items.map((item) => {
        const folder = isFolder(item)
        const typeInfo = getTypeInfo(item)
        return (
          <div
            key={item.id}
            className={`filesCard ${folder ? 'folder' : ''}`}
            onClick={folder ? () => onOpenFolder(item) : undefined}
            onKeyDown={(event) => {
              if (!folder || (event.key !== 'Enter' && event.key !== ' ')) return
              event.preventDefault()
              onOpenFolder(item)
            }}
            role={folder ? 'button' : undefined}
            tabIndex={folder ? 0 : undefined}
          >
            <div className="filesCardTop">
              <div className="filesCardIcon" style={{ color: typeInfo.color, background: `${typeInfo.color}12` }}>
                {getFileIcon(item)}
              </div>
              <div className="filesCardActions" onClick={(event) => event.stopPropagation()}>
                {!folder && onPreview ? (
                  <button className="filesActionBtn" onClick={() => onPreview(item)} title="预览" type="button">
                    <Eye size={14} />
                  </button>
                ) : null}
                {!folder && (
                  <a className="filesActionBtn" href={filePaths.download(item.id)} title="下载">
                    <Download size={14} />
                  </a>
                )}
                {isEditable(item) ? (
                  <button className="filesActionBtn" onClick={() => onOpenEditor(item)} title="编辑" type="button">
                    <FileText size={14} />
                  </button>
                ) : null}
                <button className="filesActionBtn filesDeleteBtn" onClick={() => onDelete(item)} title="删除" type="button">
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
            <div className="filesCardName" title={item.name}>{item.name}</div>
            <div className="filesCardMeta">
              <span className="filesTypeBadge" style={{ color: typeInfo.color, background: `${typeInfo.color}12` }}>{typeInfo.label}</span>
              {item.metadata?.source === 'chat_attachment' ? <span className="filesSourceBadge">会话上传</span> : null}
            </div>
            <div className="filesCardFooter">
              <span>{folder ? '—' : formatFileSize(item.size)}</span>
              <span>{item.resource_scope === 'personal' ? '个人' : '团队'} · {item.created_by || '我'}</span>
              <span>{formatDate(item.updated_at || item.created_at)}</span>
            </div>
          </div>
        )
      })}
    </div>
  )
}
