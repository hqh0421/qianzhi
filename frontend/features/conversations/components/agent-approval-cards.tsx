import { Check, Loader2, ShieldCheck, X } from 'lucide-react'
import { toolLabel } from '@/components/workspace/chat-shared'
import { useAgentApprovalController } from '@/features/conversations/hooks/use-agent-approval-controller'
import type { AgentApprovalRequest } from '@/features/conversations/model/agent-approval'

export function AgentApprovalCards({
  requests,
  onApprove,
  onReject,
}: {
  requests: AgentApprovalRequest[]
  onApprove?: (approvalId: string, keys: string[]) => void | Promise<void>
  onReject?: (approvalId: string, feedback: string) => void | Promise<void>
}) {
  const c = useAgentApprovalController({ onApprove, onReject })
  if (!requests.length) return null

  return (
    <>
      <div className="agentApprovalCards">
        {requests.map((request) => (
          <div className="agentApprovalCard" key={request.approvalKey}>
            <span className="agentApprovalCardIcon" aria-hidden="true"><ShieldCheck size={17} /></span>
            <div className="agentApprovalCardBody">
              <span className="agentApprovalCardEyebrow">需要你的确认</span>
              <b>{toolLabel(request.tool)}</b>
              <p>{request.subagentName ? `${request.subagentName} 子智能体` : '智能体'}准备执行此操作，请批准，或拒绝并给出调整建议。</p>
              <div>
                <button
                  type="button"
                  onClick={() => c.openRejectDialog(request)}
                  disabled={!onReject || c.submittingApprovalId === request.approvalId}
                >
                  <X size={14} />不批准并给出建议
                </button>{' '}
                <button
                  type="button"
                  onClick={() => void c.approve(request)}
                  disabled={!onApprove || c.submittingApprovalId === request.approvalId}
                >
                  {c.submittingApprovalId === request.approvalId
                    ? <><Loader2 size={14} className="spin" />正在继续</>
                    : <><Check size={14} />批准并继续</>}
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>

      {c.rejectingRequest ? (
        <div className="workflowRunDialogBackdrop" role="presentation" onMouseDown={() => !c.submittingApprovalId && c.closeRejectDialog()}>
          <section className="workflowRunDialog" role="dialog" aria-modal="true" aria-labelledby="agent-approval-reject-title" onMouseDown={(event) => event.stopPropagation()}>
            <header className="workflowRunDialogHeader">
              <div>
                <span>人工审核</span>
                <h2 id="agent-approval-reject-title">不批准并给出执行建议</h2>
                <p>{toolLabel(c.rejectingRequest.tool)}不会执行，Agent 将根据建议重新规划。</p>
              </div>
              <button type="button" title="关闭" aria-label="关闭" disabled={Boolean(c.submittingApprovalId)} onClick={c.closeRejectDialog}><X size={18} /></button>
            </header>
            <div className="workflowRunDialogBody">
              <div className="workflowRunField">
                <label htmlFor="agent-approval-feedback">执行建议</label>
                <textarea
                  id="agent-approval-feedback"
                  autoFocus
                  maxLength={2000}
                  placeholder="请说明需要调整的执行方式、范围或约束"
                  rows={5}
                  value={c.rejectionFeedback}
                  onChange={(event) => c.setRejectionFeedback(event.target.value)}
                />
              </div>
            </div>
            <footer className="workflowRunDialogFooter">
              <span>原待审批操作将被拒绝，不会执行。</span>
              <div>
                <button type="button" className="secondary" disabled={Boolean(c.submittingApprovalId)} onClick={c.closeRejectDialog}>取消</button>
                <button type="button" className="primary" disabled={!c.rejectionFeedback.trim() || Boolean(c.submittingApprovalId)} onClick={() => void c.reject()}>
                  {c.submittingApprovalId ? <><Loader2 size={14} className="spin" />正在调整</> : '提交建议并重新规划'}
                </button>
              </div>
            </footer>
          </section>
        </div>
      ) : null}
    </>
  )
}
