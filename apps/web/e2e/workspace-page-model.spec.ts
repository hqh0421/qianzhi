import { expect, test } from '@playwright/test'
import {
  displayConversationTitle,
  extractWorkflowPreviewId,
  getCanvasStarterVariables,
  getStarterVariables,
  hasWorkflowContentChanged,
  mergeDefined,
  normalizeStarterVariables,
  serializeStarterVariableInputs,
  sortPinnedItems,
  syncWorkflowInputs,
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

  test('normalizes only complete starter variable definitions', () => {
    expect(normalizeStarterVariables([
      { id: 'query', label: '问题', type: 'text' },
      { id: 'optional', label: '可选项', type: 'select', required: false, options: ['A', 'B'] },
      { id: '', label: '缺少 ID', type: 'text' },
      { id: 'missing-label', type: 'text' },
      null,
    ])).toEqual([
      { id: 'query', label: '问题', type: 'text', required: true, defaultValue: '', options: [] },
      { id: 'optional', label: '可选项', type: 'select', required: false, defaultValue: '', options: ['A', 'B'] },
    ])
    expect(normalizeStarterVariables({})).toEqual([])
  })

  test('reads variables from workflow and canvas starter nodes', () => {
    const workflow: WorkflowDefinition = {
      id: 'workflow-1',
      name: '工作流',
      description: '',
      prompt: '',
      nodes: [{
        id: 'webhook',
        type: 'webhook',
        title: 'Webhook',
        description: '',
        config: { variables: [{ id: 'token', label: 'Token', type: 'text' }] },
        position: { x: 0, y: 0 },
      }],
      edges: [],
      createdAt: '2026-08-14T00:00:00Z',
      updatedAt: '2026-08-15T00:00:00Z',
    }

    expect(getStarterVariables(workflow)).toEqual([
      { id: 'token', label: 'Token', type: 'text', required: true, defaultValue: '', options: [] },
    ])
    expect(getStarterVariables(null)).toEqual([])
    expect(getCanvasStarterVariables([{
      id: 'start',
      type: 'workflow-block',
      position: { x: 0, y: 0 },
      data: {
        blockType: 'start',
        subBlockValues: { variables: [{ id: 'file', label: '文件', type: 'file' }] },
      },
    }])).toEqual([
      { id: 'file', label: '文件', type: 'file', required: true, defaultValue: '', options: [] },
    ])
  })

  test('serializes and synchronizes starter inputs with existing precedence', () => {
    const variables = [
      { id: 'query', label: '问题', type: 'text', required: true, defaultValue: '', options: [] },
      { id: 'file', label: '文件', type: 'file', required: true, defaultValue: 'new-file', options: [] },
    ]
    expect(serializeStarterVariableInputs(variables, { query: '  hello  ', file: 'old-file' }))
      .toBe('query=hello；file=old-file')

    const workflow: WorkflowDefinition = {
      id: 'workflow-1',
      name: '工作流',
      description: '',
      prompt: '',
      nodes: [{
        id: 'start',
        type: 'start',
        title: '开始',
        description: '',
        config: { variables },
        position: { x: 0, y: 0 },
      }],
      edges: [],
      createdAt: '2026-08-14T00:00:00Z',
      updatedAt: '2026-08-15T00:00:00Z',
    }
    expect(syncWorkflowInputs(workflow, { query: 'existing', file: 'old-file', removed: 'drop' })).toEqual({
      query: 'existing',
      file: 'new-file',
    })
    expect(syncWorkflowInputs(null, { query: 'existing' })).toEqual({})
  })
})
