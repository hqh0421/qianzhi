'use client'

import { useRef, useState, type DragEvent } from 'react'
import { csrfHeaders } from '@/lib/api'

export interface UploadedFile {
  id: string
  url: string
  name: string
  size: number
  contentType: string
  libraryFile?: boolean
  previewUrl?: string
}

/**
 * 文件上传 Hook，用于对话附件上传。
 * 上传后直接创建工作区文件库资产，会话引用返回的 file_* ID。
 */
export function useFileUpload(options?: { disabled?: boolean }) {
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const fileInputRef = useRef<HTMLInputElement>(null)
  const dragDepthRef = useRef(0)

  const uploadRequest = async (file: File): Promise<UploadedFile | null> => {
    try {
      const formData = new FormData()
      formData.append('file', file)

      const response = await fetch('/api/v1/files/upload-attachment', {
        method: 'POST',
        headers: csrfHeaders(),
        body: formData,
      })

      if (!response.ok) {
        const data = await response.json().catch(() => ({}))
        throw new Error(data.detail || '上传失败')
      }

      const data: UploadedFile = await response.json()
      return file.type.startsWith('image/')
        ? { ...data, previewUrl: URL.createObjectURL(file) }
        : data
    } catch (err) {
      const message = err instanceof Error ? err.message : '上传失败'
      setError(message)
      console.error('文件上传失败:', err)
      return null
    }
  }

  const uploadFile = async (file: File): Promise<UploadedFile | null> => {
    setUploading(true)
    setError(null)
    try {
      return await uploadRequest(file)
    } finally {
      setUploading(false)
    }
  }

  const uploadFiles = async (
    files: Iterable<File>,
    onUploaded: (file: UploadedFile) => void,
  ) => {
    const pendingFiles = Array.from(files)
    if (!pendingFiles.length) return

    setUploading(true)
    setError(null)
    try {
      for (const file of pendingFiles) {
        const result = await uploadRequest(file)
        if (result) onUploaded(result)
      }
    } finally {
      setUploading(false)
    }
  }

  const triggerUpload = () => {
    fileInputRef.current?.click()
  }

  const handleFileChange = async (
    event: React.ChangeEvent<HTMLInputElement>,
    onUploaded: (file: UploadedFile) => void,
  ) => {
    const file = event.target.files?.[0]
    if (!file) return

    // 清空 input 值，允许重复上传同一文件
    event.target.value = ''

    const result = await uploadFile(file)
    if (result) {
      onUploaded(result)
    }
  }

  const handleDragEnter = (event: DragEvent<HTMLElement>) => {
    if (options?.disabled || !event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    dragDepthRef.current += 1
    setDragging(true)
  }

  const handleDragOver = (event: DragEvent<HTMLElement>) => {
    if (options?.disabled || !event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    event.dataTransfer.dropEffect = uploading ? 'none' : 'copy'
  }

  const handleDragLeave = (event: DragEvent<HTMLElement>) => {
    if (!event.dataTransfer.types.includes('Files')) return
    event.preventDefault()
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1)
    if (dragDepthRef.current === 0) setDragging(false)
  }

  const handleDrop = async (
    event: DragEvent<HTMLElement>,
    onUploaded: (file: UploadedFile) => void,
  ) => {
    event.preventDefault()
    dragDepthRef.current = 0
    setDragging(false)
    if (options?.disabled || uploading) return
    await uploadFiles(event.dataTransfer.files, onUploaded)
  }

  return {
    uploading,
    error,
    dragging,
    fileInputRef,
    uploadFile,
    uploadFiles,
    triggerUpload,
    handleFileChange,
    handleDragEnter,
    handleDragOver,
    handleDragLeave,
    handleDrop,
    clearError: () => setError(null),
  }
}
