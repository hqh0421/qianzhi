'use client'

/**
 * 独立聊天界面。
 * 居中问候 + 输入框 + 建议操作 + 消息历史。
 */

import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowUp, Database, FileText, History, Loader2, Logs, Mic, Paperclip, Plus, ShieldCheck, Slash, Table2, Workflow, X } from 'lucide-react'
import { useConversationStore } from '@/stores/conversation'
import { AttachedFilesList, BasicMessageBubble, LiveGenerationMessage } from '@/components/workspace/chat-shared'
import { ConversationInputHistory } from '@/components/workspace/conversation-input-history'
import { useFileUpload, type UploadedFile } from '@/hooks/use-file-upload'
import { ResourcePalette } from '@/components/workspace/resource-palette'
import type { WorkflowDefinition } from '@/lib/workflows'
import type { AgentApprovalMode, AgentResourceRef, AgentSurface } from '@/hooks/use-agent-chat'

/** 根据选中资源自动推导 surface */
function deriveSurface(refs: AgentResourceRef[]): AgentSurface {
  if (!refs.length) return 'workspace_agent'
  const types = new Set(refs.map((r) => r.type))
  if (types.size === 1 && types.has('knowledgebase')) return 'knowledge_agent'
  return 'workspace_agent'
}

const suggestedActions = [
  { icon: '🔗', label: '接入企业微信通知' },
  { icon: '', label: '增加知识库检索节点' },
  { icon: '⏰', label: '改成工作日 9 点运行' },
  { icon: '', label: '把结果写入客户表' },
]

function ResourceRefIcon({ type }: { type: string }) {
  if (type === 'workflow') return <Workflow size={13} />
  if (type === 'knowledgebase') return <Database size={13} />
  if (type === 'table') return <Table2 size={13} />
  if (type === 'log') return <Logs size={13} />
  return <FileText size={13} />
}

function SelectedResourceRefsList({
  refs,
  onRemove,
}: {
  refs: AgentResourceRef[]
  onRemove: (id: string) => void
}) {
  if (!refs.length) return null
  return (
    <div className="selectedResourceRefsList">
      {refs.map((ref) => (
        <div key={`${ref.type}:${ref.id}`} className="selectedResourceRef">
          <span className="selectedResourceRefIcon"><ResourceRefIcon type={ref.type} /></span>
          <span className="selectedResourceRefName" title={ref.title || ref.id}>{ref.title || ref.id}</span>
          <button type="button" className="selectedResourceRefRemove" onClick={() => onRemove(ref.id)} title="移除">
            <X size={12} />
          </button>
        </div>
      ))}
    </div>
  )
}

export function ChatView({
  onSend,
  onCancel,
  workflows = [],
  onSelectWorkflow,
  approvalMode,
  onApprovalModeChange,
  onApprove,
  onRewind,
}: {
  onSend: (prompt: string, attachments?: UploadedFile[], resourceRefs?: AgentResourceRef[], surface?: AgentSurface, approvedToolCallKeys?: string[]) => void
  onCancel?: () => void
  workflows?: WorkflowDefinition[]
  onSelectWorkflow?: (workflow: WorkflowDefinition) => void
  approvalMode: AgentApprovalMode
  onApprovalModeChange: (mode: AgentApprovalMode) => void
  onApprove: (approvalId: string, keys: string[]) => void | Promise<void>
  onRewind?: (messageId: string) => Promise<string | null>
}) {
  const messages = useConversationStore((s) => s.messages)
  const orderedMessages = useMemo(
    () => [...messages].sort((a, b) => a.timestamp - b.timestamp),
    [messages],
  )
  const storeGenerating = useConversationStore((s) => s.isGenerating)
  const generationSteps = useConversationStore((s) => s.generationSteps)
  const generationActivities = useConversationStore((s) => s.generationActivities)
  const editUserMessage = useConversationStore((s) => s.editUserMessage)
  const messagesRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const [attachedFiles, setAttachedFiles] = useState<UploadedFile[]>([])
  const [selectedResourceRefs, setSelectedResourceRefs] = useState<AgentResourceRef[]>([])
  const [showResourcePalette, setShowResourcePalette] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [activeHistoryMessageId, setActiveHistoryMessageId] = useState<string | null>(null)

  const { uploading, error, fileInputRef, uploadFile, handleFileChange } = useFileUpload()

  // 仅使用当前聊天上下文的状态；工作流助手运行态不能阻塞新对话。
  const generating = storeGenerating

  const hasMessages = orderedMessages.length > 0
  const userMessages = useMemo(
    () => orderedMessages.filter((message) => message.role === 'user' && message.content.trim()),
    [orderedMessages],
  )
  const lastAssistantIndex = useMemo(() => {
    for (let i = orderedMessages.length - 1; i >= 0; i -= 1) {
      if (orderedMessages[i].role === 'assistant') return i
    }
    return -1
  }, [orderedMessages])

  const lastAssistantContent = useMemo(() => {
    if (lastAssistantIndex < 0) return ''
    return orderedMessages[lastAssistantIndex]?.content ?? ''
  }, [orderedMessages, lastAssistantIndex])

  const isNearBottom = useRef(true)

  useEffect(() => {
    const container = messagesRef.current
    if (!container) return
    if (generating || isNearBottom.current) {
      container.scrollTo({ top: container.scrollHeight, behavior: generating ? 'auto' : 'smooth' })
    }
  }, [orderedMessages.length, generating, lastAssistantContent, generationSteps, generationActivities])

  useEffect(() => {
    const container = messagesRef.current
    if (!container) return
    const handleScroll = () => {
      const threshold = 100
      isNearBottom.current = container.scrollHeight - container.scrollTop - container.clientHeight < threshold
    }
    container.addEventListener('scroll', handleScroll)
    return () => container.removeEventListener('scroll', handleScroll)
  }, [])

  useEffect(() => {
    setActiveHistoryMessageId(userMessages.at(-1)?.id ?? null)
  }, [userMessages.length, userMessages.at(-1)?.id])

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const input = inputRef.current
    if (!input || !input.value.trim() || generating) return
    const refs = selectedResourceRefs.length > 0 ? selectedResourceRefs : undefined
    const surface: AgentSurface = deriveSurface(selectedResourceRefs)
    onSend(input.value.trim(), attachedFiles.length > 0 ? attachedFiles : undefined, refs, surface)
    input.value = ''
    setAttachedFiles([])
    setSelectedResourceRefs([])
  }

  function handleSuggestionClick(label: string) {
    if (generating) return
    onSend(label)
  }

  async function handleEditMessage(messageId: string, nextContent: string) {
    if (generating) return false
    const originalContent = onRewind
      ? await onRewind(messageId)
      : editUserMessage(messageId)
    if (!originalContent) return false
    onSend(nextContent)
    return true
  }

  function handleHistorySelect(messageId: string) {
    setActiveHistoryMessageId(messageId)
    const container = messagesRef.current
    const message = document.getElementById(`chat-message-${messageId}`)
    if (container && message) {
      const targetTop = message.offsetTop - Math.max(0, (container.clientHeight - message.clientHeight) / 2)
      container.scrollTo({ top: targetTop, behavior: 'smooth' })
    }
    if (window.matchMedia('(max-width: 760px)').matches) setHistoryOpen(false)
  }

  function handleMessagesScroll(event: React.UIEvent<HTMLDivElement>) {
    const containerRect = event.currentTarget.getBoundingClientRect()
    const threshold = containerRect.top + Math.min(180, containerRect.height * 0.35)
    let activeId = userMessages[0]?.id ?? null
    for (const message of userMessages) {
      const element = document.getElementById(`chat-message-${message.id}`)
      if (element && element.getBoundingClientRect().top <= threshold) activeId = message.id
    }
    setActiveHistoryMessageId(activeId)
  }

  function handleInputKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    const input = inputRef.current
    if (!input || !input.value.trim() || generating) return
    const refs = selectedResourceRefs.length > 0 ? selectedResourceRefs : undefined
    const surface: AgentSurface = deriveSurface(selectedResourceRefs)
    onSend(input.value.trim(), attachedFiles.length > 0 ? attachedFiles : undefined, refs, surface)
    input.value = ''
    setAttachedFiles([])
    setSelectedResourceRefs([])
  }

  function handleFileSelected(event: React.ChangeEvent<HTMLInputElement>) {
    handleFileChange(event, (file) => {
      setAttachedFiles((prev) => [...prev, file])
    })
  }

  function handleInputPaste(event: React.ClipboardEvent<HTMLTextAreaElement>) {
    const image = Array.from(event.clipboardData.items)
      .find((item) => item.kind === 'file' && item.type.startsWith('image/'))
      ?.getAsFile()
    if (!image) return
    event.preventDefault()
    void uploadFile(image).then((file) => {
      if (file) setAttachedFiles((prev) => [...prev, file])
    })
  }

  function removeAttachedFile(index: number) {
    setAttachedFiles((prev) => prev.filter((_, i) => i !== index))
  }

  return (
    <div className={`chatExperience${historyOpen ? ' historyOpen' : ''}`}>
      <section className="chatView">
      {userMessages.length > 0 ? <button
        className="chatHistoryToggle"
        aria-expanded={historyOpen}
        onClick={() => setHistoryOpen((value) => !value)}
        title={historyOpen ? '收起输入历史' : '展开输入历史'}
        type="button"
      >
        <History size={17} />
      </button> : null}

      {/* 隐藏的文件输入 */}
      <input
        ref={fileInputRef}
        type="file"
        style={{ display: 'none' }}
        onChange={handleFileSelected}
        accept="*/*"
      />

      {/* ── 消息列表（有消息时显示）── */}
      {hasMessages && (
        <div className="chatMessages" onScroll={handleMessagesScroll} ref={messagesRef}>
          {orderedMessages.map((msg, index) => (
            <div id={`chat-message-${msg.id}`} key={msg.id}>
              <BasicMessageBubble
                message={msg}
                onEdit={handleEditMessage}
                liveGeneration={generating && index === lastAssistantIndex ? {
                  steps: generationSteps,
                  activities: generationActivities,
                  defaultExpanded: true,
                } : undefined}
                onApprove={onApprove}
              />
            </div>
          ))}
          {generating && lastAssistantIndex < 0 && (
            generationSteps.length > 0 || generationActivities.length > 0 ? (
              <LiveGenerationMessage
                steps={generationSteps}
                activities={generationActivities}
                defaultExpanded
              />
            ) : (
              <div className="chatMessage chatMessageAssistant">
                <div className="chatMessageAssistantText chatTyping">
                  <span className="typingDot" />
                  <span className="typingDot" />
                  <span className="typingDot" />
                </div>
              </div>
            )
          )}
        </div>
      )}

      {/* ── 居中问候（无消息时）── */}
      {!hasMessages && (
        <div className="chatGreeting">
          <h1>千智，能帮你做什么？</h1>
          <p>描述你想自动化的业务流程，我会为你生成工作流。</p>
        </div>
      )}

      {/* ── 输入区 ── */}
      <div className="chatInputArea">
        {/* 资源面板 */}
        <div style={{ position: 'relative', display: 'inline-block' }}>
          <ResourcePalette
            open={showResourcePalette}
            onClose={() => setShowResourcePalette(false)}
            workflows={workflows}
            selectedRefs={selectedResourceRefs}
            onSelectResource={(ref) => setSelectedResourceRefs((prev) => (
              prev.some((item) => item.type === ref.type && item.id === ref.id) ? prev : [...prev, ref]
            ))}
            onDeselectResource={(refId) => setSelectedResourceRefs((prev) => prev.filter((r) => r.id !== refId))}
            onSelectWorkflow={onSelectWorkflow}
          />
        </div>

        {/* 附件列表 */}
        <AttachedFilesList files={attachedFiles} onRemove={removeAttachedFile} />
        <SelectedResourceRefsList refs={selectedResourceRefs} onRemove={(refId) => setSelectedResourceRefs((prev) => prev.filter((r) => r.id !== refId))} />

        <form className="chatInputForm" id="chat-form" onSubmit={handleSubmit}>
        <textarea
          onPaste={handleInputPaste}
            ref={inputRef}
            className="chatInput"
            disabled={generating}
            onKeyDown={handleInputKeyDown}
            placeholder="需要千智做什么呢？"
            rows={2}
          />
        </form>
        <div className="chatInputToolbar">
          <div className="chatToolbarLeft">
            <button
              type="button"
              className="chatToolbarBtn"
              title="添加资源"
              onClick={() => setShowResourcePalette((v) => !v)}
            >
              <Plus size={17} />
            </button>
            <button
              type="button"
              className="chatToolbarBtn"
              title={uploading ? '上传中...' : '上传附件'}
              disabled={uploading || generating}
              onClick={() => fileInputRef.current?.click()}
            >
              {uploading ? <Loader2 size={17} className="spin" /> : <Paperclip size={17} />}
            </button>
            <button type="button" className="chatToolbarBtn" title="斜杠命令"><Slash size={17} /></button>
            <span className="chatToolbarDivider" aria-hidden="true" />
            <label className="agentApprovalMode" title="选择智能体执行工具时的审批规则">
              <ShieldCheck size={15} aria-hidden="true" />
              <span className="agentApprovalModeLabel">审批</span>
              <select
                aria-label="审批模式"
                value={approvalMode}
                onChange={(event) => onApprovalModeChange(event.target.value as AgentApprovalMode)}
                disabled={generating}
              >
                <option value="risk_only">仅风险操作</option>
                <option value="ask_every_time">请求批准</option>
                <option value="full_access">完全权限</option>
              </select>
            </label>
          </div>
          <div className="chatToolbarRight">
            <button type="button" className="chatToolbarBtn" title="语音"><Mic size={17} /></button>
            {generating ? (
              <button
                type="button"
                className="chatSendCircle"
                title="中止回答"
                onClick={onCancel}
              >
                <X size={18} strokeWidth={2.5} />
              </button>
            ) : (
              <button
                type="submit"
                className="chatSendCircle"
                form="chat-form"
                title="发送"
              >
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

        {/* ── 建议操作 ── */}
        {!hasMessages && (
          <div className="chatSuggestions">
            <span className="chatSuggestionsLabel">建议操作</span>
            <div className="chatSuggestionsGrid">
              {suggestedActions.map((action) => (
                <button
                  key={action.label}
                  className="chatSuggestionItem"
                  disabled={generating}
                  onClick={() => handleSuggestionClick(action.label)}
                  type="button"
                >
                  <span>{action.icon}</span>
                  <span>{action.label}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
      </section>
      {userMessages.length > 0 ? (
        <ConversationInputHistory
          messages={orderedMessages}
          activeMessageId={activeHistoryMessageId}
          open={historyOpen}
          onClose={() => setHistoryOpen(false)}
          onSelect={handleHistorySelect}
        />
      ) : null}
    </div>
  )
}
