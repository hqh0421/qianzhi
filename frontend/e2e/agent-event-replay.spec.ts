import { expect, test } from '@playwright/test'
import {
  canApplyAgentReplay,
  projectLatestAgentRun,
  replayAgentEvents,
  type PersistedAgentEvent,
} from '@/features/conversations/model/agent-event-replay'

const event = (patch: Partial<PersistedAgentEvent>): PersistedAgentEvent => ({
  id: 1,
  runId: 'run-1',
  sequence: 1,
  type: 'run',
  phase: 'started',
  status: 'running',
  detail: {},
  ...patch,
})

test.describe('agent event replay projection', () => {
  test('only projects the latest run and exposes its terminal status', () => {
    const replay = projectLatestAgentRun([
      event({ id: 1, runId: 'old', phase: 'completed', status: 'failed' }),
      event({ id: 2, runId: 'new', type: 'model', phase: 'started' }),
      event({ id: 3, runId: 'new', type: 'tool', name: 'search', phase: 'completed', status: 'succeeded' }),
      event({ id: 4, runId: 'new', phase: 'completed', status: 'waiting_approval' }),
    ])

    expect(replay.terminalStatus).toBe('waiting_approval')
    expect(replay.steps.map((step) => step.stepId)).toEqual(['analyzing', 'executing'])
    expect(replay.activities).toHaveLength(1)
    expect(replay.activities[0].title).toBe('search 完成')
  })

  test('keeps failed tools visible and does not turn them into success', () => {
    const replay = projectLatestAgentRun([
      event({ type: 'tool', name: 'publish', phase: 'completed', status: 'failed' }),
    ])

    expect(replay.steps[0].status).toBe('error')
    expect(replay.activities[0].kind).toBe('error')
  })

  test('deduplicates overlapping cursor pages by persisted event id', () => {
    const completed = event({
      id: 7,
      runId: 'run-overlap',
      type: 'tool',
      name: 'search',
      phase: 'completed',
      status: 'succeeded',
    })
    const replay = projectLatestAgentRun([completed, { ...completed }])

    expect(replay.activities).toHaveLength(1)
    expect(replay.steps).toHaveLength(1)
  })

  test('only applies replay to the generating snapshot for the same conversation', () => {
    const snapshot = {
      messages: [],
      conversationId: 'conversation-1',
      workflowId: null,
      isGenerating: true,
      generationSteps: [],
      generationActivities: [],
      reasoningDraft: '',
      toolDurations: {},
    }

    expect(canApplyAgentReplay(snapshot, 'conversation-1')).toBe(true)
    expect(canApplyAgentReplay(snapshot, 'conversation-2')).toBe(false)
    expect(canApplyAgentReplay({ ...snapshot, isGenerating: false }, 'conversation-1')).toBe(false)
  })

  test('advances the scoped cursor across pages and does not replay it twice', async () => {
    const values = new Map<string, string>([['qianzhi_workspace_id', 'workspace-1']])
    const storage = {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => values.set(key, value),
      removeItem: (key: string) => values.delete(key),
    }
    const requestedAfter: number[] = []
    const originalFetch = globalThis.fetch
    Object.defineProperty(globalThis, 'window', { value: { localStorage: storage }, configurable: true })
    Object.defineProperty(globalThis, 'localStorage', { value: storage, configurable: true })
    globalThis.fetch = async (input) => {
      const url = new URL(String(input), 'http://localhost')
      const after = Number(url.searchParams.get('after') || 0)
      requestedAfter.push(after)
      const page = after === 0
        ? {
            events: [event({ id: 1, runId: 'cursor-run', type: 'model' })],
            nextCursor: 1,
            hasMore: true,
          }
        : after === 1
          ? {
              events: [event({ id: 2, runId: 'cursor-run', phase: 'completed', status: 'succeeded' })],
              nextCursor: 2,
              hasMore: false,
            }
          : { events: [], nextCursor: null, hasMore: false }
      return new Response(JSON.stringify(page), { headers: { 'Content-Type': 'application/json' } })
    }

    try {
      const first = await replayAgentEvents('conversation-1')
      const second = await replayAgentEvents('conversation-1')
      expect(first.terminalStatus).toBe('succeeded')
      expect(second.terminalStatus).toBeUndefined()
      expect(requestedAfter).toEqual([0, 1, 2])
      expect(values.get('qianzhi_agent_event_cursor:workspace-1:conversation-1')).toBe('2')
    } finally {
      globalThis.fetch = originalFetch
      Reflect.deleteProperty(globalThis, 'window')
      Reflect.deleteProperty(globalThis, 'localStorage')
    }
  })
})
