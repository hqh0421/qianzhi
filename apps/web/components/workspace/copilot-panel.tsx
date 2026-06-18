'use client'

/**
 * Copilot 助手面板（参考 Sim copilot-panel + Dify conversation UX）。
 * 支持多轮对话、消息历史、新对话、追问。
 */

import { FormEvent, useEffect, useRef } from 'react'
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
import type { WorkflowDefinition } from '@/lib/workflows'
import { useConversationStore, type Message } from '@/stores/conversation'
import { MarkdownRenderer } from '@/components/ui/markdown'

const workflowSuggestions = ['接入企业微信通知', '增加知识库检索节点', '改成工作日 9 点运行', '把结果写入客户表']

const GENERATION_STEPS = [
  { icon: Sparkles, label: '分析需求', desc: '理解你的业务场景...' },
  { icon: Cpu, label: '规划节点', desc: '选择最佳节点组合...' },
  { icon: Workflow, label: '编排流程', desc: '生成工作流结构...' },
  { icon: Link2, label: '连接节点', desc: '配置执行路径...' },
  { icon: FileJson, label: '优化配置', desc: '校验参数与输出...' },
]

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === 'user'
  const addedNodes = message.workflowDiff?.addedNodes || []
  const toolCalls = message.toolCalls || []
  return (
    <div className={`messageBubble ${isUser ? 'messageUser' : 'messageAssistant'}`}>
      {isUser ? (
        <div className="messageUserBubble">{message.content}</div>
      ) : (
        <div className="messageAssistantText">
          <MarkdownRenderer content={message.content} />
          {toolCalls.length > 0 || addedNodes.length > 0 ? (
            <div className="copilotChangeSummary">
              {toolCalls.length > 0 ? (
                <div className="copilotChangeLine">
                  <Check size={13} />
                  调用 {toolCalls.length} 个工作流工具
                </div>
              ) : null}
              {addedNodes.length > 0 ? (
                <div className="copilotChangeLine">
                  <Workflow size={13} />
                  新增 {addedNodes.length} 个节点：{addedNodes.map((node) => node.title).join('、')}
                </div>
              ) : null}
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
  const transcriptRef = useRef<HTMLDivElement>(null)

  // 自动滚动到底部
  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
    }
  }, [messages, isGeneratingWorkflow])

  const generating = isGeneratingWorkflow
  const hasMessages = messages.length > 0
  const modeLabel = workflow ? '修改当前工作流' : '生成新工作流'

  return (
    <div className={`copilotContent ${generating ? 'copilotGenerating' : ''}`}>
      <div className="copilotTranscript" ref={transcriptRef}>
        {/* ── 欢迎页（无消息时）── */}
        {!hasMessages && !generating && (
          <>
            <h2>{workflow?.name || '千智工作流助手'}</h2>
            {workflow ? (
              <>
                <p>{workflow.description}</p>
                <p>
                  我已经把你的需求拆成 {workflow.nodes.length} 个可执行节点，并连接成一条初版流程。你可以继续让我增加企业微信、知识库、审批、邮件或数据表节点。
                </p>
              </>
            ) : (
              <p>告诉我你想自动化的业务流程，我会生成工作流节点、连接关系和可运行的初始配置。</p>
            )}
          </>
        )}

        {/* ── 消息历史 ── */}
        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}

        {/* ── 生成中动画 ── */}
        {generating && (
          <div className="generationContainer">
            <div className="generationHeader">
              <div className="generationAvatar">
                <Sparkles size={18} />
              </div>
              <div>
                <div className="generationTitle">千智正在为你生成工作流</div>
                <div className="generationSubtitle">预计需要 10-30 秒</div>
              </div>
            </div>

            <div className="generationSteps">
              {GENERATION_STEPS.map((step, index) => {
                const StepIcon = step.icon
                return (
                  <div key={index} className="generationStep active">
                    <div className="stepIcon">
                      {index === 0 ? <Loader2 size={14} className="spin" /> : <StepIcon size={14} />}
                    </div>
                    <div className="stepContent">
                      <span className="stepLabel">{step.label}</span>
                    </div>
                  </div>
                )
              })}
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

        {/* ── 常用追问（无消息时显示）── */}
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
            <button type="button" disabled={generating} onClick={onNewConversation} title="新对话"><Plus size={17} /></button>
            <button type="button" disabled={generating} title="附件"><Paperclip size={17} /></button>
            <button type="button" disabled={generating} title="斜杠命令"><Slash size={17} /></button>
          </div>
          <div className="chatToolbarRight">
            <button type="button" disabled={generating} title="语音"><Mic size={17} /></button>
            <button className="chatSendCircle" disabled={generating} type="submit" title="发送">
              {generating ? <Activity className="spin" size={18} /> : <ArrowUp size={18} strokeWidth={2.5} />}
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
