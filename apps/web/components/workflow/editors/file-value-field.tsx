'use client'

import { useRef } from 'react'
import { csrfHeaders } from '@/lib/api'

export function FileValueField({
  value,
  onChange,
}: {
  value: string
  onChange: (value: string) => void
}) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const onChangeRef = useRef(onChange)
  onChangeRef.current = onChange

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    event.target.value = ''

    const formData = new FormData()
    formData.append('file', file)
    fetch('/api/v1/files/upload', { method: 'POST', headers: csrfHeaders(), body: formData })
      .then((res) => {
        if (!res.ok) throw new Error('上传失败')
        return res.json()
      })
      .then((data) => {
        onChangeRef.current(data.url || data.id || '')
      })
      .catch((err) => {
        console.error('文件上传失败:', err)
        alert('文件上传失败，请重试')
      })
  }

  return (
    <div className="fieldRow">
      <div className="fileValueHeader">
        <label>Value</label>
        <input
          ref={fileInputRef}
          accept="*/*"
          onChange={handleFileChange}
          type="file"
          style={{ display: 'none' }}
        />
        <button
          className="fileUploadBtn"
          onClick={() => fileInputRef.current?.click()}
          title="上传文件到服务器"
          type="button"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
          上传文件
        </button>
      </div>
      <input
        onChange={(event) => onChange(event.target.value)}
        placeholder="https://example.com/file.pdf 或上传后自动填入"
        value={value}
      />
    </div>
  )
}
