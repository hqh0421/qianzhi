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
