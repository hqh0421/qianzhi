import Link from 'next/link'
import type { ChangeEventHandler, RefObject } from 'react'
import { ArrowLeft, FilePlus, Files, FolderPlus, Loader2, Upload } from 'lucide-react'
import { formatFileSize } from '@/features/files/model/files'

type Props = {
  fileInputRef: RefObject<HTMLInputElement | null>
  onNewFile: () => void
  onNewFolder: () => void
  onUpload: ChangeEventHandler<HTMLInputElement>
  stats: {
    folders: number
    regularFiles: number
    totalSize: number
  }
  uploading: boolean
}

export function FilesPageHeader({
  fileInputRef,
  onNewFile,
  onNewFolder,
  onUpload,
  stats,
  uploading,
}: Props) {
  return (
    <>
      <div className="filesTopBreadcrumb">
        <Link href="/"><ArrowLeft size={14} /> 工作区</Link>
        <span>/</span>
        <span className="current">文件库</span>
      </div>

      <div className="filesHeader">
        <div className="filesHeaderLeft">
          <div className="filesHeaderIcon"><Files size={20} /></div>
          <div>
            <h1 className="filesHeaderTitle">文件库</h1>
            <p className="filesHeaderDesc">统一管理工作区文件、文件夹和会话上传资产。</p>
          </div>
        </div>
        <div className="filesHeaderActions">
          <input ref={fileInputRef} type="file" hidden onChange={onUpload} />
          <button className="filesChip" onClick={onNewFile} type="button"><FilePlus size={14} />新建文件</button>
          <button className="filesChip" onClick={onNewFolder} type="button"><FolderPlus size={14} />新建文件夹</button>
          <button className="filesChip filesChipPrimary" onClick={() => fileInputRef.current?.click()} disabled={uploading} type="button">
            {uploading ? <Loader2 size={14} className="spin" /> : <Upload size={14} />}
            上传文件
          </button>
        </div>
      </div>

      <div className="filesStatsGrid">
        <div><span>文件</span><strong>{stats.regularFiles}</strong></div>
        <div><span>文件夹</span><strong>{stats.folders}</strong></div>
        <div><span>总大小</span><strong>{formatFileSize(stats.totalSize)}</strong></div>
      </div>
    </>
  )
}
