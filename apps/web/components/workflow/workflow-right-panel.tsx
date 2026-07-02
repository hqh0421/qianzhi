'use client'

import { Bug, Play } from 'lucide-react'
import { NodePanel } from './node-panel'
import { CopilotPanel } from '@/components/workspace/copilot-panel'
import type { WorkflowDefinition, WorkflowRun } from '@/lib/workflows'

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
  workflowRun,
  selectedStep,
  onRunSelectedNode,
  onRunWorkflow,
  onGenerateWorkflow,
  onCancelGeneration,
  onWorkflowPromptChange,
  onNewConversation,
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
  workflowRun: WorkflowRun | null
  selectedStep: WorkflowRun['steps'][number] | null
  onRunSelectedNode: (mode: 'run' | 'debug') => void
  onRunWorkflow: () => void
  onGenerateWorkflow: () => void
  onCancelGeneration: () => void
  onWorkflowPromptChange: (value: string) => void
  onNewConversation: () => void
  workflows?: WorkflowDefinition[]
}) {
  return (
    <aside className="copilotPane">
      <div className="copilotTopActions">
        <button disabled={!selectedNodeId || isRunningNode} onClick={() => onRunSelectedNode('debug')} type="button">
          <Bug size={15} />
          {isRunningNode ? '调试中' : '调试节点'}
        </button>
        <button disabled={!selectedNodeId || isRunningNode} onClick={() => onRunSelectedNode('run')} type="button">
          <Play size={15} />
          {isRunningNode ? '执行中' : '执行节点'}
        </button>
        <button className="runButton" disabled={!workflow || isRunningWorkflow} onClick={onRunWorkflow} type="button">
          <Play size={15} />
          {isRunningWorkflow ? '运行中' : '运行流程'}
        </button>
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
            onGenerateWorkflow={onGenerateWorkflow}
            onCancelGeneration={onCancelGeneration}
            onWorkflowPromptChange={onWorkflowPromptChange}
            onNewConversation={onNewConversation}
            workflows={workflows}
          />
        ) : (
          <NodePanel
            lastRun={workflowRun}
            lastStep={selectedStep}
          />
        )}
      </div>
    </aside>
  )
}
