import { useCallback } from 'react'
import type { AgentApprovalResolution } from '@/features/conversations/model/agent-approval'
import type { UploadedFile } from '@/hooks/use-file-upload'
import type { AgentResourceRef, AgentSurface } from '@/hooks/use-agent-chat'

type SendConversation = (
  prompt: string,
  attachments?: UploadedFile[],
  resourceRefs?: AgentResourceRef[],
  surface?: AgentSurface,
  approval?: AgentApprovalResolution,
) => void | Promise<void>

export function useConversationApprovalResolutionController({ onSend }: { onSend: SendConversation }) {
  const approve = useCallback((approvalId: string, keys: string[]) => onSend(
    '继续执行已批准操作',
    undefined,
    undefined,
    'workspace_agent',
    { approvalId, decision: 'approve', approvedToolCallKeys: keys },
  ), [onSend])

  const reject = useCallback((approvalId: string, feedback: string) => {
    const advice = feedback.trim()
    if (!advice) return
    return onSend(
      `不批准该操作。执行建议：${advice}`,
      undefined,
      undefined,
      'workspace_agent',
      { approvalId, decision: 'reject', feedback: advice },
    )
  }, [onSend])

  return { approve, reject }
}
