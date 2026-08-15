import type { WorkflowDefinition } from '@/lib/workflows'

export function displayConversationTitle(title: string) {
  const normalized = (title || '')
    .replace(/^\s*(?:#{1,6}\s*|\d+[.)、]\s*|[-+]\s*)/, '')
    .replace(/[*_`~]+/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  return normalized || '未命名对话'
}

export function sortPinnedItems<T extends { pinned?: boolean; pinnedAt?: string | null; updatedAt: string }>(items: T[]) {
  return [...items].sort((left, right) => {
    if (Boolean(left.pinned) !== Boolean(right.pinned)) return left.pinned ? -1 : 1
    const leftTime = new Date(left.pinnedAt || left.updatedAt).getTime()
    const rightTime = new Date(right.pinnedAt || right.updatedAt).getTime()
    return rightTime - leftTime
  })
}

export function toWorkflowSavePayload(workflow: WorkflowDefinition) {
  const { pinned: _pinned, pinnedAt: _pinnedAt, ...payload } = workflow
  return payload
}

export function mergeDefined<T extends Record<string, unknown>>(target: T, source?: Partial<T>): T {
  if (!source) return target
  const next = { ...target }
  for (const [key, value] of Object.entries(source)) {
    if (value !== undefined && value !== null) {
      ;(next as Record<string, unknown>)[key] = value
    }
  }
  return next
}

export function extractWorkflowPreviewId(meta: {
  workflowPreviewId?: string
  workflowPreview?: Record<string, unknown>
}): string | undefined {
  if (meta.workflowPreviewId) return meta.workflowPreviewId
  const previewId = meta.workflowPreview?.id
  return typeof previewId === 'string' && previewId ? previewId : undefined
}

export function hasWorkflowContentChanged(current: WorkflowDefinition, next: WorkflowDefinition): boolean {
  return current.name !== next.name
    || current.description !== next.description
    || current.prompt !== next.prompt
    || JSON.stringify(current.nodes) !== JSON.stringify(next.nodes)
    || JSON.stringify(current.edges) !== JSON.stringify(next.edges)
    || JSON.stringify(current.settings ?? {}) !== JSON.stringify(next.settings ?? {})
}
