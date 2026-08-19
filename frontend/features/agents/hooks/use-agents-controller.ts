'use client'

import { useEffect, useMemo, useState } from 'react'
import { disableWorkspaceAgent, generateWorkspaceAgentDraft, listBuiltinSubAgents, listWorkspaceAgentBindings, listWorkspaceAgents, publishWorkspaceAgent, restoreWorkspaceAgentDraft, runWorkspaceAgent, saveWorkspaceAgentDraft, trialRunWorkspaceAgent, updateWorkspaceAgentBinding } from '@/features/agents/api/agents'
import {
  appendGenerationRequirement,
  createAgentRunPayload,
  createEmptyAgentDraft,
  createGenerationDraft,
  filterBuiltinAgents,
  filterScenarioCategories,
  generatedAgentToDraft,
  getAgentRunPrompt,
  getGeneratedChangeLabels,
  normalizeAgentKeyword,
  scenarioCategories,
  serializeAgentDraft,
  workspaceAgentToDraft,
  type BuiltinSubAgent,
  type WorkspaceAgent,
  type WorkspaceAgentBinding,
  type WorkspaceAgentRunResult,
} from '@/features/agents/model/agents'

export function useAgentsController() {
  const [search, setSearch] = useState('')
  const [builtinAgents, setBuiltinAgents] = useState<BuiltinSubAgent[]>([])
  const [builtinLoading, setBuiltinLoading] = useState(true)
  const [builtinError, setBuiltinError] = useState('')
  const [workspaceAgents, setWorkspaceAgents] = useState<WorkspaceAgent[]>([])
  const [bindings, setBindings] = useState<WorkspaceAgentBinding[]>([])
  const [workspaceError, setWorkspaceError] = useState('')
  const [showCreate, setShowCreate] = useState(false)
  const [saving, setSaving] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [generationRequirement, setGenerationRequirement] = useState('')
  const [generationHistory, setGenerationHistory] = useState<string[]>([])
  const [generatedChanges, setGeneratedChanges] = useState<string[]>([])
  const emptyDraft = createEmptyAgentDraft()
  const [draft, setDraft] = useState(emptyDraft)
  const [runningAgent, setRunningAgent] = useState<WorkspaceAgent | null>(null)
  const [runPrompt, setRunPrompt] = useState('')
  const [runResult, setRunResult] = useState<WorkspaceAgentRunResult | null>(null)
  const [runMessages, setRunMessages] = useState<Array<{ role: 'user' | 'assistant'; content: string }>>([])
  const [runLoading, setRunLoading] = useState(false)

  const refreshWorkspaceAgents = () => listWorkspaceAgents()
    .then(setWorkspaceAgents)
    .catch((error) => setWorkspaceError(error instanceof Error ? error.message : '用户智能体加载失败'))

  useEffect(() => {
    let cancelled = false
    listBuiltinSubAgents()
      .then((items) => {
        if (!cancelled) setBuiltinAgents(items)
      })
    void refreshWorkspaceAgents()
    void listWorkspaceAgentBindings().then(setBindings).catch(() => undefined)
      .catch((error) => {
        if (!cancelled) {
          setBuiltinError(error instanceof Error ? error.message : '系统智能体加载失败')
        }
      })
      .finally(() => {
        if (!cancelled) setBuiltinLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function createAgentDraft() {
    setSaving(true)
    setWorkspaceError('')
    try {
      const created = await saveWorkspaceAgentDraft(serializeAgentDraft(draft))
      setWorkspaceAgents((items) => [created, ...items.filter((item) => item.id !== created.id)])
      setDraft(emptyDraft)
      setShowCreate(false)
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '创建智能体失败')
    } finally {
      setSaving(false)
    }
  }

  async function generateAgentDraft() {
    setGenerating(true)
    setWorkspaceError('')
    try {
      const currentDraft = createGenerationDraft(draft)
      const generated = await generateWorkspaceAgentDraft(generationRequirement, {
        currentDraft: generationHistory.length ? currentDraft : undefined,
        requirementHistory: generationHistory,
      })
      setGeneratedChanges(getGeneratedChangeLabels(currentDraft, generated))
      setGenerationHistory((items) => appendGenerationRequirement(items, generationRequirement))
      setGenerationRequirement('')
      setDraft(generatedAgentToDraft(generated))
      setShowCreate(true)
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '生成智能体草稿失败')
    } finally {
      setGenerating(false)
    }
  }

  function editAgent(agent: WorkspaceAgent) {
    setDraft(workspaceAgentToDraft(agent))
    setShowCreate(true)
  }

  async function transitionAgent(agent: WorkspaceAgent, action: 'publish' | 'disable' | 'restore') {
    try {
      const updated = action === 'publish'
        ? await publishWorkspaceAgent(agent.id)
        : action === 'disable'
          ? await disableWorkspaceAgent(agent.id)
          : await restoreWorkspaceAgentDraft(agent.id)
      setWorkspaceAgents((items) => items.map((item) => item.id === updated.id ? updated : item))
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '更新智能体状态失败')
    }
  }

  async function toggleBinding(agent: WorkspaceAgent) {
    const current = bindings.find((item) => item.agentId === agent.id)
    try {
      const updated = await updateWorkspaceAgentBinding(agent.id, !current?.enabled)
      setBindings((items) => [updated, ...items.filter((item) => item.agentId !== updated.agentId)])
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '更新超级智能体绑定失败')
    }
  }

  async function submitAgentRun(approvalKey?: string) {
    const prompt = getAgentRunPrompt(runPrompt, runMessages, approvalKey)
    if (!runningAgent || !prompt) return
    if (!approvalKey) {
      setRunMessages((items) => [...items, { role: 'user', content: prompt }])
      setRunPrompt('')
    }
    setRunLoading(true)
    setWorkspaceError('')
    try {
      const execute = runningAgent.status === 'published' ? runWorkspaceAgent : trialRunWorkspaceAgent
      const result = await execute(runningAgent.id, createAgentRunPayload(prompt, runResult, approvalKey))
      setRunResult(result)
      if (result.status !== 'approval_required') {
        setRunMessages((items) => [...items, { role: 'assistant', content: result.content || result.errors.join('\n') }])
      }
    } catch (error) {
      setWorkspaceError(error instanceof Error ? error.message : '智能体运行失败')
    } finally {
      setRunLoading(false)
    }
  }

  const keyword = normalizeAgentKeyword(search)
  const filteredBuiltinAgents = useMemo(() => {
    return filterBuiltinAgents(builtinAgents, keyword)
  }, [builtinAgents, keyword])

  const filteredScenarioCategories = useMemo(() => {
    return filterScenarioCategories(scenarioCategories, keyword)
  }, [keyword])

  return {
    bindings,
    builtinAgents,
    builtinError,
    builtinLoading,
    createAgentDraft,
    draft,
    editAgent,
    emptyDraft,
    filteredBuiltinAgents,
    filteredScenarioCategories,
    generatedChanges,
    generating,
    generationHistory,
    generationRequirement,
    generateAgentDraft,
    runningAgent,
    runLoading,
    runMessages,
    runPrompt,
    runResult,
    saving,
    search,
    setDraft,
    setGeneratedChanges,
    setGenerationHistory,
    setGenerationRequirement,
    setRunningAgent,
    setRunMessages,
    setRunPrompt,
    setRunResult,
    setSearch,
    setShowCreate,
    showCreate,
    submitAgentRun,
    toggleBinding,
    transitionAgent,
    workspaceAgents,
    workspaceError,
  }
}
