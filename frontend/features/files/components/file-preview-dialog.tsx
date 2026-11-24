'use client'

import { useEffect, useState } from 'react'
import { Download, ExternalLink, FileText, Loader2, X } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { filePaths } from '@/features/files/api/files'
import { apiGetResponse } from '@/lib/api'
import { getFileExtension, isPreviewableFile, type FileItem } from '@/features/files/model/files'
import './file-preview-dialog.css'

function isMarkdownFile(item: FileItem): boolean {
  return ['md', 'markdown'].includes(getFileExtension(item.name))
}

function MarkdownPreview({ content }: { content: string }) {
  return (
    <div className="filePreviewMarkdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
    </div>
  )
}

/** 文件库通用内嵌预览弹窗：MD 渲染排版，PDF/图片走沙箱预览端点，Office 等走下载引导。 */
export function FilePreviewDialog({ target, onClose }: { target: FileItem | null; onClose: () => void }) {
  const [previewUrl, setPreviewUrl] = useState('')
  const [mimeType, setMimeType] = useState('')
  const [markdownText, setMarkdownText] = useState('')
  const [error, setError] = useState('')
  const isMd = target ? isMarkdownFile(target) : false
  const canPreview = target ? isPreviewableFile(target) : false

  useEffect(() => {
    if (!target) return
    let active = true
    let objectUrl = ''
    setPreviewUrl('')
    setMimeType('')
    setMarkdownText('')
    setError('')

    if (!canPreview) {
      setError('该文件类型暂不支持在线预览')
      return
    }

    if (isMd) {
      apiGetResponse(filePaths.content(target.id), { cache: 'no-store' })
        .then(async (response) => {
          if (!response.ok) {
            const payload = await response.json().catch(() => ({})) as { detail?: string }
            throw new Error(payload.detail || '预览加载失败')
          }
          const data = await response.json() as { content?: string }
          if (active) setMarkdownText(data.content ?? '')
        })
        .catch((reason: unknown) => {
          if (active) setError(reason instanceof Error ? reason.message : '预览加载失败')
        })
    } else {
      apiGetResponse(filePaths.preview(target.id), { cache: 'no-store' })
        .then(async (response) => {
          if (!response.ok) {
            const payload = await response.json().catch(() => ({})) as { detail?: string }
            throw new Error(payload.detail || '预览加载失败')
          }
          return response.blob()
        })
        .then((blob) => {
          if (!active) return
          objectUrl = URL.createObjectURL(blob)
          setMimeType(blob.type)
          setPreviewUrl(blob.type === 'application/pdf' ? `${objectUrl}#view=FitH` : objectUrl)
        })
        .catch((reason: unknown) => {
          if (active) setError(reason instanceof Error ? reason.message : '预览加载失败')
        })
    }

    return () => {
      active = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [target, isMd, canPreview])

  if (!target) return null

  return (
    <div className="filePreviewOverlay" onClick={onClose} role="presentation">
      <section
        aria-label={`预览 ${target.name}`}
        className="filePreviewDialog"
        onClick={(event) => event.stopPropagation()}
        role="dialog"
      >
        <header className="filePreviewHeader">
          <span className="filePreviewTitle" title={target.name}><FileText size={16} />{target.name}</span>
          <div className="filePreviewActions">
            <a href={filePaths.download(target.id)} title="下载"><Download size={15} /></a>
            {canPreview ? (
              <a href={filePaths.preview(target.id)} rel="noreferrer" target="_blank" title="新窗口打开"><ExternalLink size={15} /></a>
            ) : null}
            <button className="filePreviewClose" onClick={onClose} title="关闭预览" type="button">
              <X size={17} />
            </button>
          </div>
        </header>
        <div className="filePreviewBody">
          {!previewUrl && !isMd && !error ? (
            <div className="filePreviewLoading"><Loader2 className="spin" size={20} />正在加载预览…</div>
          ) : null}
          {error ? (
            <div className="filePreviewFallback">
              <FileText size={28} />
              <strong>暂不支持在线预览</strong>
              <span>{error}</span>
              <a href={filePaths.download(target.id)}>下载后查看</a>
            </div>
          ) : null}
          {isMd && markdownText ? (
            <MarkdownPreview content={markdownText} />
          ) : previewUrl ? (
            mimeType.startsWith('image/') ? (
              <img alt={target.name} src={previewUrl} />
            ) : (
              <iframe src={previewUrl} title={`${target.name} 预览`} />
            )
          ) : null}
        </div>
      </section>
    </div>
  )
}
