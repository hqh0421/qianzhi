'use client'

import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  Loader2,
  Sparkles,
  X,
} from 'lucide-react'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff } from '@/lib/workflows'
import { useConversationCopilotStoreAdapter } from '@/features/conversations/store/use-conversation-view-store-adapter'
import { AttachedFilesList, LiveGenerationMessage, WorkflowMessageBubble } from '@/components/workspace/chat-shared'
import { useFileUpload, type UploadedFile } from '@/hooks/use-file-upload'
import { ResourcePalette } from '@/components/workspace/resource-palette'

const newWorkflowSuggestions = [
  '生成一个客户线索分配流程',
  '创建一个日报汇总自动化',
  '搭建一个知识库问答流程',
  '设计一个审批提醒工作流',
]

const editWorkflowSuggestions = [
  '接入企业微信通知',
  '增加知识库检索节点',
  '改成工作日 9 点运行',
  '把结果写入客户表',
]

function diffLines(diff?: WorkflowDiff) {
  if (!diff) return []
  const lines: string[] = []
  const added = diff.addedNodes || []
  const updated = diff.updatedNodes || []
  const removed = diff.removedNodeIds || []
  const addedEdges = diff.addedEdges || []

  if (added.length) lines.push(`新增 ${added.length} 个节点：${added.map((node) => node.title).join('、')}`)
  if (updated.length) lines.push(`更新 ${updated.length} 个节点：${updated.map((item) => item.after.title).join('、')}`)
  if (removed.length) lines.push(`删除 ${removed.length} 个节点`)
  if (addedEdges.length) lines.push(`新增 ${addedEdges.length} 条连线`)
  return lines
}

type PendingWorkflowPreview = {
  previewId: string
  workflow: WorkflowDefinition
  workflowDiff?: WorkflowDiff
  toolCalls?: WorkflowCopilotToolCall[]
  content: string
}

export function CopilotPanel({
  workflow,
  workflowPrompt,
  workflowError,
  isGeneratingWorkflow,
  pendingWorkflowPreview,
  isApplyingWorkflowPreview = false,
  manualReviewRequired = true,
  onGenerateWorkflow,
  onConfirmWorkflowPreview,
  onCancelWorkflowPreview,
  onManualReviewRequiredChange,
  onCancelGeneration,
  onWorkflowPromptChange,
  onNewConversation,
  workflows = [],
}: {
  workflow: WorkflowDefinition | null
  workflowPrompt: string
  workflowError: string
  isGeneratingWorkflow: boolean
  pendingWorkflowPreview?: PendingWorkflowPreview | null
  isApplyingWorkflowPreview?: boolean
  manualReviewRequired?: boolean
  onGenerateWorkflow: (event?: FormEvent<HTMLFormElement>, attachments?: UploadedFile[]) => void
  onConfirmWorkflowPreview?: () => void
  onCancelWorkflowPreview?: () => void
  onManualReviewRequiredChange?: (required: boolean) => void
  onCancelGeneration: () => void
  onWorkflowPromptChange: (value: string) => void
  onNewConversation: () => void
  workflows?: WorkflowDefinition[]
}) {
  const { editUserMessage, generationActivities, generationSteps, messages } = useConversationCopilotStoreAdapter()
  const orderedMessages = useMemo(
    () => [...messages].sort((a, b) => a.timestamp - b.timestamp),
    [messages],
  )
  const transcriptRef = useRef<HTMLDivElement>(null)
  const composerRef = useRef<HTMLTextAreaElement>(null)
  const [attachedFiles, setAttachedFiles] = useState<UploadedFile[]>([])
  const [showResourcePalette, setShowResourcePalette] = useState(false)

  const {
    uploading,
    error,
    dragging,
    fileInputRef,
    uploadFile,
    handleFileChange,
    handleDragEnter,
    handleDragOver,
    handleDragLeave,
    handleDrop,
    clearError,
  } = useFileUpload({ disabled: isGeneratingWorkflow })

  const liveAssistantMessageIndex = isGeneratingWorkflow
    && orderedMessages[orderedMessages.length - 1]?.role === 'assistant'
    ? orderedMessages.length - 1
    : -1

  useEffect(() => {
    const transcript = transcriptRef.current
    if (!transcript) return

    requestAnimationFrame(() => {
      if (isGeneratingWorkflow) {
        const processPanel = transcript.querySelector<HTMLElement>('[data-workflow-live-process]')
        if (processPanel) {
          const transcriptTop = transcript.getBoundingClientRect().top
          const processTop = processPanel.getBoundingClientRect().top - transcriptTop + transcript.scrollTop
          transcript.scrollTo({ top: Math.max(0, processTop - 12), behavior: 'auto' })
          return
        }
      }
      transcript.scrollTop = transcript.scrollHeight
    })
  }, [orderedMessages.length, isGeneratingWorkflow])

  const generating = isGeneratingWorkflow
  const previewLines = diffLines(pendingWorkflowPreview?.workflowDiff)
  const previewDiff = pendingWorkflowPreview?.workflowDiff
  const hasMessages = orderedMessages.length > 0
  const isEditingWorkflow = Boolean(workflow)
  const suggestions = isEditingWorkflow ? editWorkflowSuggestions : newWorkflowSuggestions

  const composerPlaceholder = generating
    ? '正在处理工作流...'
    : '需要千智做什么呢？'
  const handleComposerKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    if (!workflowPrompt.trim() || generating) return
    onGenerateWorkflow(undefined, attachedFiles.length > 0 ? attachedFiles : undefined)
    setAttachedFiles([])
  }

  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!workflowPrompt.trim() || generating) return
    onGenerateWorkflow(event, attachedFiles.length > 0 ? attachedFiles : undefined)
    setAttachedFiles([])
  }

  function handleFileSelected(event: React.ChangeEvent<HTMLInputElement>) {
    handleFileChange(event, (file) => {
      setAttachedFiles((prev) => [...prev, file])
    })
  }

  function removeAttachedFile(index: number) {
    setAttachedFiles((prev) => prev.filter((_, i) => i !== index))
  }

  function handleComposerPaste(event: React.ClipboardEvent<HTMLTextAreaElement>) {
    const image = Array.from(event.clipboardData.items)
      .find((item) => item.kind === 'file' && item.type.startsWith('image/'))
      ?.getAsFile()
    if (!image) return
    event.preventDefault()
    void uploadFile(image).then((file) => {
      if (file) setAttachedFiles((prev) => [...prev, file])
    })
  }

  function handleEditMessage(messageId: string) {
    if (generating) return
    const content = editUserMessage(messageId)
    if (!content) return
    onWorkflowPromptChange(content)
    requestAnimationFrame(() => composerRef.current?.focus())
  }

  return (
    <div className={`copilotContent ${generating ? 'copilotGenerating' : ''}`}>
      <div className="copilotTranscript" ref={transcriptRef}>
        {!hasMessages && !generating && (
          <div className="copilotEmptyState">
            <img className="copilotEmptyMark" src="/workflow-ui/assistant-mark.png" alt="" />
            <h2>Hi， 我是千智</h2>
            <div className="followUps" aria-label={isEditingWorkflow ? '常用修改' : '常用创建'}>
              {suggestions.map((suggestion) => (
                <button key={suggestion} onClick={() => onWorkflowPromptChange(suggestion)} type="button">
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        )}

        {orderedMessages.map((msg, index) => (
          <WorkflowMessageBubble
            key={msg.id}
            liveGeneration={index === liveAssistantMessageIndex ? {
              activities: generationActivities,
              steps: generationSteps,
            } : undefined}
            message={msg}
            onEdit={handleEditMessage}
          />
        ))}

        {generating && liveAssistantMessageIndex < 0 ? (
          <div className="workflowLiveProcess" data-workflow-live-process>
            <LiveGenerationMessage steps={generationSteps} activities={generationActivities} />
          </div>
        ) : null}

        {workflowError ? (
          <div className="copilotError">
            <AlertTriangle size={16} />
            {workflowError}
          </div>
        ) : null}

        {pendingWorkflowPreview ? (
          <div className="copilotPreviewCard">
            <div className="copilotPreviewHeader">
              <span>
                <Sparkles size={15} />
                待确认的工作流变更
              </span>
              <small>确认后才会写入画布和数据库</small>
            </div>
            <div className="copilotPreviewStats">
              <span>新增 {previewDiff?.addedNodes?.length || 0}</span>
              <span>更新 {previewDiff?.updatedNodes?.length || 0}</span>
              <span>删除 {previewDiff?.removedNodeIds?.length || 0}</span>
              <span>连线 {previewDiff?.addedEdges?.length || 0}</span>
            </div>
            <div className="copilotPreviewBody">
              {previewLines.length ? previewLines.map((line) => (
                <p key={line}>{line}</p>
              )) : (
                <p>{pendingWorkflowPreview.content || '已生成预览，可确认应用。'}</p>
              )}
            </div>
            <div className="copilotPreviewActions">
              <button
                type="button"
                onClick={onCancelWorkflowPreview}
                disabled={isApplyingWorkflowPreview}
              >
                取消
              </button>
              <button
                className="primary"
                type="button"
                onClick={onConfirmWorkflowPreview}
                disabled={isApplyingWorkflowPreview || generating}
              >
                {isApplyingWorkflowPreview ? '应用中...' : '确认应用'}
              </button>
            </div>
          </div>
        ) : null}


      </div>

      {/* 隐藏的文件输入 */}
      <input
        ref={fileInputRef}
        type="file"
        style={{ display: 'none' }}
        onChange={handleFileSelected}
        accept="*/*"
      />

      <div className="copilotComposerDock">
        {onManualReviewRequiredChange ? (
          <div className="copilotApprovalBar">
            <label
              className="copilotApprovalMode"
              title={manualReviewRequired ? '工作流编辑将在确认后应用' : '工作流编辑将直接应用'}
            >
              <input
                type="checkbox"
                checked={manualReviewRequired}
                disabled={generating || isApplyingWorkflowPreview}
                onChange={(event) => onManualReviewRequiredChange(event.target.checked)}
              />
              <img className="copilotApprovalIcon" src="/workflow-ui/approval.png" alt="" />
              <span>审批 · {manualReviewRequired ? '编辑需确认' : '直接应用'}</span>
              <img className="copilotApprovalChevron" src="/workflow-ui/chevron-down.png" alt="" />
            </label>
          </div>
        ) : null}

        <form
          className={`copilotComposer${generating ? ' composerDisabled' : ''}${dragging ? ' dragging' : ''}`}
          onDragEnter={handleDragEnter}
          onDragLeave={handleDragLeave}
          onDragOver={handleDragOver}
          onDrop={(event) => void handleDrop(event, (file) => {
            setAttachedFiles((prev) => [...prev, file])
          })}
          onSubmit={handleFormSubmit}
        >
          {dragging ? <div className="composerDropHint" aria-hidden="true">松开以上传文档</div> : null}
          <AttachedFilesList files={attachedFiles} onRemove={removeAttachedFile} />

          <textarea
            onPaste={handleComposerPaste}
            ref={composerRef}
            onChange={(event) => onWorkflowPromptChange(event.target.value)}
            onKeyDown={handleComposerKeyDown}
            placeholder={composerPlaceholder}
            rows={3}
            value={workflowPrompt}
            disabled={generating}
          />
          <div className="copilotToolbar">
            <div className="chatToolbarLeft">
              <button type="button" disabled={generating} onClick={onNewConversation} title="新对话">
                <img src="/workflow-ui/add.png" alt="" />
              </button>
              <button
                type="button"
                disabled={generating || uploading}
                title={uploading ? '上传中...' : '上传附件'}
                onClick={() => fileInputRef.current?.click()}
              >
                {uploading ? <Loader2 size={20} className="spin" /> : <img src="/workflow-ui/attachment.png" alt="" />}
              </button>
              <div className="copilotResourceMenuAnchor">
                <button
                  type="button"
                  disabled={generating}
                  onClick={() => setShowResourcePalette((value) => !value)}
                  title="添加资源"
                >
                  <img src="/workflow-ui/resources.png" alt="" />
                </button>
                <ResourcePalette
                  open={showResourcePalette}
                  onClose={() => setShowResourcePalette(false)}
                  workflows={workflows}
                  selectedRefs={attachedFiles.map((file) => ({ type: 'file', id: file.id, title: file.name, active: true }))}
                  onSelectResource={(ref) => {
                    if (ref.type === 'file') {
                      setAttachedFiles((previous) => [
                        ...previous,
                        { id: ref.id, url: '', name: ref.title || ref.id, size: 0, contentType: '' },
                      ])
                    }
                  }}
                  onDeselectResource={(refId) => {
                    setAttachedFiles((previous) => previous.filter((file) => file.id !== refId))
                  }}
                />
              </div>
            </div>
            <div className="chatToolbarRight">
              <button type="button" disabled={generating} title="语音">
                <img src="/workflow-ui/microphone.png" alt="" />
              </button>
              {generating ? (
                <button className="chatSendCircle" onClick={onCancelGeneration} type="button" title="中止回答">
                  <X size={18} strokeWidth={2.5} />
                </button>
              ) : (
                <button className="chatSendCircle" type="submit" title="发送">
                  <img src="/workflow-ui/send.png" alt="" />
                </button>
              )}
            </div>
          </div>

          {error && (
            <div className="uploadError">
              {error}
              <button type="button" onClick={clearError} className="uploadErrorClose">
                <X size={12} />
              </button>
            </div>
          )}
        </form>
      </div>
    </div>
  )
}
