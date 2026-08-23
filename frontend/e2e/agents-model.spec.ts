import { expect, test } from '@playwright/test'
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
} from '../features/agents/model/agents'

const builtin = { displayName: '工作流专家', description: '自动编排', category: '自动化', toolNames: ['workflow_run'] } as BuiltinSubAgent
const workspaceAgent = {
  id: 'agent-1', name: '测试助手', description: 'desc', category: '测试',
  draftSpec: { instructions: 'do it', toolNames: ['a', 'b'], workflowRefs: ['wf-1'], maxSteps: 5 },
} as WorkspaceAgent

test.describe('agents pure model', () => {
  test('creates fresh defaults and serializes comma values', () => {
    const first = createEmptyAgentDraft()
    const second = createEmptyAgentDraft()
    expect(first).toEqual({
      id: undefined, name: '', description: '', category: '通用', instructions: '', toolNames: '',
      workflowRefs: '', maxSteps: 8, executionStrategy: 'auto',
    })
    expect(first).not.toBe(second)
    expect(serializeAgentDraft({ ...first, id: 'draft-1', name: 'A', toolNames: ' one, ,two ', workflowRefs: 'wf-1, wf-2,' })).toEqual({
      id: 'draft-1', name: 'A', description: '', category: '通用', instructions: '', toolNames: ['one', 'two'],
      workflowRefs: ['wf-1', 'wf-2'], maxSteps: 8, executionStrategy: 'auto',
    })
  })

  test('maps editable and generated drafts without sharing array state', () => {
    expect(workspaceAgentToDraft(workspaceAgent)).toEqual({
      id: 'agent-1', name: '测试助手', description: 'desc', category: '测试', instructions: 'do it',
      toolNames: 'a, b', workflowRefs: 'wf-1', maxSteps: 5, executionStrategy: 'auto',
    })
    const generated = {
      name: '生成助手', description: 'generated', category: '办公', instructions: 'answer', toolNames: ['web'],
      workflowRefs: ['wf'], maxSteps: 9, executionStrategy: 'plan_and_execute' as const,
    }
    expect(generatedAgentToDraft(generated)).toEqual({
      id: undefined, name: '生成助手', description: 'generated', category: '办公', instructions: 'answer',
      toolNames: 'web', workflowRefs: 'wf', maxSteps: 9, executionStrategy: 'plan_and_execute',
    })
    expect(createGenerationDraft({ ...createEmptyAgentDraft(), toolNames: 'web, file', workflowRefs: 'wf' })).toMatchObject({ toolNames: ['web', 'file'], workflowRefs: ['wf'] })
  })

  test('reports generated field changes in the original label order', () => {
    const current = {
      name: 'A', description: 'same', category: 'old', instructions: 'same', toolNames: ['a'], workflowRefs: [],
      maxSteps: 8, executionStrategy: 'auto' as const,
    }
    const generated = { ...current, name: 'B', category: 'new', toolNames: ['a', 'b'], maxSteps: 10 }
    expect(getGeneratedChangeLabels(current, generated)).toEqual(['名称', '分类', '工具', '最大步数'])
    expect(appendGenerationRequirement(Array.from({ length: 10 }, (_, index) => String(index)), '  next  ')).toEqual(['1', '2', '3', '4', '5', '6', '7', '8', '9', 'next'])
  })

  test('normalizes and filters builtin and scenario search fields', () => {
    const keyword = normalizeAgentKeyword('  WORKFLOW_RUN ')
    expect(keyword).toBe('workflow_run')
    expect(filterBuiltinAgents([builtin], keyword)).toEqual([builtin])
    expect(filterBuiltinAgents([builtin], 'missing')).toEqual([])
    expect(filterScenarioCategories(scenarioCategories, normalizeAgentKeyword('课程设计')).map((item) => item.id)).toEqual(['education'])
    expect(filterScenarioCategories(scenarioCategories, '')).toBe(scenarioCategories)
  })

  test('keeps initial, approval and fallback run prompts', () => {
    const messages = [{ role: 'user' as const, content: 'previous' }, { role: 'assistant' as const, content: 'reply' }]
    expect(getAgentRunPrompt('  current  ', messages)).toBe('current')
    expect(getAgentRunPrompt('', messages, 'approval')).toBe('previous')
    expect(getAgentRunPrompt('', [], 'approval')).toBe('继续执行')
    expect(getAgentRunPrompt('', [])).toBeNull()
  })

  test('builds initial and approval resume request payloads', () => {
    expect(createAgentRunPayload('go', null)).toEqual({ prompt: 'go', conversationId: undefined, approvedToolCallKeys: [], resumeSnapshot: undefined })
    const result = { conversationId: 'conversation-1', resumeSnapshot: { cursor: 2 } } as never
    expect(createAgentRunPayload('resume', result, 'tool-1')).toEqual({
      prompt: 'resume', conversationId: 'conversation-1', approvedToolCallKeys: ['tool-1'], resumeSnapshot: { cursor: 2 },
    })
  })
})
