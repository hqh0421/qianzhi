import { useCallback, useState } from 'react'
import type { AgentApprovalRequest } from '@/features/conversations/model/agent-approval'

export function useAgentApprovalController({
  onApprove,
  onReject,
}: {
  onApprove?: (approvalId: string, keys: string[]) => void | Promise<void>
  onReject?: (approvalId: string, feedback: string) => void | Promise<void>
}) {
  const [submittingApprovalId, setSubmittingApprovalId] = useState<string | null>(null)
  const [rejectingRequest, setRejectingRequest] = useState<AgentApprovalRequest | null>(null)
  const [rejectionFeedback, setRejectionFeedback] = useState('')

  const closeRejectDialog = useCallback(() => {
    setRejectingRequest(null)
    setRejectionFeedback('')
  }, [])

  const openRejectDialog = useCallback((request: AgentApprovalRequest) => {
    setRejectingRequest(request)
    setRejectionFeedback('')
  }, [])

  const approve = useCallback(async (request: AgentApprovalRequest) => {
    if (!onApprove) return
    setSubmittingApprovalId(request.approvalId)
    try {
      await onApprove(request.approvalId, request.approvalKeys || [request.approvalKey])
    } finally {
      setSubmittingApprovalId(null)
    }
  }, [onApprove])

  const reject = useCallback(async () => {
    const feedback = rejectionFeedback.trim()
    if (!onReject || !rejectingRequest || !feedback) return
    setSubmittingApprovalId(rejectingRequest.approvalId)
    try {
      await onReject(rejectingRequest.approvalId, feedback)
      closeRejectDialog()
    } finally {
      setSubmittingApprovalId(null)
    }
  }, [closeRejectDialog, onReject, rejectingRequest, rejectionFeedback])

  return {
    submittingApprovalId,
    rejectingRequest,
    rejectionFeedback,
    setRejectionFeedback,
    closeRejectDialog,
    openRejectDialog,
    approve,
    reject,
  }
}
