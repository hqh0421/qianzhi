'use client'

import { useEffect, useState } from 'react'
import {
  FileText,
  Link2,
  LoaderCircle,
  Play,
  Trash2,
  UploadCloud,
  X,
} from 'lucide-react'
import type { WorkflowStarterVariable } from '@/lib/workflows'
import { csrfHeaders } from '@/lib/api'

type UploadedRunFile = {
  name: string
  size: number
  url: string
}

function formatFileSize(size: number) {
  if (size < 1024) return `${size} B`
  if (size < 1024 * 1024) return `${Math.ceil(size / 1024)} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

export function WorkflowRunDialog({
  open,
  title,
  workflowName,
  variables,
  pinnedOutputs = [],
  onClose,
  onRun,
}: {
  open: boolean
  title: string
  workflowName: string
  variables: WorkflowStarterVariable[]
  pinnedOutputs?: Array<{ id: string, label: string }>
  onClose: () => void
  onRun: (values: Record<string, string>, pinnedOutputs: Record<string, string>) => Promise<void>
}) {
  const [values, setValues] = useState<Record<string, string>>({})
  const [pinnedValues, setPinnedValues] = useState<Record<string, string>>({})
  const [files, setFiles] = useState<Record<string, UploadedRunFile>>({})
  const [uploadingId, setUploadingId] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setValues(Object.fromEntries(
      variables
        .filter((variable) => variable.defaultValue !== undefined && variable.defaultValue !== '')
        .map((variable) => [variable.id, String(variable.defaultValue)]),
    ))
    setPinnedValues({})
    setFiles({})
    setUploadingId(null)
    setSubmitting(false)
    setError('')
  }, [open, variables])

  useEffect(() => {
    if (!open) return
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !submitting && !uploadingId) onClose()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [onClose, open, submitting, uploadingId])

  if (!open) return null

  const updateValue = (id: string, value: string) => {
    setValues((current) => ({ ...current, [id]: value }))
    setError('')
  }

  const uploadFile = async (variableId: string, file: File) => {
    setUploadingId(variableId)
    setError('')
    try {
      const formData = new FormData()
      formData.append('file', file)
      const response = await fetch('/api/v1/files/upload', {
        method: 'POST',
        headers: csrfHeaders(),
        body: formData,
      })
      const data = await response.json().catch(() => ({})) as {
        detail?: string
        name?: string
        size?: number
        url?: string
      }
      if (!response.ok || !data.url) {
        throw new Error(data.detail || '文件上传失败，请重试。')
      }
      setFiles((current) => ({
        ...current,
        [variableId]: {
          name: data.name || file.name,
          size: data.size ?? file.size,
          url: data.url!,
        },
      }))
      updateValue(variableId, data.url)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '文件上传失败，请重试。')
    } finally {
      setUploadingId(null)
    }
  }

  const submit = async () => {
    const missing = variables.filter((variable) => (
      variable.required !== false && !(values[variable.id] || '').trim()
    ))
    if (missing.length) {
      setError(`请填写必填项：${missing.map((item) => item.label).join('、')}`)
      return
    }
    if (uploadingId) {
      setError('文件仍在上传，请稍候。')
      return
    }

    setSubmitting(true)
    setError('')
    try {
      await onRun(values, pinnedValues)
      onClose()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '启动运行失败，请重试。')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="workflowRunDialogBackdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !submitting && !uploadingId) onClose()
      }}
      role="presentation"
    >
      <section
        aria-labelledby="workflow-run-dialog-title"
        aria-modal="true"
        className="workflowRunDialog"
        role="dialog"
      >
        <header className="workflowRunDialogHeader">
          <div>
            <span>TEST RUN</span>
            <h2 id="workflow-run-dialog-title">{title}</h2>
            <p>{workflowName}</p>
          </div>
          <button
            aria-label="关闭运行窗口"
            disabled={submitting || Boolean(uploadingId)}
            onClick={onClose}
            type="button"
          >
            <X size={18} />
          </button>
        </header>

        <div className="workflowRunDialogBody">
          <div className="workflowRunDialogIntro">
            <strong>本次运行输入</strong>
            <span>输入值仅用于本次执行，不会写回开始节点，也不会影响下一次运行。</span>
          </div>

          {variables.length ? (
            <div className="workflowRunFields">
              {variables.map((variable, index) => (
                <div className="workflowRunField" key={variable.id}>
                  <label htmlFor={`workflow-run-${variable.id}`}>
                    <span>{variable.label}</span>
                    {variable.required !== false ? <em>必填</em> : <small>选填</small>}
                  </label>

                  {variable.type === 'file' ? (
                    <div className="workflowRunFileField">
                      {files[variable.id] ? (
                        <div className="workflowRunUploadedFile">
                          <FileText size={18} />
                          <span>
                            <strong>{files[variable.id].name}</strong>
                            <small>{formatFileSize(files[variable.id].size)}</small>
                          </span>
                          <button
                            aria-label={`移除${variable.label}`}
                            onClick={() => {
                              setFiles((current) => {
                                const next = { ...current }
                                delete next[variable.id]
                                return next
                              })
                              updateValue(variable.id, '')
                            }}
                            type="button"
                          >
                            <Trash2 size={15} />
                          </button>
                        </div>
                      ) : (
                        <label className="workflowRunUploadButton">
                          {uploadingId === variable.id
                            ? <LoaderCircle className="spinning" size={17} />
                            : <UploadCloud size={17} />}
                          {uploadingId === variable.id ? '正在上传...' : '从本地上传'}
                          <input
                            accept="*/*"
                            disabled={Boolean(uploadingId) || submitting}
                            id={`workflow-run-${variable.id}`}
                            onChange={(event) => {
                              const file = event.target.files?.[0]
                              event.target.value = ''
                              if (file) void uploadFile(variable.id, file)
                            }}
                            type="file"
                          />
                        </label>
                      )}
                      <div className="workflowRunFileDivider"><span>或粘贴文件地址</span></div>
                      <div className="workflowRunUrlInput">
                        <Link2 size={15} />
                        <input
                          aria-label={`${variable.label}文件地址`}
                          disabled={Boolean(uploadingId) || submitting}
                          onChange={(event) => {
                            setFiles((current) => {
                              const next = { ...current }
                              delete next[variable.id]
                              return next
                            })
                            updateValue(variable.id, event.target.value)
                          }}
                          placeholder="https://... 或 minio://..."
                          value={files[variable.id]?.url || values[variable.id] || ''}
                        />
                      </div>
                    </div>
                  ) : variable.options?.length ? (
                    <select
                      autoFocus={index === 0}
                      id={`workflow-run-${variable.id}`}
                      onChange={(event) => updateValue(variable.id, event.target.value)}
                      value={values[variable.id] || ''}
                    >
                      <option value="">请选择</option>
                      {variable.options.map((option) => <option key={option} value={option}>{option}</option>)}
                    </select>
                  ) : variable.type === 'paragraph' ? (
                    <textarea
                      autoFocus={index === 0}
                      id={`workflow-run-${variable.id}`}
                      onChange={(event) => updateValue(variable.id, event.target.value)}
                      placeholder={`请输入${variable.label}`}
                      rows={4}
                      value={values[variable.id] || ''}
                    />
                  ) : variable.type === 'boolean' ? (
                    <select
                      autoFocus={index === 0}
                      id={`workflow-run-${variable.id}`}
                      onChange={(event) => updateValue(variable.id, event.target.value)}
                      value={values[variable.id] || ''}
                    >
                      <option value="">请选择</option>
                      <option value="true">是</option>
                      <option value="false">否</option>
                    </select>
                  ) : (
                    <input
                      autoFocus={index === 0}
                      id={`workflow-run-${variable.id}`}
                      inputMode={variable.type === 'number' ? 'decimal' : undefined}
                      onChange={(event) => updateValue(variable.id, event.target.value)}
                      placeholder={`请输入${variable.label}`}
                      type={variable.type === 'number' ? 'number' : 'text'}
                      value={values[variable.id] || ''}
                    />
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="workflowRunEmpty">
              当前工作流没有定义运行输入，点击下方按钮即可开始。
            </div>
          )}

          {pinnedOutputs.length ? (
            <div className="workflowRunFields workflowRunPinnedFields">
              <div className="workflowRunDialogIntro">
                <strong>Pin Data（模拟上游输出）</strong>
                <span>仅用于本次单节点测试。填写 JSON 或普通文本，不会保存到画布。</span>
              </div>
              {pinnedOutputs.map((pin) => (
                <div className="workflowRunField" key={pin.id}>
                  <label htmlFor={`workflow-pin-${pin.id}`}><span>{pin.label}</span><small>可选</small></label>
                  <textarea
                    id={`workflow-pin-${pin.id}`}
                    onChange={(event) => setPinnedValues((current) => ({ ...current, [pin.id]: event.target.value }))}
                    placeholder='例如 {"output":"示例值"}'
                    rows={3}
                    value={pinnedValues[pin.id] || ''}
                  />
                </div>
              ))}
            </div>
          ) : null}

          {error ? <div className="workflowRunDialogError">{error}</div> : null}
        </div>

        <footer className="workflowRunDialogFooter">
          <span>运行过程与结果将继续显示在底部运行日志中。</span>
          <div>
            <button
              className="secondary"
              disabled={submitting || Boolean(uploadingId)}
              onClick={onClose}
              type="button"
            >
              取消
            </button>
            <button
              className="primary"
              disabled={submitting || Boolean(uploadingId)}
              onClick={() => void submit()}
              type="button"
            >
              {submitting
                ? <LoaderCircle className="spinning" size={16} />
                : <Play size={16} fill="currentColor" />}
              {submitting ? '正在启动...' : '开始运行'}
            </button>
          </div>
        </footer>
      </section>
    </div>
  )
}
