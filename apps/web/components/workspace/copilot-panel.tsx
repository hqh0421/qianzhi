'use client'

import { FormEvent, useEffect, useMemo, useRef } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowUp,
  Bot,
  Brain,
  Check,
  Cpu,
  Dot,
  FileJson,
  Link2,
  Loader2,
  Mic,
  Paperclip,
  Plus,
  Slash,
  Sparkles,
  Wrench,
  Workflow,
} from 'lucide-react'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff } from '@/lib/workflows'
import { useConversationStore, type GenerationActivity, type GenerationStep, type Message } from '@/stores/conversation'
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

function ActivityFeed({ activities }: { activities: GenerationActivity[] }) {
  if (!activities.length) return null
  const visibleActivities = activities.filter((activity, index) => {
    if (activity.kind !== 'heartbeat' && activity.title !== '持续处理中') return true
    return !activities.slice(index + 1).some((item) => (
      (item.kind === 'heartbeat' || item.title === '持续处理中') &&
      (item.stepId || '') === (activity.stepId || '')
    ))
  })
  return (
    <div className="thinkingActivityList">
      {visibleActivities.slice(-6).map((activity) => {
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

function LiveGenerationMessage({
  steps,
  activities,
}: {
  steps: GenerationStep[]
  activities: GenerationActivity[]
}) {
  const runningStep = steps.find((step) => step.status === 'running')
  const latestActivity = activities[activities.length - 1]
  const currentLabel = latestActivity?.title || runningStep?.label || 'Thinking'
  const currentDetail = latestActivity?.detail || runningStep?.detail || runningStep?.description || '正在启动 Agent...'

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
              <Loader2 className="spin" size={13} />
            </div>
            <div className="thinkingDetail">
              <strong>{currentLabel}</strong>
              <span>{currentDetail}</span>
            </div>
          </div>
        </div>

        <div className="thinkingSteps">
          {steps.length > 0 ? steps.map((step) => {
            const StepIcon = STEP_ICONS[step.stepId] || Sparkles
            const isRunning = step.status === 'running'
            const isCompleted = step.status === 'completed'
            const isError = step.status === 'error'
            return (
              <div key={step.stepId} className={`thinkingStep ${step.status}`}>
                <span className="thinkingStepIcon">
                  {isRunning ? <Loader2 size={12} className="spin" /> : isCompleted ? <Check size={12} /> : isError ? <AlertTriangle size={12} /> : <StepIcon size={12} />}
                </span>
                <span>{step.label}</span>
              </div>
            )
          }) : (
            <div className="thinkingStep running">
              <span className="thinkingStepIcon"><Loader2 size={12} className="spin" /></span>
              <span>启动 Agent</span>
            </div>
          )}
        </div>

        <ActivityFeed activities={activities} />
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
  const generationActivities = useConversationStore((s) => s.generationActivities)
  const transcriptRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
    }
  }, [messages, isGeneratingWorkflow, generationSteps, generationActivities])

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

        {generating && <LiveGenerationMessage steps={generationSteps} activities={generationActivities} />}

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
