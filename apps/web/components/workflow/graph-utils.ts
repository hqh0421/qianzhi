/**
 * 工作流图工具函数。
 * 提供 DAG 祖先遍历等图算法。
 */

interface EdgeLike {
  source: string
  target: string
}

/**
 * 获取节点的所有祖先节点 ID（不只是直连上游，而是整条 DAG 链路上的所有上游）。
 * 使用 BFS 反向遍历 edges，从当前节点向上追溯所有可达节点。
 */
export function getAncestorNodeIds(nodeId: string, edges: EdgeLike[]): string[] {
  const ancestorIds = new Set<string>()
  // 构建反向邻接表：target -> [source]
  const reverseAdj = new Map<string, string[]>()
  for (const edge of edges) {
    const existing = reverseAdj.get(edge.target)
    if (existing) {
      existing.push(edge.source)
    } else {
      reverseAdj.set(edge.target, [edge.source])
    }
  }
  // BFS 向上遍历
  const queue = [nodeId]
  while (queue.length > 0) {
    const current = queue.shift()!
    const parents = reverseAdj.get(current)
    if (!parents) continue
    for (const parent of parents) {
      if (!ancestorIds.has(parent)) {
        ancestorIds.add(parent)
        queue.push(parent)
      }
    }
  }
  return Array.from(ancestorIds)
}
