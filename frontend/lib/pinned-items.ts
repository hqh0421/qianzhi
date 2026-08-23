export function sortPinnedItems<T extends { pinned?: boolean; pinnedAt?: string | null; updatedAt: string }>(items: T[]) {
  return [...items].sort((left, right) => {
    if (Boolean(left.pinned) !== Boolean(right.pinned)) return left.pinned ? -1 : 1
    const leftTime = new Date(left.pinnedAt || left.updatedAt).getTime()
    const rightTime = new Date(right.pinnedAt || right.updatedAt).getTime()
    return rightTime - leftTime
  })
}
