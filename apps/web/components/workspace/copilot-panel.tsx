'use client'

import { FormEvent } from 'react'
import { Activity, AlertTriangle, Mic, Plus, Send, Upload } from 'lucide-react'
import type { WorkflowDefinition } from '@/lib/workflows'

const workflowSuggestions = ['接入企业微信通知', '增加知识库检索节点', '改成工作日 9 点运行', '把结果写入客户表']

export function CopilotPanel({
  workflow,
  workflowPrompt,
  workflowError,
  isGeneratingWorkflow,
  onGenerateWorkflow,
  onWorkflowPromptChange
}: {
  workflow: WorkflowDefinition | null
  workflowPrompt: string
  workflowError: string
  isGeneratingWorkflow: boolean
  onGenerateWorkflow: (event?: FormEvent<HTMLFormElement>) => void
  onWorkflowPromptChange: (value: string) => void
}) {
  return (
    <div className="copilotContent">
      <div className="copilotTranscript">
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
        {workflowError ? (
          <div className="copilotError">
            <AlertTriangle size={16} />
            {workflowError}
          </div>
        ) : null}
        <div className="followUps">
          <span>常用追问</span>
          {workflowSuggestions.map((suggestion, index) => (
            <button key={suggestion} onClick={() => onWorkflowPromptChange(`${workflowPrompt}\n${suggestion}`)} type="button">
              <small>{index + 1}</small>
              {suggestion}
              <span>→</span>
            </button>
          ))}
        </div>
      </div>
      <form className="copilotComposer" onSubmit={onGenerateWorkflow}>
        <textarea onChange={(event) => onWorkflowPromptChange(event.target.value)} placeholder="给千智发送消息，描述你要自动化的业务流程" rows={3} value={workflowPrompt} />
        <div>
          <button type="button"><Plus size={17} /></button>
          <button type="button"><Upload size={17} /></button>
          <button type="button">/</button>
          <button type="button"><Mic size={17} /></button>
          <button className="sendButton" disabled={isGeneratingWorkflow} type="submit">
            {isGeneratingWorkflow ? <Activity className="spin" size={17} /> : <Send size={17} />}
          </button>
        </div>
      </form>
    </div>
  )
}
