'use client'

import {
  Bot,
  Plus,
} from 'lucide-react'
import { AgentDraftForm } from '@/features/agents/components/agent-draft-form'
import { AgentsHeaderBuiltinSection } from '@/features/agents/components/agents-header-builtin-section'
import { AgentsScenarioSection } from '@/features/agents/components/agents-scenario-section'
import { OptimizationPanel } from '@/features/agents/components/optimization-panel'
import { WorkspaceAgentGrid } from '@/features/agents/components/workspace-agent-grid'
import { WorkspaceAgentRunner } from '@/features/agents/components/workspace-agent-runner'
import { useAgentsController } from '@/features/agents/hooks/use-agents-controller'
import './page.css'

export default function AgentsPage() {
  const {
    bindings, builtinAgents, builtinError, builtinLoading, createAgentDraft, draft, editAgent, emptyDraft,
    filteredBuiltinAgents, filteredScenarioCategories, generatedChanges, generating, generationHistory,
    generationRequirement, generateAgentDraft, runningAgent, runLoading, runMessages, runPrompt, runResult,
    saving, search, setDraft, setGeneratedChanges, setGenerationHistory, setGenerationRequirement,
    setRunningAgent, setRunMessages, setRunPrompt, setRunResult, setSearch, setShowCreate, showCreate,
    submitAgentRun, toggleBinding, transitionAgent, workspaceAgents, workspaceError,
  } = useAgentsController()

  return (
    <main className="agentsPage">
      <div className="agentsShell">
        <AgentsHeaderBuiltinSection
          builtinAgents={builtinAgents}
          builtinError={builtinError}
          builtinLoading={builtinLoading}
          filteredBuiltinAgents={filteredBuiltinAgents}
          onSearchChange={setSearch}
          search={search}
        />

        <OptimizationPanel />

        <section className="builtinAgentsSection" aria-labelledby="workspace-agents-title">
          <div className="agentsSectionHeading">
            <div>
              <span className="agentsSectionEyebrow"><Bot size={13} /> 工作区资产</span>
              <h2 id="workspace-agents-title">用户智能体</h2>
              <p>创建版本化草稿，经确认发布后再进入可运行和委派链路。</p>
            </div>
            <button className="agentPrimaryButton" onClick={() => setShowCreate((value) => !value)} type="button"><Plus size={14} /> 新建智能体</button>
          </div>

          <AgentDraftForm
            draft={draft}
            generatedChanges={generatedChanges}
            generating={generating}
            generationHistory={generationHistory}
            generationRequirement={generationRequirement}
            onCancel={() => { setShowCreate(false); setDraft(emptyDraft) }}
            onDraftChange={setDraft}
            onEndIteration={() => { setGenerationHistory([]); setGeneratedChanges([]) }}
            onGenerate={() => void generateAgentDraft()}
            onGenerationRequirementChange={setGenerationRequirement}
            onSave={() => void createAgentDraft()}
            saving={saving}
            show={showCreate}
          />

          <WorkspaceAgentGrid
            agents={workspaceAgents}
            bindings={bindings}
            error={workspaceError}
            onEdit={editAgent}
            onOpenRun={(agent) => { setRunningAgent(agent); setRunResult(null); setRunMessages([]); setRunPrompt('') }}
            onToggleBinding={(agent) => void toggleBinding(agent)}
            onTransition={(agent, action) => void transitionAgent(agent, action)}
          />

          <WorkspaceAgentRunner
            agent={runningAgent}
            loading={runLoading}
            messages={runMessages}
            onApprove={(toolCallKey) => void submitAgentRun(toolCallKey)}
            onClose={() => setRunningAgent(null)}
            onPromptChange={setRunPrompt}
            onSubmit={() => void submitAgentRun()}
            prompt={runPrompt}
            result={runResult}
          />
        </section>

        <AgentsScenarioSection categories={filteredScenarioCategories} />
      </div>
    </main>
  )
}
