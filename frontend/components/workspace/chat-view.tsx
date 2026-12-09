'use client'

/**
 * 独立聊天界面。
 * 居中问候 + 输入框 + 建议操作 + 消息历史。
 */

import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, Database, FileText, History, Loader2, Logs, Table2, Workflow, X } from 'lucide-react'
import { useConversationViewStoreAdapter } from '@/features/conversations/store/use-conversation-view-store-adapter'
import { useCurrentConversationId } from '@/features/conversations/store/use-conversation-context-store-adapter'
import { AgentApprovalCards } from '@/features/conversations/components/agent-approval-cards'
import { ConversationPlanStrip } from '@/components/plans/conversation-plan-strip'
import { useConversationApprovalResolutionController } from '@/features/conversations/hooks/use-conversation-approval-resolution-controller'
import { getAgentApprovalRequests, type AgentApprovalResolution } from '@/features/conversations/model/agent-approval'
import { AttachedFilesList, BasicMessageBubble, CitationDrawer, LiveGenerationMessage, type Citation } from '@/components/workspace/chat-shared'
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

const approvalModeOptions: Array<{ value: AgentApprovalMode; label: string }> = [
  { value: 'risk_only', label: '仅风险操作' },
  { value: 'ask_every_time', label: '请求批准' },
  { value: 'full_access', label: '完全权限' },
]
const suggestedActions = [
  { icon: '/home-ui/recommend-connect.png', label: '接入企业微信通知推送' },
  { icon: '/home-ui/recommend-workflow.png', label: '增加知识库检索节点' },
  { icon: '/home-ui/recommend-schedule.png', label: '配置工作日早九点自动运行' },
  { icon: '/home-ui/table.png', label: '流程结果同步写入客户表单' },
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
  onRewind,
}: {
  onSend: (prompt: string, attachments?: UploadedFile[], resourceRefs?: AgentResourceRef[], surface?: AgentSurface, approval?: AgentApprovalResolution) => void | Promise<void>
  onCancel?: () => void
  workflows?: WorkflowDefinition[]
  onSelectWorkflow?: (workflow: WorkflowDefinition) => void
  approvalMode: AgentApprovalMode
  onApprovalModeChange: (mode: AgentApprovalMode) => void
  onRewind?: (messageId: string) => Promise<string | null>
}) {
  const approvalController = useConversationApprovalResolutionController({ onSend })
  const currentConversationId = useCurrentConversationId()
  const {
    editUserMessage,
    generationActivities,
    generationSteps,
    isGenerating: storeGenerating,
    messages,
    reasoningDraft,
  } = useConversationViewStoreAdapter()
  const orderedMessages = useMemo(
    () => [...messages].sort((a, b) => a.timestamp - b.timestamp),
    [messages],
  )
  const messagesRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const [attachedFiles, setAttachedFiles] = useState<UploadedFile[]>([])
  const [inputValue, setInputValue] = useState('')
  const [selectedResourceRefs, setSelectedResourceRefs] = useState<AgentResourceRef[]>([])
  const [showResourcePalette, setShowResourcePalette] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [approvalMenuOpen, setApprovalMenuOpen] = useState(false)
  const firstMessageId = orderedMessages[0]?.id ?? null
  const conversationViewKey = currentConversationId || firstMessageId || 'new'
  const [citationView, setCitationView] = useState<{ ownerKey: string; citations: Citation[] }>({
    ownerKey: conversationViewKey,
    citations: [],
  })
  const activeCitations = citationView.ownerKey === conversationViewKey ? citationView.citations : []
  const [activeHistoryMessageId, setActiveHistoryMessageId] = useState<string | null>(null)
  // 仅使用当前聊天上下文的状态；工作流助手运行态不能阻塞新对话。
  const generating = storeGenerating

  useEffect(() => {
    setCitationView({ ownerKey: conversationViewKey, citations: [] })
    setApprovalMenuOpen(false)
  }, [conversationViewKey])

  useEffect(() => {
    const resume = () => {
      if (!generating) void onSend('我已完成登录，请使用当前托管浏览器会话继续执行之前的任务。')
    }
    window.addEventListener('qianzhi:rpa-resume', resume)
    return () => window.removeEventListener('qianzhi:rpa-resume', resume)
  }, [generating, onSend])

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
  } = useFileUpload({ disabled: generating })

  const hasMessages = orderedMessages.length > 0
  const approvalModeLabel = approvalModeOptions.find((item) => item.value === approvalMode)?.label || '仅风险操作'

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
  const lastScrollTop = useRef(0)

  useEffect(() => {
    isNearBottom.current = true
    lastScrollTop.current = 0
  }, [conversationViewKey])

  useEffect(() => {
    const container = messagesRef.current
    if (!container) return
    if (isNearBottom.current) {
      container.scrollTo({ top: container.scrollHeight, behavior: 'instant' })
      lastScrollTop.current = container.scrollTop
    }
  }, [conversationViewKey, orderedMessages.length, generating, lastAssistantContent, generationSteps, generationActivities])

  useEffect(() => {
    setActiveHistoryMessageId(userMessages.at(-1)?.id ?? null)
  }, [userMessages.length, userMessages.at(-1)?.id])

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const input = inputRef.current
    if (!input || !input.value.trim() || generating) return
    const refs = selectedResourceRefs.length > 0 ? selectedResourceRefs : undefined
    const surface: AgentSurface = deriveSurface(selectedResourceRefs)
    isNearBottom.current = true
    onSend(input.value.trim(), attachedFiles.length > 0 ? attachedFiles : undefined, refs, surface)
    input.value = ''
    setInputValue('')
    setAttachedFiles([])
    setSelectedResourceRefs([])
  }

  function handleSuggestionClick(label: string) {
    if (generating) return
    isNearBottom.current = true
    onSend(label)
  }

  async function handleEditMessage(messageId: string, nextContent: string) {
    if (generating) return false
    const originalContent = onRewind
      ? await onRewind(messageId)
      : editUserMessage(messageId)
    if (!originalContent) return false
    isNearBottom.current = true
    onSend(nextContent)
    return true
  }

  async function handleRetryAssistant(messageIndex: number) {
    if (generating) return
    for (let index = messageIndex - 1; index >= 0; index -= 1) {
      const message = orderedMessages[index]
      if (message.role !== 'user' || !message.content.trim()) continue
      await handleEditMessage(message.id, message.content)
      return
    }
  }

  function handleHistorySelect(messageId: string) {
    isNearBottom.current = false
    setActiveHistoryMessageId(messageId)
    const container = messagesRef.current
    const message = document.getElementById(`chat-message-${messageId}`)
    if (container && message) {
      const containerRect = container.getBoundingClientRect()
      const messageRect = message.getBoundingClientRect()
      const composerHeight = container.querySelector<HTMLElement>('.chatInputArea')?.offsetHeight ?? 0
      const visibleHeight = Math.max(0, container.clientHeight - composerHeight)
      const targetTop = container.scrollTop
        + messageRect.top
        - containerRect.top
        - Math.max(24, (visibleHeight - messageRect.height) / 2)
      container.scrollTo({ top: Math.max(0, targetTop), behavior: 'smooth' })
    }
    if (window.matchMedia('(max-width: 760px)').matches) setHistoryOpen(false)
  }

  function handleMessagesScroll(event: React.UIEvent<HTMLDivElement>) {
    const container = event.currentTarget
    const scrollingUp = container.scrollTop < lastScrollTop.current
    isNearBottom.current = !scrollingUp && container.scrollHeight - container.scrollTop - container.clientHeight < 8
    lastScrollTop.current = container.scrollTop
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
    setInputValue('')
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
      <section className={`chatView${!hasMessages ? ' chatLanding' : ''}${activeCitations.length ? ' withReferences' : ''}`}>
        <div className="chatMainColumn" onScroll={handleMessagesScroll} ref={messagesRef}>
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
        <div className="chatMessages">
          {orderedMessages.map((msg, index) => (
            <div id={`chat-message-${msg.id}`} key={msg.id}>
              <BasicMessageBubble
                message={msg}
                onEdit={handleEditMessage}
                liveGeneration={generating && index === lastAssistantIndex ? {
                  steps: generationSteps,
                  activities: generationActivities,
                  // FR-3：正文开始流式后过程退为一行；点开可回看
                  defaultExpanded: false,
                } : undefined}
                reasoningText={generating && index === lastAssistantIndex ? reasoningDraft : undefined}
                approvalContent={(
                  <AgentApprovalCards
                    requests={getAgentApprovalRequests(msg)}
                    onApprove={approvalController.approve}
                    onReject={approvalController.reject}
                  />
                )}
                onOpenCitations={(citations) => setCitationView({ ownerKey: conversationViewKey, citations })}
                onRetry={msg.role === 'assistant' ? () => void handleRetryAssistant(index) : undefined}
              />
            </div>
          ))}
          {generating && lastAssistantIndex < 0 && (
            generationSteps.length > 0 || generationActivities.length > 0 ? (
              <LiveGenerationMessage
                steps={generationSteps}
                activities={generationActivities}
                reasoningText={reasoningDraft}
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
          <h1>Hi， 我是<span className="chatGreetingBrand">千智<img className="chatGreetingUnderline" src="/home-ui/docuihomeassets.png" alt="" /></span></h1>
          <p>一键搭建自动化业务流程，打造智能高效业务门户</p>
        </div>
      )}

      {/* ── 会话内计划条（AgentOS 阶段一：生成态计划卡片，只读 + 批准）── */}
      <ConversationPlanStrip conversationId={currentConversationId ?? undefined} messagesLength={orderedMessages.length} />

      {/* ── 输入区 ── */}
      <div className="chatInputArea">

        {/* 附件列表 */}
        <AttachedFilesList files={attachedFiles} onRemove={removeAttachedFile} />
        <SelectedResourceRefsList refs={selectedResourceRefs} onRemove={(refId) => setSelectedResourceRefs((prev) => prev.filter((r) => r.id !== refId))} />

        <div
          className={`chatComposerSurface${dragging ? ' dragging' : ''}`}
          onDragEnter={handleDragEnter}
          onDragLeave={handleDragLeave}
          onDragOver={handleDragOver}
          onDrop={(event) => void handleDrop(event, (file) => {
            setAttachedFiles((prev) => [...prev, file])
          })}
        >
          {dragging ? <div className="composerDropHint" aria-hidden="true">松开以上传文档</div> : null}
          <form className="chatInputForm" id="chat-form" onSubmit={handleSubmit}>
            <textarea
          onPaste={handleInputPaste}
            ref={inputRef}
            className="chatInput"
            disabled={generating}
            onChange={(event) => setInputValue(event.target.value)}
            onKeyDown={handleInputKeyDown}
            placeholder="你想完成什么工作？交给千智来处理"
            rows={2}
            value={inputValue}
          />
          </form>
          <div className="chatInputToolbar">
          <div className="chatToolbarLeft">
            <div className="chatToolbarMenuAnchor chatResourceMenuAnchor" onMouseDown={(event) => event.stopPropagation()}>
              <button
                type="button"
                className="chatToolbarBtn"
                title="添加资源"
                aria-expanded={showResourcePalette}
                onClick={() => setShowResourcePalette((value) => !value)}
              >
                <img src="/home-ui/add.png" alt="" />
              </button>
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
            <button
              type="button"
              className="chatToolbarBtn"
              title={uploading ? '上传中...' : '上传附件'}
              disabled={uploading || generating}
              onClick={() => fileInputRef.current?.click()}
            >
              {uploading ? <Loader2 size={17} className="spin" /> : <img src="/home-ui/attachment.png" alt="" />}
            </button>
          </div>
          <div className="chatToolbarRight">
            {generating ? (
              <button
                type="button"
                className="chatSendCircle"
                title="中止回答"
                onClick={onCancel}
              >
                <img src="/home-ui/chat-submit-ready.png" alt="" />
              </button>
            ) : (
              <button
                type="submit"
                className="chatSendCircle"
                disabled={!inputValue.trim()}
                form="chat-form"
                title="发送"
              >
                <img src="/home-ui/chat-submit-idle.png" alt="" />
              </button>
            )}
          </div>
        </div>
        </div>
        <div className="chatApprovalBar">
          <div className="agentApprovalMode" onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setApprovalMenuOpen(false)
          }}>
            <button
              type="button"
              className="agentApprovalTrigger"
              title="选择智能体执行工具时的审批规则"
              aria-expanded={approvalMenuOpen}
              onClick={() => {
                if (!generating) setApprovalMenuOpen((value) => !value)
              }}
              disabled={generating}
            >
              <img src="/home-ui/approval.png" alt="" />
              <span>审批 · {approvalModeLabel}</span>
              <ChevronDown className={approvalMenuOpen ? 'open' : ''} size={16} />
            </button>
            {approvalMenuOpen ? (
              <div className="agentApprovalDropdown">
                {approvalModeOptions.map((option) => (
                  <button
                    key={option.value}
                    type="button"
                    className={option.value === approvalMode ? 'active' : ''}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => {
                      onApprovalModeChange(option.value)
                      setApprovalMenuOpen(false)
                    }}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        </div>

        {/* 上传错误提示 */}
        {error && (
          <div className="uploadError">
            {error}
            <button type="button" onClick={clearError} className="uploadErrorClose">
              <X size={12} />
            </button>
          </div>
        )}

        {/* ── 建议操作 ── */}
        {!hasMessages && (
          <div className="chatSuggestions">
            <span className="chatSuggestionsLabel"><img src="/home-ui/recommendation.png" alt="" />智能优化推荐</span>
            <div className="chatSuggestionsGrid">
              {suggestedActions.map((action) => (
                <button
                  key={action.label}
                  className="chatSuggestionItem"
                  disabled={generating}
                  onClick={() => handleSuggestionClick(action.label)}
                  type="button"
                >
                  <img className="chatSuggestionIcon" src={action.icon} alt="" />
                  <span>{action.label}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
        </div>
        {activeCitations.length ? (
          <CitationDrawer
            citations={activeCitations}
            onClose={() => setCitationView({ ownerKey: conversationViewKey, citations: [] })}
          />
        ) : null}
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
