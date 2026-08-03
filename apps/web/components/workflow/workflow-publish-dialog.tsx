'use client'

import { useEffect, useState } from 'react'
import { LoaderCircle, UploadCloud, X } from 'lucide-react'

export interface WorkflowPublishValues {
  displayName: string
  toolKey: string
  version: number
  description: string
}

interface WorkflowPublishDialogProps {
  open: boolean
  workflowName: string
  initialValues: WorkflowPublishValues | null
  warnings?: string[]
  publishing: boolean
  onClose: () => void
  onPublish: (values: WorkflowPublishValues) => Promise<void>
}

export function WorkflowPublishDialog({
  open,
  workflowName,
  initialValues,
  warnings = [],
  publishing,
  onClose,
  onPublish,
}: WorkflowPublishDialogProps) {
  const [values, setValues] = useState<WorkflowPublishValues | null>(initialValues)
  const [error, setError] = useState('')

  useEffect(() => {
    if (open) {
      setValues(initialValues)
      setError('')
    }
  }, [initialValues, open])

  if (!open || !values) return null

  async function submit() {
    const currentValues = values
    if (!currentValues) return
    const displayName = currentValues.displayName.trim()
    const toolKey = currentValues.toolKey.trim().toLowerCase()
    const description = currentValues.description.trim()
    if (!displayName) {
      setError('请输入发布名称。')
      return
    }
    if (!/^[a-z][a-z0-9_]{1,63}$/.test(toolKey)) {
      setError('工具标识须以小写字母开头，只能包含小写字母、数字和下划线。')
      return
    }
    if (!Number.isInteger(currentValues.version) || currentValues.version < 1) {
      setError('版本号必须是大于等于 1 的整数。')
      return
    }
    setError('')
    try {
      await onPublish({ displayName, toolKey, description, version: currentValues.version })
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '发布失败，请稍后重试。')
    }
  }

  return (
    <div
      className="workflowRunDialogBackdrop"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !publishing) onClose()
      }}
      role="presentation"
    >
      <section
        aria-labelledby="workflow-publish-dialog-title"
        aria-modal="true"
        className="workflowRunDialog"
        role="dialog"
      >
        <header className="workflowRunDialogHeader">
          <div>
            <span>发布工作流工具</span>
            <h2 id="workflow-publish-dialog-title">确认发布信息</h2>
            <p>{workflowName}</p>
          </div>
          <button aria-label="关闭发布窗口" disabled={publishing} onClick={onClose} type="button">
            <X size={18} />
          </button>
        </header>

        <div className="workflowRunDialogBody">
          <div className="workflowRunDialogIntro">
            <strong>发布当前已保存版本</strong>
            <span>发布后生成不可变快照，可直接供智能体调用；无需预先运行工作流。</span>
          </div>

          <div className="workflowRunFields">
            <div className="workflowRunField">
              <label htmlFor="workflow-publish-name"><span>发布名称</span><em>必填</em></label>
              <input
                autoFocus
                id="workflow-publish-name"
                maxLength={200}
                onChange={(event) => setValues({ ...values, displayName: event.target.value })}
                placeholder="例如：电商文案翻译"
                value={values.displayName}
              />
            </div>
            <div className="workflowRunField">
              <label htmlFor="workflow-publish-key"><span>工具标识</span><em>必填</em></label>
              <input
                id="workflow-publish-key"
                maxLength={64}
                onChange={(event) => setValues({ ...values, toolKey: event.target.value })}
                placeholder="例如：wf_translate_copy"
                value={values.toolKey}
              />
            </div>
            <div className="workflowRunField">
              <label htmlFor="workflow-publish-version"><span>版本号</span><em>必填</em></label>
              <input
                id="workflow-publish-version"
                min={1}
                onChange={(event) => setValues({ ...values, version: Number(event.target.value) })}
                type="number"
                value={values.version}
              />
            </div>
            <div className="workflowRunField">
              <label htmlFor="workflow-publish-description"><span>工具描述</span><small>选填</small></label>
              <textarea
                id="workflow-publish-description"
                maxLength={2000}
                onChange={(event) => setValues({ ...values, description: event.target.value })}
                placeholder="说明这个工具适合在什么场景下调用"
                rows={4}
                value={values.description}
              />
            </div>
          </div>

          {warnings.length ? (
            <div className="workflowPublishWarnings">
              {warnings.map((warning) => <div key={warning}>{warning}</div>)}
            </div>
          ) : null}
          {error ? <div className="workflowRunDialogError">{error}</div> : null}
        </div>

        <footer className="workflowRunDialogFooter">
          <span>后续修改草稿不会影响已经发布的版本。</span>
          <div>
            <button className="secondary" disabled={publishing} onClick={onClose} type="button">取消</button>
            <button className="primary" disabled={publishing} onClick={() => void submit()} type="button">
              {publishing
                ? <LoaderCircle className="spinning" size={16} />
                : <UploadCloud size={16} />}
              {publishing ? '正在发布...' : `确认发布 v${values.version}`}
            </button>
          </div>
        </footer>
      </section>
    </div>
  )
}
