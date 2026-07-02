'use client'

import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowUp,
  Bot,
  Brain,
  Check,
  Cpu,
  Dot,
  Loader2,
  Mic,
  Paperclip,
  Plus,
  Slash,
  Sparkles,
  Wrench,
  Workflow,
  X,
} from 'lucide-react'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff } from '@/lib/workflows'
import { useConversationStore, type GenerationActivity, type GenerationStep, type Message } from '@/stores/conversation'
import { MarkdownRenderer } from '@/components/ui/markdown'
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

const ACTIVITY_ICONS: Record<GenerationActivity['kind'], typeof Sparkles> = {
  start: Sparkles,
  info: Dot,
  analysis: Cpu,
  success: Check,
  error: AlertTriangle,
  heartbeat: Activity,
  subagent: Bot,
  tool: Wrench,
}

const TOOL_LABELS: Record<string, string> = {
  edit_workflow: '编辑工作流',
  get_workflow: '读取工作流',
  list_nodes: '查看当前节点',
  search_nodes: '查找相关节点',
  get_workflow_run_options: '获取运行入口',
  get_node_upstream_references: '获取上游引用',
}

function looksLikeRawJson(content: string) {
  const value = content.trim()
  return value.startsWith('{') || value.startsWith('```json') || value.includes('"action"') || value.includes('"params"')
}

function toolLabel(name: string) {
  return TOOL_LABELS[name] || name
}

function toolTarget(call: WorkflowCopilotToolCall) {
  const args = call.arguments || {}
  const title = args.title || args.nodeTitle || args.nodeType || args.nodeId || args.query
  return typeof title === 'string' && title ? title : ''
}

function toolStatus(call: WorkflowCopilotToolCall) {
  if (call.result?.errors?.length) return call.result.errors[0]
  if (call.result?.summary) return call.result.summary
  if (call.result?.ok === false) return '执行失败'
  return '已完成'
}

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

function buildAssistantSummary(message: Message) {
  const lines = diffLines(message.workflowDiff)
  if (lines.length > 0) return `已完成这次工作流调整：${lines.join('；')}。`
  if (message.toolCalls?.length) return '已完成这次工作流检查，下面是执行过程。'
  return message.content
}

function ToolTimeline({ toolCalls }: { toolCalls: WorkflowCopilotToolCall[] }) {
  if (!toolCalls.length) return null
  return (
    <div className="copilotToolTimeline">
      {toolCalls.map((call, index) => (
        <div className={`copilotToolStep ${call.result?.ok === false ? 'toolStepError' : ''}`} key={`${call.name}-${index}`}>
          <span className="toolStepIndex">{index + 1}</span>
          <div className="toolStepBody">
            <strong>{toolLabel(call.name)}</strong>
            <span>{[toolTarget(call), toolStatus(call)].filter(Boolean).join(' · ')}</span>
          </div>
        </div>
      ))}
    </div>
  )
}

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === 'user'
  const toolCalls = message.toolCalls || []
  const lines = diffLines(message.workflowDiff)
  const shouldHideRawContent = !isUser && toolCalls.length > 0 && looksLikeRawJson(message.content)
  const assistantContent = shouldHideRawContent ? buildAssistantSummary(message) : message.content

  return (
    <div className={`messageBubble ${isUser ? 'messageUser' : 'messageAssistant'}`}>
      {isUser ? (
        <div className="messageUserBubble">{message.content}</div>
      ) : (
        <div className="messageAssistantText">
          <MarkdownRenderer content={assistantContent} />
          <ToolTimeline toolCalls={toolCalls} />
          {toolCalls.length > 0 || lines.length > 0 ? (
            <div className="copilotChangeSummary">
              {toolCalls.length > 0 ? (
                <div className="copilotChangeLine">
                  <Check size={13} />
                  调用 {toolCalls.length} 个工作流工具
                </div>
              ) : null}
              {lines.map((line) => (
                <div className="copilotChangeLine" key={line}>
                  <Workflow size={13} />
                  {line}
                </div>
              ))}
            </div>
          ) : null}
        </div>
      )}
    </div>
  )
}

function ActivityFeed({ activities, excludeLast }: { activities: GenerationActivity[]; excludeLast?: boolean }) {
  if (!activities.length) return null
  const visibleActivities = activities.filter((activity, index) => {
    if (activity.kind !== 'heartbeat' && activity.title !== '持续处理中') return true
    return !activities.slice(index + 1).some((item) => (
      (item.kind === 'heartbeat' || item.title === '持续处理中') &&
      (item.stepId || '') === (activity.stepId || '')
    ))
  })
  // 排除最新的一条（已在 header 中展示），避免重复
  const feedItems = excludeLast && visibleActivities.length > 1
    ? visibleActivities.slice(0, -1)
    : visibleActivities
  return (
    <div className="thinkingActivityList">
      {feedItems.slice(-15).map((activity) => {
        const Icon = ACTIVITY_ICONS[activity.kind] || Sparkles
        return (
          <div key={activity.id} className={`thinkingActivityItem kind-${activity.kind}`}>
            <div className="thinkingActivityIcon">
              <Icon size={14} />
            </div>
            <div className="thinkingActivityBody">
              <div className="thinkingActivityTitle">{activity.title}</div>
              <div className="thinkingActivityDetail">{activity.detail}</div>
            </div>
          </div>
        )
      })}
    </div>
  )
}

export function LiveGenerationMessage({
  activities,
}: {
  steps?: GenerationStep[]
  activities: GenerationActivity[]
}) {
  const latestActivity = activities[activities.length - 1]
  const currentLabel = latestActivity?.title || 'Thinking'
  const currentDetail = latestActivity?.detail || '正在启动 Agent...'

  return (
    <div className="messageBubble messageAssistant liveGenerationMessage">
      <div className="messageAssistantText">
        <div className="thinkingLine">
          <div className="thinkingBrain">
            <Brain size={17} />
          </div>
          <div className="thinkingCopy">
            <div className="thinkingTitle">
              <span>Thinking</span>
              {activities.length > 0 && (
                <span style={{ fontSize: 11, color: '#94a3b8', fontWeight: 400, marginLeft: 4 }}>
                  ({activities.length} events)
                </span>
              )}
              <Loader2 className="spin" size={13} />
            </div>
            <div className="thinkingDetail">
              <strong>{currentLabel}</strong>
              <span>{currentDetail}</span>
            </div>
          </div>
        </div>

        <ActivityFeed activities={activities} excludeLast />
      </div>
    </div>
  )
}

export function CopilotPanel({
  workflow,
  workflowPrompt,
  workflowError,
  isGeneratingWorkflow,
  onGenerateWorkflow,
  onCancelGeneration,
  onWorkflowPromptChange,
  onNewConversation,
  workflows = [],
}: {
  workflow: WorkflowDefinition | null
  workflowPrompt: string
  workflowError: string
  isGeneratingWorkflow: boolean
  onGenerateWorkflow: (event?: FormEvent<HTMLFormElement>, attachments?: UploadedFile[]) => void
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
  const transcriptRef = useRef<HTMLDivElement>(null)
  const [attachedFiles, setAttachedFiles] = useState<UploadedFile[]>([])
  const [showResourcePalette, setShowResourcePalette] = useState(false)

  const { uploading, error, fileInputRef, handleFileChange } = useFileUpload()

  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
    }
  }, [orderedMessages, isGeneratingWorkflow, generationSteps, generationActivities])

  const generating = isGeneratingWorkflow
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

        {orderedMessages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}

        {generating && <LiveGenerationMessage activities={generationActivities} />}

        {workflowError ? (
          <div className="copilotError">
            <AlertTriangle size={16} />
            {workflowError}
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
        {attachedFiles.length > 0 && (
          <div className="attachedFilesList">
            {attachedFiles.map((file, index) => (
              <div key={file.id} className="attachedFile">
                <div className="attachedFileIcon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                    <polyline points="14 2 14 8 20 8" />
                    <line x1="16" y1="13" x2="8" y2="13" />
                    <line x1="16" y1="17" x2="8" y2="17" />
                    <polyline points="10 9 9 9 8 9" />
                  </svg>
                </div>
                <span className="attachedFileName" title={file.name}>{file.name}</span>
                <button type="button" className="attachedFileRemove" onClick={() => removeAttachedFile(index)} title="移除">
                  <X size={12} />
                </button>
              </div>
            ))}
          </div>
        )}

        <textarea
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
