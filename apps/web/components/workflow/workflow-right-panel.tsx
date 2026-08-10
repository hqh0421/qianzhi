'use client'

import { Bug, Play, Square } from 'lucide-react'
import { NodePanel } from './node-panel'
import { CopilotPanel } from '@/components/workspace/copilot-panel'
import type { WorkflowCopilotToolCall, WorkflowDefinition, WorkflowDiff, WorkflowRun } from '@/lib/workflows'

type PendingWorkflowPreview = {
  previewId: string
  prompt: string
  conversationId?: string
  workflow: WorkflowDefinition
  workflowDiff?: WorkflowDiff
  toolCalls?: WorkflowCopilotToolCall[]
  content: string
}

export function WorkflowRightPanel({
  rightTab,
  setRightTab,
  selectedNodeId,
  isRunningNode,
  isRunningWorkflow,
  workflow,
  workflowPrompt,
  workflowError,
  isGeneratingWorkflow,
  pendingWorkflowPreview,
  isApplyingWorkflowPreview,
  manualReviewRequired,
  workflowRun,
  selectedStep,
  onRunSelectedNode,
  onRunWorkflow,
  onStopWorkflow,
  onGenerateWorkflow,
  onConfirmWorkflowPreview,
  onCancelWorkflowPreview,
  onManualReviewRequiredChange,
  onCancelGeneration,
  onWorkflowPromptChange,
  onNewConversation,
  onResolveWorkflowApproval,
  workflows = [],
}: {
  rightTab: 'copilot' | 'config'
  setRightTab: (tab: 'copilot' | 'config') => void
  selectedNodeId: string | null
  isRunningNode: boolean
  isRunningWorkflow: boolean
  workflow: WorkflowDefinition | null
  workflowPrompt: string
  workflowError: string | null
  isGeneratingWorkflow: boolean
  pendingWorkflowPreview?: PendingWorkflowPreview | null
  isApplyingWorkflowPreview?: boolean
  manualReviewRequired?: boolean
  workflowRun: WorkflowRun | null
  selectedStep: WorkflowRun['steps'][number] | null
  onRunSelectedNode: (mode: 'run' | 'debug') => void
  onRunWorkflow: () => void
  onStopWorkflow: () => void
  onGenerateWorkflow: () => void
  onConfirmWorkflowPreview: () => void
  onCancelWorkflowPreview: () => void
  onManualReviewRequiredChange?: (required: boolean) => void
  onCancelGeneration: () => void
  onWorkflowPromptChange: (value: string) => void
  onNewConversation: () => void
  onResolveWorkflowApproval?: (decision: 'approve' | 'reject') => Promise<void>
  workflows?: WorkflowDefinition[]
}) {
  return (
    <aside className="copilotPane">
      <div className="copilotTopActions">
        <button className="nodeRunTopAction" disabled={!selectedNodeId || isRunningNode} onClick={() => onRunSelectedNode('debug')} type="button">
          <Bug size={15} />
          {isRunningNode ? '调试中' : '调试节点'}
        </button>
        <button className="nodeRunTopAction" disabled={!selectedNodeId || isRunningNode} onClick={() => onRunSelectedNode('run')} type="button">
          <Play size={15} />
          {isRunningNode ? '执行中' : '执行节点'}
        </button>
        {isRunningWorkflow ? (
          <button className="runButton" onClick={onStopWorkflow} type="button">
            <Square size={14} fill="currentColor" />
            停止运行
          </button>
        ) : (
          <button className="runButton" disabled={!workflow} onClick={onRunWorkflow} type="button">
            <Play size={15} />
            运行流程
          </button>
        )}
      </div>
      <div className="rightPanelHeader">
        <button className={rightTab === 'copilot' ? 'active' : ''} onClick={() => setRightTab('copilot')} type="button">助手</button>
        <button className={rightTab === 'config' ? 'active' : ''} onClick={() => setRightTab('config')} type="button">配置</button>
      </div>
      <div className="rightPanelBody">
        {rightTab === 'copilot' ? (
          <CopilotPanel
            workflow={workflow}
            workflowPrompt={workflowPrompt}
            workflowError={workflowError ?? ''}
            isGeneratingWorkflow={isGeneratingWorkflow}
            pendingWorkflowPreview={pendingWorkflowPreview}
            isApplyingWorkflowPreview={isApplyingWorkflowPreview}
            manualReviewRequired={manualReviewRequired}
            onGenerateWorkflow={onGenerateWorkflow}
            onConfirmWorkflowPreview={onConfirmWorkflowPreview}
            onCancelWorkflowPreview={onCancelWorkflowPreview}
            onManualReviewRequiredChange={onManualReviewRequiredChange}
            onCancelGeneration={onCancelGeneration}
            onWorkflowPromptChange={onWorkflowPromptChange}
            onNewConversation={onNewConversation}
            workflows={workflows}
          />
        ) : (
          <NodePanel
            lastRun={workflowRun}
            lastStep={selectedStep}
            isRunningNode={isRunningNode}
            onRunSelectedNode={onRunSelectedNode}
            onResolveWorkflowApproval={onResolveWorkflowApproval}
          />
        )}
      </div>
    </aside>
  )
}
