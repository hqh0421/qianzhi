import type { AgentRunMessage, WorkspaceAgent, WorkspaceAgentRunResult } from '@/features/agents/model/agents'

type WorkspaceAgentRunnerProps = {
  agent: WorkspaceAgent | null
  loading: boolean
  messages: AgentRunMessage[]
  prompt: string
  result: WorkspaceAgentRunResult | null
  onApprove: (toolCallKey?: string) => void
  onClose: () => void
  onPromptChange: (value: string) => void
  onSubmit: () => void
}

export function WorkspaceAgentRunner({ agent, loading, messages, prompt, result, onApprove, onClose, onPromptChange, onSubmit }: WorkspaceAgentRunnerProps) {
  if (!agent) return null

  return (
    <div className="workspaceAgentRunner">
      <div className="workspaceAgentRunnerHeader">
        <div><strong>{agent.name}</strong><span>{agent.status === 'published' ? `固定运行发布修订 ${agent.revision}` : `草稿试运行 · 修订 ${agent.revision} · 不会发布`}</span></div>
        <button className="ghostButton" onClick={onClose} type="button">关闭</button>
      </div>
      <div className="workspaceAgentTranscript">
        {messages.length ? messages.map((message, index) => <div className={message.role} key={`${message.role}-${index}`}><b>{message.role === 'user' ? '你' : agent.name}</b><p>{message.content}</p></div>) : <p className="empty">发送消息，直接验证这个已发布智能体的提示词和工具配置。</p>}
      </div>
      {result?.status === 'approval_required' ? <div className="workspaceAgentApproval">
        <span>智能体请求执行需审批的工具。</span>
        {result.approvalRequests.map((request, index) => <button className="primaryButton" disabled={loading || !request.toolCallKey} key={request.toolCallKey || index} onClick={() => onApprove(request.toolCallKey)} type="button">批准并继续</button>)}
      </div> : null}
      <div className="workspaceAgentComposer">
        <textarea disabled={loading || result?.status === 'approval_required'} value={prompt} onChange={(event) => onPromptChange(event.target.value)} placeholder="输入测试消息……" />
        <button className="primaryButton" disabled={loading || !prompt.trim() || result?.status === 'approval_required'} onClick={onSubmit} type="button">{loading ? '运行中…' : '发送'}</button>
      </div>
    </div>
  )
}
