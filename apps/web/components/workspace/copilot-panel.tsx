'use client'

import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  ArrowUp,
  Loader2,
  Mic,
  Paperclip,
  Plus,
  ShieldCheck,
  Slash,
  Sparkles,
  X,
} from 'lucide-react'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff } from '@/lib/workflows'
import { useConversationStore } from '@/stores/conversation'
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
  const messages = useConversationStore((s) => s.messages)
  const orderedMessages = useMemo(
    () => [...messages].sort((a, b) => a.timestamp - b.timestamp),
    [messages],
  )
  const generationSteps = useConversationStore((s) => s.generationSteps)
  const generationActivities = useConversationStore((s) => s.generationActivities)
  const editUserMessage = useConversationStore((s) => s.editUserMessage)
  const transcriptRef = useRef<HTMLDivElement>(null)
  const composerRef = useRef<HTMLTextAreaElement>(null)
  const [attachedFiles, setAttachedFiles] = useState<UploadedFile[]>([])
  const [showResourcePalette, setShowResourcePalette] = useState(false)

  const { uploading, error, fileInputRef, uploadFile, handleFileChange } = useFileUpload()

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
  const assistantTitle = isEditingWorkflow ? (workflow?.name || '继续修改当前工作流') : '创建一个新工作流'
  const emptyDescription = useMemo(() => {
    if (!workflow) return '描述你想自动化的业务流程，我会从零生成可编辑、可运行的工作流。'
    return workflow.description || '当前工作流已加载。你可以继续让我增加节点、调整条件、修改通知方式或优化配置。'
  }, [workflow])
  const modeHint = isEditingWorkflow
    ? '我会先读取当前节点和会话历史，再通过小步工具调用完成修改，并把变更同步到画布。'
    : '我会根据你的业务目标规划节点、连线和基础配置，然后直接生成到画布。'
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
          <>
            <h2>{assistantTitle}</h2>
            <p>{emptyDescription}</p>
            <p>{modeHint}</p>
          </>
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

        {!hasMessages && !generating && (
          <div className="followUps">
            <span>{isEditingWorkflow ? '常用修改' : '常用创建'}</span>
            {suggestions.map((suggestion, index) => (
              <button key={suggestion} onClick={() => onWorkflowPromptChange(suggestion)} type="button">
                <small>{index + 1}</small>
                {suggestion}
                <span>&rarr;</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* 隐藏的文件输入 */}
      <input
        ref={fileInputRef}
        type="file"
        style={{ display: 'none' }}
        onChange={handleFileSelected}
        accept="*/*"
      />

      {/* 资源面板 */}
      <div style={{ position: 'relative', display: 'inline-block' }}>
        <ResourcePalette
          open={showResourcePalette}
          onClose={() => setShowResourcePalette(false)}
          workflows={workflows}
          selectedRefs={attachedFiles.map((f) => ({ type: 'file', id: f.id, title: f.name, active: true }))}
          onSelectResource={(ref) => {
            if (ref.type === 'file') {
              setAttachedFiles((prev) => [
                ...prev,
                { id: ref.id, url: '', name: ref.title || ref.id, size: 0, contentType: '' },
              ])
            }
          }}
          onDeselectResource={(refId) => {
            setAttachedFiles((prev) => prev.filter((f) => f.id !== refId))
          }}
        />
      </div>

      <form className={`copilotComposer ${generating ? 'composerDisabled' : ''}`} onSubmit={handleFormSubmit}>
        {/* 附件列表 */}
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
            <button
              type="button"
              disabled={generating}
              onClick={() => setShowResourcePalette((v) => !v)}
              title="添加资源"
            >
              <Plus size={17} />
            </button>
            <button
              type="button"
              disabled={generating || uploading}
              title={uploading ? '上传中...' : '上传附件'}
              onClick={() => fileInputRef.current?.click()}
            >
              {uploading ? <Loader2 size={17} className="spin" /> : <Paperclip size={17} />}
            </button>
            <button type="button" disabled={generating} title="快捷命令">
              <Slash size={17} />
            </button>
            {workflow && onManualReviewRequiredChange ? (
              <>
                <span className="chatToolbarDivider" aria-hidden="true" />
                <label
                  className={`copilotReviewToggle copilotReviewToggleToolbar ${manualReviewRequired ? 'active' : ''}`}
                  title={manualReviewRequired ? '工作流编辑将在确认后应用' : '工作流编辑将直接应用'}
                >
                  <input
                    type="checkbox"
                    checked={manualReviewRequired}
                    disabled={generating || isApplyingWorkflowPreview}
                    onChange={(event) => onManualReviewRequiredChange(event.target.checked)}
                  />
                  <ShieldCheck size={15} aria-hidden="true" />
                  <span>{manualReviewRequired ? '编辑需确认' : '编辑直接应用'}</span>
                </label>
              </>
            ) : null}
          </div>
          <div className="chatToolbarRight">
            <button type="button" disabled={generating} title="语音">
              <Mic size={17} />
            </button>
            {generating ? (
              <button className="chatSendCircle" onClick={onCancelGeneration} type="button" title="中止回答">
                <X size={18} strokeWidth={2.5} />
              </button>
            ) : (
              <button className="chatSendCircle" type="submit" title="发送">
                <ArrowUp size={18} strokeWidth={2.5} />
              </button>
            )}
          </div>
        </div>

        {/* 上传错误提示 */}
        {error && (
          <div className="uploadError">
            {error}
            <button type="button" onClick={() => {}} className="uploadErrorClose">
              <X size={12} />
            </button>
          </div>
        )}
      </form>
    </div>
  )
}
