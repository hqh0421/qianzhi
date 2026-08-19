import { expect, test } from '@playwright/test'
import { agentPaths, createAgentGenerationPayload } from '@/features/agents/api/agents'

test.describe('agents API contracts', () => {
  test('keeps collection and generation paths unchanged', () => {
    expect(agentPaths.builtin).toBe('/agents/registry/builtin-subagents')
    expect(agentPaths.workspace).toBe('/agents/registry/workspace-agents')
    expect(agentPaths.generate).toBe('/agents/registry/workspace-agents/generate')
    expect(agentPaths.bindings).toBe('/agents/registry/workspace-agent-bindings')
  })

  test('encodes agent ids for lifecycle and binding paths', () => {
    expect(agentPaths.publish('agent/id')).toBe('/agents/registry/workspace-agents/agent%2Fid/publish')
    expect(agentPaths.disable('agent/id')).toBe('/agents/registry/workspace-agents/agent%2Fid/disable')
    expect(agentPaths.restore('agent/id')).toBe('/agents/registry/workspace-agents/agent%2Fid/restore')
    expect(agentPaths.binding('agent/id')).toBe('/agents/registry/workspace-agents/agent%2Fid/binding')
  })

  test('keeps published and trial run paths distinct', () => {
    expect(agentPaths.run('agent 1')).toBe('/agents/registry/workspace-agents/agent%201/run')
    expect(agentPaths.trialRun('agent 1')).toBe('/agents/registry/workspace-agents/agent%201/trial-run')
  })

  test('keeps first and iterative generation payload defaults', () => {
    expect(createAgentGenerationPayload('build')).toEqual({ requirement: 'build', currentDraft: undefined, requirementHistory: [] })
    expect(createAgentGenerationPayload('refine', { currentDraft: { name: 'A' }, requirementHistory: ['build'] })).toEqual({
      requirement: 'refine', currentDraft: { name: 'A' }, requirementHistory: ['build'],
    })
  })
})
