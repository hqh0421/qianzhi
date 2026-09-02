import { expect, test } from '@playwright/test'
import {
  defaultPublishSurfaceValues,
  extractWorkflowPreviewId,
  getCanvasStarterVariables,
  getConversationStorageKey,
  getNodeRunVariables,
  getStarterVariables,
  hasWorkflowContentChanged,
  initialWorkflowPrompt,
  mergeDefined,
  normalizeBlockType,
  normalizeStarterVariables,
  preserveConversationRuntimeDetails,
  serializeStarterVariableInputs,
  syncWorkflowInputs,
  toConversationStoreMessages,
  toCanvasSnapshot,
} from '@/features/workspace/model/workspace-page'
import { displayConversationTitle } from '@/features/conversations/model/sidebar-conversation'
import { getErrorMessage } from '@/lib/errors'
import { sortPinnedItems } from '@/lib/pinned-items'
import {
  createBlankWorkflow,
  toWorkflowSavePayload,
  type ConversationMessageRecord,
  type WorkflowDefinition,
} from '@/lib/workflows'

test.describe('workspace page pure model', () => {
  test('creates the existing blank workflow topology and metadata', () => {
    const before = Date.now()
    const workflow = createBlankWorkflow('测试空白工作流')
    const after = Date.now()
    const generatedId = Number(workflow.id.slice(3))

    expect(generatedId).toBeGreaterThanOrEqual(before)
    expect(generatedId).toBeLessThanOrEqual(after)
    expect(workflow).toMatchObject({
      name: '测试空白工作流',
      description: '手动创建的空白画布。',
      prompt: '',
      nodes: [
        {
          id: 'start',
          type: 'start',
          title: '开始',
          config: { variables: [] },
          position: { x: 60, y: 160 },
          enabled: true,
          outputs: {},
          data: { category: 'trigger' },
        },
        {
          id: 'end',
          type: 'end',
          title: '结束',
          config: { outputs: [{ variable: 'result', value: '{{start.output}}' }] },
          position: { x: 540, y: 160 },
          enabled: true,
          outputs: {},
          data: { category: 'output' },
        },
      ],
      edges: [{ id: 'e_start_end', source: 'start', target: 'end' }],
    })
    expect(workflow.createdAt).toBe(workflow.updatedAt)
    expect(Number.isNaN(Date.parse(workflow.createdAt))).toBe(false)
    expect(createBlankWorkflow().name).toBe('空白工作流')
  })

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

  test('normalizes starter variables and tolerates missing label/type', () => {
    expect(normalizeStarterVariables([
      { id: 'query', label: '问题', type: 'text' },
      { id: 'optional', label: '可选项', type: 'select', required: false, options: ['A', 'B'] },
      { id: '', label: '缺少 ID', type: 'text' },
      { id: 'missing-label', type: 'text' },
      { id: 'missing-type', label: '缺类型' },
      null,
    ])).toEqual([
      { id: 'query', label: '问题', type: 'text', required: true, defaultValue: '', options: [] },
      { id: 'optional', label: '可选项', type: 'select', required: false, defaultValue: '', options: ['A', 'B'] },
      { id: 'missing-label', label: 'missing-label', type: 'text', required: true, defaultValue: '', options: [] },
      { id: 'missing-type', label: '缺类型', type: 'text', required: true, defaultValue: '', options: [] },
    ])
    expect(normalizeStarterVariables({})).toEqual([])
  })

  test('normalizes LLM-generated name-keyed and Dify variable-keyed starter variables', () => {
    // LLM 生成的工作流（/workflows/generate）写出的形状：name + JSON Schema 类型。
    expect(normalizeStarterVariables([
      { name: 'text', type: 'string', label: '待翻译文本', required: true },
      { name: 'target_language', type: 'string', label: '目标语言', required: true },
      // Dify 兼容导入用 variable 作键名。
      { variable: 'query', label: '查询', type: 'paragraph' },
    ])).toEqual([
      { id: 'text', label: '待翻译文本', type: 'text', required: true, defaultValue: '', options: [] },
      { id: 'target_language', label: '目标语言', type: 'text', required: true, defaultValue: '', options: [] },
      { id: 'query', label: '查询', type: 'paragraph', required: true, defaultValue: '', options: [] },
    ])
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
      .toEqual({ query: 'hello', file: 'old-file' })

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

  test('uses supported error messages and otherwise keeps the fallback', () => {
    expect(getErrorMessage(new Error('network failed'), 'fallback')).toBe('network failed')
    expect(getErrorMessage({ message: 'backend failed' }, 'fallback')).toBe('backend failed')
    expect(getErrorMessage({ message: 500 }, 'fallback')).toBe('fallback')
    expect(getErrorMessage({ message: '' }, 'fallback')).toBe('fallback')
    expect(getErrorMessage(null, 'fallback')).toBe('fallback')
  })

  test('maps supported conversation records to store messages with existing defaults', () => {
    const originalNow = Date.now
    Date.now = () => 1_788_000_000_000
    try {
      const messages = [
        {
          id: 'user-1',
          conversationId: 'conversation-1',
          workflowId: 'workflow-1',
          role: 'user',
          content: '你好',
          toolCalls: [],
          workflowDiff: {},
          metadata: { source: 'test' },
          createdAt: '2026-08-15T00:00:00.000Z',
        },
        {
          id: 'assistant-1',
          conversationId: 'conversation-1',
          workflowId: 'workflow-1',
          role: 'assistant',
          content: '',
          toolCalls: undefined,
          workflowDiff: undefined,
          metadata: undefined,
          createdAt: '',
        },
        {
          id: 'invalid-1',
          conversationId: 'conversation-1',
          workflowId: 'workflow-1',
          role: 'tool',
          content: 'ignored',
          toolCalls: [],
          workflowDiff: {},
          metadata: {},
          createdAt: '',
        },
      ] as unknown as ConversationMessageRecord[]

      expect(toConversationStoreMessages(messages)).toEqual([
        {
          id: 'user-1',
          role: 'user',
          content: '你好',
          timestamp: new Date('2026-08-15T00:00:00.000Z').getTime(),
          toolCalls: [],
          workflowDiff: {},
          metadata: { source: 'test' },
        },
        {
          id: 'assistant-1',
          role: 'assistant',
          content: '',
          timestamp: 1_788_000_000_000,
          toolCalls: [],
          workflowDiff: {},
          metadata: {},
        },
      ])
    } finally {
      Date.now = originalNow
    }
  })

  test('keeps the conversation storage key contract unchanged', () => {
    expect(getConversationStorageKey('workflow-1')).toBe('qianzhi_conversationId:workflow-1')
    expect(getConversationStorageKey('')).toBe('qianzhi_conversationId:')
  })

  test('preserves completed runtime details when persisted history omits them', () => {
    const persisted = [{
      id: 'assistant-server',
      role: 'assistant',
      content: '完成',
      metadata: { citations: [] },
    }]
    const current = [{
      role: 'assistant',
      metadata: {
        generationSteps: [{ stepId: 'research', status: 'completed' }],
        generationActivities: [{ id: 'activity-1', title: '检索完成' }],
      },
    }]

    expect(preserveConversationRuntimeDetails(persisted, current)[0].metadata).toEqual({
      citations: [],
      generationSteps: [{ stepId: 'research', status: 'completed' }],
      generationActivities: [{ id: 'activity-1', title: '检索完成' }],
    })
  })

  test('normalizes the legacy input block type only', () => {
    expect(normalizeBlockType('input')).toBe('start')
    expect(normalizeBlockType('start')).toBe('start')
    expect(normalizeBlockType('llm')).toBe('llm')
  })

  test('maps workflow nodes and edges to the existing canvas snapshot shape', () => {
    const workflow: WorkflowDefinition = {
      id: 'workflow-1',
      name: '工作流',
      description: '',
      prompt: '',
      nodes: [
        {
          id: 'start',
          type: 'input' as WorkflowDefinition['nodes'][number]['type'],
          title: '输入',
          description: '',
          config: { variables: [] },
          position: { x: 10, y: 20 },
        },
        {
          id: 'unknown',
          type: 'unknown' as WorkflowDefinition['nodes'][number]['type'],
          title: '未知节点',
          description: '',
          config: { value: 1 },
          position: { x: 30, y: 40 },
        },
      ],
      edges: [{
        id: 'edge-1',
        source: 'start',
        target: 'unknown',
        sourceHandle: null,
        targetHandle: 'input',
      }],
      createdAt: '2026-08-14T00:00:00Z',
      updatedAt: '2026-08-15T00:00:00Z',
    }

    expect(toCanvasSnapshot(workflow)).toEqual({
      nodes: [
        {
          id: 'start',
          type: 'workflow-block',
          position: { x: 10, y: 20 },
          data: {
            blockType: 'start',
            name: '输入',
            color: '#4CAF50',
            icon: 'play',
            subBlockValues: { variables: [] },
            enabled: true,
            stepStatus: null,
          },
        },
        {
          id: 'unknown',
          type: 'workflow-block',
          position: { x: 30, y: 40 },
          data: {
            blockType: 'unknown',
            name: '未知节点',
            color: '#6366f1',
            icon: 'brain',
            subBlockValues: { value: 1 },
            enabled: true,
            stepStatus: null,
          },
        },
      ],
      edges: [{
        id: 'edge-1',
        source: 'start',
        target: 'unknown',
        sourceHandle: undefined,
        targetHandle: 'input',
        type: 'default',
      }],
    })
  })

  test('keeps publication surface defaults and persisted values unchanged', () => {
    expect(defaultPublishSurfaceValues(null)).toEqual({
      toolEnabled: true,
      assistantEnabled: false,
      apiEnabled: false,
      assistantWelcomeMessage: '',
    })
    expect(defaultPublishSurfaceValues({
      toolEnabled: false,
      assistantEnabled: true,
      apiEnabled: true,
      assistantWelcomeMessage: null,
    })).toEqual({
      toolEnabled: false,
      assistantEnabled: true,
      apiEnabled: true,
      assistantWelcomeMessage: '',
    })
  })

  test('prefers runtime node inputs and maps them to required text variables', () => {
    expect(getNodeRunVariables(null)).toEqual([])
    expect(getNodeRunVariables({
      inputs: [{ id: 'configured', title: '配置输入' }],
      runtimeInputs: [{ id: 'runtime', title: '运行输入' }],
    })).toEqual([{ id: 'runtime', type: 'text', label: '运行输入', required: true }])
    expect(getNodeRunVariables({
      inputs: [{ id: 'configured', title: '配置输入' }],
    })).toEqual([{ id: 'configured', type: 'text', label: '配置输入', required: true }])
  })

  test('keeps the initial workflow prompt contract unchanged', () => {
    expect(initialWorkflowPrompt).toBe('')
  })
})
