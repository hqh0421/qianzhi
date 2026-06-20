'use client'

import { FormEvent, useEffect, useMemo, useRef } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowUp,
  Check,
  Cpu,
  FileJson,
  Link2,
  Loader2,
  Mic,
  Paperclip,
  Plus,
  Slash,
  Sparkles,
  Workflow,
} from 'lucide-react'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff } from '@/lib/workflows'
import { useConversationStore, type Message } from '@/stores/conversation'
import { MarkdownRenderer } from '@/components/ui/markdown'

const workflowSuggestions = [
  '接入企业微信通知',
  '增加知识库检索节点',
  '改成工作日 9 点运行',
  '把结果写入客户表',
]

const STEP_ICONS: Record<string, typeof Sparkles> = {
  analyzing: Sparkles,
  planning: Cpu,
  building: Workflow,
  configuring: Link2,
  validating: FileJson,
}

const TOOL_LABELS: Record<string, string> = {
  get_workflow: '读取工作流',
  list_nodes: '查看当前节点',
  search_nodes: '查找相关节点',
  add_node: '新增节点',
  insert_node_before_end: '插入节点',
  update_node_config: '更新节点配置',
  rename_node: '重命名节点',
  connect_nodes: '连接节点',
  disconnect_nodes: '断开连线',
  delete_node: '删除节点',
  duplicate_node: '复制节点',
  move_node: '移动节点',
  batch_update_config: '批量更新配置',
  validate_workflow: '校验工作流',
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

export function CopilotPanel({
  workflow,
  workflowPrompt,
  workflowError,
  isGeneratingWorkflow,
  onGenerateWorkflow,
  onWorkflowPromptChange,
  onNewConversation,
}: {
  workflow: WorkflowDefinition | null
  workflowPrompt: string
  workflowError: string
  isGeneratingWorkflow: boolean
  onGenerateWorkflow: (event?: FormEvent<HTMLFormElement>) => void
  onWorkflowPromptChange: (value: string) => void
  onNewConversation: () => void
}) {
  const messages = useConversationStore((s) => s.messages)
  const generationSteps = useConversationStore((s) => s.generationSteps)
  const transcriptRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
    }
  }, [messages, isGeneratingWorkflow, generationSteps])

  const generating = isGeneratingWorkflow
  const hasMessages = messages.length > 0
  const modeLabel = workflow ? '修改当前工作流' : '生成新工作流'
  const emptyDescription = useMemo(() => {
    if (!workflow) return '告诉我你想自动化的业务流程，我会生成可编辑、可运行的工作流。'
    return workflow.description || '当前工作流已加载，你可以继续让我增加节点、调整条件、修改通知方式或优化配置。'
  }, [workflow])

  return (
    <div className={`copilotContent ${generating ? 'copilotGenerating' : ''}`}>
      <div className="copilotTranscript" ref={transcriptRef}>
        {!hasMessages && !generating && (
          <>
            <h2>{workflow?.name || '千智工作流助手'}</h2>
            <p>{emptyDescription}</p>
            {workflow ? (
              <p>我会先查看当前节点，再通过小步工具完成修改，并把变更同步到画布。</p>
            ) : null}
          </>
        )}

        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}

        {generating && (
          <div className="generationContainer">
            <div className="generationHeader">
              <div className="generationAvatar">
                <Sparkles size={18} />
              </div>
              <div>
                <div className="generationTitle">千智正在处理工作流</div>
                <div className="generationSubtitle">正在分析需求、查找节点并执行修改</div>
              </div>
            </div>

            <div className="generationSteps">
              {generationSteps.length > 0 ? generationSteps.map((step) => {
                const StepIcon = STEP_ICONS[step.stepId] || Sparkles
                const isRunning = step.status === 'running'
                const isCompleted = step.status === 'completed'
                const isError = step.status === 'error'
                return (
                  <div key={step.stepId} className={`generationStep ${isCompleted ? 'completed' : ''} ${isError ? 'error' : ''}`}>
                    <div className="stepIcon">
                      {isRunning ? <Loader2 size={14} className="spin" /> : isCompleted ? <Check size={14} /> : isError ? <AlertTriangle size={14} /> : <StepIcon size={14} />}
                    </div>
                    <div className="stepContent">
                      <span className="stepLabel">{step.label}</span>
                      <span className="stepDesc">{step.error || step.detail || step.description}</span>
                    </div>
                  </div>
                )
              }) : (
                <div className="generationStep active">
                  <div className="stepIcon"><Loader2 size={14} className="spin" /></div>
                  <div className="stepContent">
                    <span className="stepLabel">准备中</span>
                    <span className="stepDesc">正在启动 Agent...</span>
                  </div>
                </div>
              )}
            </div>

            <div className="generationSkeleton">
              <div className="skeletonNode sn1" />
              <div className="skeletonEdge se1" />
              <div className="skeletonNode sn2" />
              <div className="skeletonEdge se2" />
              <div className="skeletonNode sn3" />
            </div>
          </div>
        )}

        {workflowError ? (
          <div className="copilotError">
            <AlertTriangle size={16} />
            {workflowError}
          </div>
        ) : null}

        {!hasMessages && !generating && (
          <div className="followUps">
            <span>常用追问</span>
            {workflowSuggestions.map((suggestion, index) => (
              <button key={suggestion} onClick={() => onWorkflowPromptChange(suggestion)} type="button">
                <small>{index + 1}</small>
                {suggestion}
                <span>&rarr;</span>
              </button>
            ))}
          </div>
        )}
      </div>

      <form className={`copilotComposer ${generating ? 'composerDisabled' : ''}`} onSubmit={onGenerateWorkflow}>
        <textarea
          onChange={(event) => onWorkflowPromptChange(event.target.value)}
          placeholder={generating ? '正在处理工作流...' : `${modeLabel}：输入你希望 Copilot 完成的调整`}
          rows={3}
          value={workflowPrompt}
          disabled={generating}
        />
        <div className="copilotToolbar">
          <div className="chatToolbarLeft">
            <button type="button" disabled={generating} onClick={onNewConversation} title="新对话">
              <Plus size={17} />
            </button>
            <button type="button" disabled={generating} title="附件">
              <Paperclip size={17} />
            </button>
            <button type="button" disabled={generating} title="快捷命令">
              <Slash size={17} />
            </button>
          </div>
          <div className="chatToolbarRight">
            <button type="button" disabled={generating} title="语音">
              <Mic size={17} />
            </button>
            <button className="chatSendCircle" disabled={generating} type="submit" title="发送">
              {generating ? <Activity className="spin" size={18} /> : <ArrowUp size={18} strokeWidth={2.5} />}
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
