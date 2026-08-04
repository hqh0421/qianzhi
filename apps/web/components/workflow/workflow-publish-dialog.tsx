'use client'

import { useEffect, useState } from 'react'
import { LoaderCircle, Power, RotateCcw, Trash2, UploadCloud, X } from 'lucide-react'

export interface WorkflowPublishValues {
  displayName: string
  toolKey: string
  version: number
  description: string
}

export interface WorkflowPublicationRevision {
  id: string
  version: number
  active: boolean
  publishedAt: string
}

export interface WorkflowPublicationSummary {
  id: string
  registryName: string
  displayName: string
  toolKey: string
  description: string
  enabled: boolean
  activeRevisionId: string | null
  draftChanged: boolean
  revisions: WorkflowPublicationRevision[]
}

interface WorkflowPublishDialogProps {
  open: boolean
  workflowName: string
  initialValues: WorkflowPublishValues | null
  warnings?: string[]
  publishing: boolean
  managing: boolean
  publication: WorkflowPublicationSummary | null
  onClose: () => void
  onPublish: (values: WorkflowPublishValues) => Promise<void>
  onToggleEnabled: () => Promise<void>
  onActivateRevision: (revisionId: string) => Promise<void>
  onUnpublish: () => Promise<void>
}

export function WorkflowPublishDialog({
  open,
  workflowName,
  initialValues,
  warnings = [],
  publishing,
  managing,
  publication,
  onClose,
  onPublish,
  onToggleEnabled,
  onActivateRevision,
  onUnpublish,
}: WorkflowPublishDialogProps) {
  const [values, setValues] = useState<WorkflowPublishValues | null>(initialValues)
  const [error, setError] = useState('')
  const [confirmingUnpublish, setConfirmingUnpublish] = useState(false)

  useEffect(() => {
    if (open) {
      setValues(initialValues)
      setError('')
      setConfirmingUnpublish(false)
    }
  }, [initialValues, open])

  if (!open || !values) return null
  const busy = publishing || managing

  async function runManagementAction(action: () => Promise<void>) {
    setError('')
    try {
      await action()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '操作失败，请稍后重试。')
    }
  }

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
        if (event.target === event.currentTarget && !busy) onClose()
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
          <button aria-label="关闭发布窗口" disabled={busy} onClick={onClose} type="button">
            <X size={18} />
          </button>
        </header>

        <div className="workflowRunDialogBody">
          <div className="workflowRunDialogIntro">
            <strong>{publication ? '管理已发布工具' : '发布当前已保存版本'}</strong>
            <span>
              {publication
                ? '可停用、重新启用、切换历史版本或发布新版本。'
                : '发布后生成不可变快照，可直接供智能体调用；无需预先运行工作流。'}
            </span>
          </div>

          {publication ? (
            <div className="workflowPublishManagement">
              <div className="workflowPublishStatusRow">
                <div>
                  <span className={publication.enabled ? 'enabled' : 'disabled'}>
                    {publication.enabled ? '已启用' : '已停用'}
                  </span>
                  <strong>{publication.registryName}</strong>
                  {publication.draftChanged ? <small>当前草稿已有未发布修改</small> : null}
                </div>
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => void runManagementAction(onToggleEnabled)}
                  type="button"
                >
                  <Power size={14} />
                  {publication.enabled ? '停用工具' : '重新启用'}
                </button>
              </div>

              <div className="workflowPublishRevisionList">
                <strong>发布版本</strong>
                {publication.revisions.map((revision) => (
                  <div key={revision.id}>
                    <span>
                      <b>v{revision.version}</b>
                      {revision.active ? <em>当前版本</em> : null}
                      <small>{revision.publishedAt ? new Date(revision.publishedAt).toLocaleString('zh-CN') : ''}</small>
                    </span>
                    {!revision.active ? (
                      <button
                        className="secondary"
                        disabled={busy}
                        onClick={() => void runManagementAction(() => onActivateRevision(revision.id))}
                        type="button"
                      >
                        <RotateCcw size={13} />切换到此版本
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>

              <div className="workflowPublishDangerZone">
                {confirmingUnpublish ? (
                  <div>
                    <span>解除发布会删除工具身份和全部发布版本，且无法恢复。</span>
                    <button disabled={busy} onClick={() => setConfirmingUnpublish(false)} type="button">取消</button>
                    <button
                      className="danger"
                      disabled={busy}
                      onClick={() => void runManagementAction(onUnpublish)}
                      type="button"
                    >
                      确认解除发布
                    </button>
                  </div>
                ) : (
                  <button
                    className="danger"
                    disabled={busy}
                    onClick={() => setConfirmingUnpublish(true)}
                    type="button"
                  >
                    <Trash2 size={14} />解除发布
                  </button>
                )}
              </div>
            </div>
          ) : null}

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
            <button className="secondary" disabled={busy} onClick={onClose} type="button">关闭</button>
            <button className="primary" disabled={busy} onClick={() => void submit()} type="button">
              {publishing
                ? <LoaderCircle className="spinning" size={16} />
                : <UploadCloud size={16} />}
              {publishing ? '正在发布...' : publication ? `发布新版本 v${values.version}` : `确认发布 v${values.version}`}
            </button>
          </div>
        </footer>
      </section>
    </div>
  )
}
