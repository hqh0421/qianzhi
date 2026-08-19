import type { Edge, Node } from 'reactflow'
import { getBlock } from '@/blocks/registry'
import type { WorkflowDefinition, WorkflowDiff, WorkflowEdge, WorkflowNode } from '@/lib/workflows'
import { useWorkflowStore } from '@/stores/workflow'

type ReplayOptions = {
  baselineNodes?: Node[]
  baselineEdges?: Edge[]
  delayMs?: number
  signal?: AbortSignal
  onStep?: (step: CanvasReplayStep) => void
}

export type CanvasReplayStep =
  | { type: 'remove-node'; nodeId: string }
  | { type: 'remove-edge'; edgeId: string }
  | { type: 'update-node'; nodeId: string }
  | { type: 'add-node'; nodeId: string }
  | { type: 'add-edge'; edgeId: string }
  | { type: 'finalize' }

function normalizeBlockType(type: string) {
  return type === 'input' ? 'start' : type
}

function sleep(ms: number, signal?: AbortSignal) {
  if (ms <= 0) return Promise.resolve()
  return new Promise<void>((resolve) => {
    if (signal?.aborted) return resolve()
    const timer = window.setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      window.clearTimeout(timer)
      resolve()
    }, { once: true })
  })
}

function toCanvasNode(node: WorkflowNode, streaming?: boolean): Node {
  const blockType = normalizeBlockType(node.type)
  const block = getBlock(blockType)
  return {
    id: node.id,
    type: 'workflow-block',
    position: node.position,
    data: {
      blockType,
      name: node.title,
      color: block?.color ?? '#6366f1',
      icon: block?.icon ?? 'brain',
      subBlockValues: node.config,
      dataBindings: node.dataBindings || [],
      enabled: node.enabled !== false,
      stepStatus: streaming ? 'running' : null,
    },
  }
}

function toCanvasEdge(edge: WorkflowEdge, streaming?: boolean): Edge {
  return {
    id: edge.id,
    source: edge.source,
    target: edge.target,
    sourceHandle: edge.sourceHandle || undefined,
    targetHandle: edge.targetHandle || undefined,
    type: 'default',
    animated: streaming,
  }
}

function uniqueById<T extends { id: string }>(items: T[]) {
  const map = new Map<string, T>()
  for (const item of items) map.set(item.id, item)
  return Array.from(map.values())
}

function resolveNodeReplayOrder(workflow: WorkflowDefinition, diff?: WorkflowDiff) {
  const finalNodeById = new Map(workflow.nodes.map((node) => [node.id, node]))
  const addedIds = diff?.addedNodes?.map((node) => node.id) ?? []
  const updatedIds = diff?.updatedNodes?.map((item) => item.after.id) ?? []
  const knownIds = new Set([...addedIds, ...updatedIds])
  const inferredAdded = workflow.nodes
    .filter((node) => !knownIds.has(node.id))
    .map((node) => node.id)

  return {
    removedNodeIds: diff?.removedNodeIds ?? [],
    updatedNodes: uniqueById(updatedIds.map((id) => finalNodeById.get(id)).filter(Boolean) as WorkflowNode[]),
    addedNodes: uniqueById([...addedIds, ...inferredAdded].map((id) => finalNodeById.get(id)).filter(Boolean) as WorkflowNode[]),
  }
}

function resolveEdgeReplayOrder(workflow: WorkflowDefinition, diff?: WorkflowDiff) {
  const finalEdgeById = new Map(workflow.edges.map((edge) => [edge.id, edge]))
  const addedIds = diff?.addedEdges?.map((edge) => edge.id) ?? []
  const updatedIds = diff?.updatedEdges?.map((item) => item.after.id) ?? []
  const knownIds = new Set([...addedIds, ...updatedIds])
  const inferredAdded = workflow.edges
    .filter((edge) => !knownIds.has(edge.id))
    .map((edge) => edge.id)

  return {
    removedEdgeIds: diff?.removedEdgeIds ?? [],
    updatedEdges: uniqueById(updatedIds.map((id) => finalEdgeById.get(id)).filter(Boolean) as WorkflowEdge[]),
    addedEdges: uniqueById([...addedIds, ...inferredAdded].map((id) => finalEdgeById.get(id)).filter(Boolean) as WorkflowEdge[]),
  }
}

export async function replayWorkflowCanvas(
  workflow: WorkflowDefinition,
  diff?: WorkflowDiff,
  options: ReplayOptions = {},
) {
  const delayMs = options.delayMs ?? 180
  const store = useWorkflowStore.getState()
  let nodes = [...(options.baselineNodes ?? store.nodes)]
  let edges = [...(options.baselineEdges ?? store.edges)]
  const nodeReplay = resolveNodeReplayOrder(workflow, diff)
  const edgeReplay = resolveEdgeReplayOrder(workflow, diff)

  const commit = (step: CanvasReplayStep) => {
    useWorkflowStore.setState({ nodes, edges })
    options.onStep?.(step)
  }

  for (const edgeId of edgeReplay.removedEdgeIds) {
    if (options.signal?.aborted) return
    edges = edges.filter((edge) => edge.id !== edgeId)
    commit({ type: 'remove-edge', edgeId })
    await sleep(delayMs, options.signal)
  }

  for (const nodeId of nodeReplay.removedNodeIds) {
    if (options.signal?.aborted) return
    nodes = nodes.filter((node) => node.id !== nodeId)
    edges = edges.filter((edge) => edge.source !== nodeId && edge.target !== nodeId)
    commit({ type: 'remove-node', nodeId })
    await sleep(delayMs, options.signal)
  }

  for (const node of nodeReplay.updatedNodes) {
    if (options.signal?.aborted) return
    const nextNode = toCanvasNode(node, true)
    nodes = nodes.map((item) => item.id === node.id ? nextNode : item)
    commit({ type: 'update-node', nodeId: node.id })
    await sleep(delayMs, options.signal)
  }

  for (const node of nodeReplay.addedNodes) {
    if (options.signal?.aborted) return
    const nextNode = toCanvasNode(node, true)
    nodes = [...nodes.filter((item) => item.id !== node.id), nextNode]
    commit({ type: 'add-node', nodeId: node.id })
    await sleep(delayMs, options.signal)
  }

  for (const edge of [...edgeReplay.updatedEdges, ...edgeReplay.addedEdges]) {
    if (options.signal?.aborted) return
    if (!nodes.some((node) => node.id === edge.source) || !nodes.some((node) => node.id === edge.target)) {
      continue
    }
    const nextEdge = toCanvasEdge(edge, true)
    edges = [...edges.filter((item) => item.id !== edge.id), nextEdge]
    commit({ type: 'add-edge', edgeId: edge.id })
    await sleep(delayMs, options.signal)
  }

  nodes = workflow.nodes.map((node) => toCanvasNode(node, false))
  edges = workflow.edges.map((edge) => toCanvasEdge(edge, false))
  commit({ type: 'finalize' })
}
