import { expect, test } from '@playwright/test'
import {
  displayConversationTitle,
  extractWorkflowPreviewId,
  hasWorkflowContentChanged,
  mergeDefined,
  sortPinnedItems,
  toWorkflowSavePayload,
} from '@/features/workspace/model/workspace-page'
import type { WorkflowDefinition } from '@/lib/workflows'

test.describe('workspace page pure model', () => {
  test('normalizes generated conversation titles without changing fallback text', () => {
    expect(displayConversationTitle('  ## **实施方案**  ')).toBe('实施方案')
    expect(displayConversationTitle('1.  第一项')).toBe('第一项')
    expect(displayConversationTitle('- `命令`   说明')).toBe('命令 说明')
    expect(displayConversationTitle('***')).toBe('未命名对话')
    expect(displayConversationTitle('')).toBe('未命名对话')
  })

  test('sorts pinned and unpinned items independently and does not mutate input', () => {
    const items = [
      { id: 'old-normal', pinned: false, updatedAt: '2026-01-01T00:00:00Z' },
      { id: 'old-pinned', pinned: true, pinnedAt: '2026-02-01T00:00:00Z', updatedAt: '2026-05-01T00:00:00Z' },
      { id: 'new-normal', updatedAt: '2026-04-01T00:00:00Z' },
      { id: 'new-pinned', pinned: true, pinnedAt: '2026-03-01T00:00:00Z', updatedAt: '2026-01-01T00:00:00Z' },
    ]

    expect(sortPinnedItems(items).map((item) => item.id)).toEqual([
      'new-pinned',
      'old-pinned',
      'new-normal',
      'old-normal',
    ])
    expect(items.map((item) => item.id)).toEqual([
      'old-normal',
      'old-pinned',
      'new-normal',
      'new-pinned',
    ])
  })

  test('removes sidebar-only pin fields from workflow save payload', () => {
    const workflow: WorkflowDefinition = {
      id: 'workflow-1',
      name: '示例工作流',
      description: 'description',
      prompt: 'prompt',
      nodes: [],
      edges: [],
      settings: { manualReviewRequired: true },
      pinned: true,
      pinnedAt: '2026-08-15T00:00:00Z',
      createdAt: '2026-08-14T00:00:00Z',
      updatedAt: '2026-08-15T00:00:00Z',
    }

    expect(toWorkflowSavePayload(workflow)).toEqual({
      id: 'workflow-1',
      name: '示例工作流',
      description: 'description',
      prompt: 'prompt',
      nodes: [],
      edges: [],
      settings: { manualReviewRequired: true },
      createdAt: '2026-08-14T00:00:00Z',
      updatedAt: '2026-08-15T00:00:00Z',
    })
    expect(workflow.pinned).toBe(true)
    expect(workflow.pinnedAt).toBe('2026-08-15T00:00:00Z')
  })

  test('merges only defined preview metadata without mutating the target', () => {
    const target = { id: 'preview-1', content: 'old', count: 1 }
    const result = mergeDefined(target, { content: 'new', count: undefined })

    expect(result).toEqual({ id: 'preview-1', content: 'new', count: 1 })
    expect(target).toEqual({ id: 'preview-1', content: 'old', count: 1 })
    expect(mergeDefined(target)).toBe(target)
  })

  test('extracts an explicit preview id before the nested fallback', () => {
    expect(extractWorkflowPreviewId({
      workflowPreviewId: 'explicit',
      workflowPreview: { id: 'nested' },
    })).toBe('explicit')
    expect(extractWorkflowPreviewId({ workflowPreview: { id: 'nested' } })).toBe('nested')
    expect(extractWorkflowPreviewId({ workflowPreview: { id: 42 } })).toBeUndefined()
    expect(extractWorkflowPreviewId({ workflowPreviewId: '' })).toBeUndefined()
  })

  test('detects workflow content changes while ignoring sidebar metadata', () => {
    const current: WorkflowDefinition = {
      id: 'workflow-1',
      name: '工作流',
      description: 'description',
      prompt: 'prompt',
      nodes: [],
      edges: [],
      settings: { manualReviewRequired: true },
      pinned: false,
      createdAt: '2026-08-14T00:00:00Z',
      updatedAt: '2026-08-15T00:00:00Z',
    }

    expect(hasWorkflowContentChanged(current, { ...current, pinned: true })).toBe(false)
    expect(hasWorkflowContentChanged(current, { ...current, updatedAt: '2026-08-16T00:00:00Z' })).toBe(false)
    expect(hasWorkflowContentChanged(current, { ...current, prompt: 'changed' })).toBe(true)
    expect(hasWorkflowContentChanged(current, {
      ...current,
      nodes: [{
        id: 'start',
        type: 'start',
        title: '开始',
        description: '',
        config: {},
        position: { x: 0, y: 0 },
      }],
    })).toBe(true)
  })
})
