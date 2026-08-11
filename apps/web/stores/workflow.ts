/**
 * Workflow Zustand Store（快照模式 Undo/Redo，参考 Sim 实现）。
 * 每次画布变更前保存完整快照，撤销/重做直接恢复快照。
 * 解决基于操作的 undo/redo 无法恢复 DB 加载节点的问题。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { Node, Edge, NodeChange, EdgeChange, Connection } from 'reactflow'
import { applyNodeChanges, applyEdgeChanges } from 'reactflow'
import { getBlock } from '@/blocks/registry'
import { getNodeOutputPorts } from '@/components/workflow/dynamic-outputs'
import { useUndoRedoStore } from './undo-redo'
import type { CanvasSnapshot } from './undo-redo'

export interface WorkflowStore {
  nodes: Node[]
  edges: Edge[]
  selectedNodeId: string | null
  name: string

  // Actions
  setNodes: (nodes: Node[]) => void
  setEdges: (edges: Edge[]) => void
  addEdge: (connection: Connection) => void
  addConnectedBlock: (params: { prevNodeId: string; blockType: string; sourceHandle?: string }) => void
  onNodesChange: (changes: NodeChange[]) => void
  onEdgesChange: (changes: EdgeChange[]) => void
  addBlock: (type: string, position: { x: number; y: number }) => void
  addToolBlock: (toolName: string, toolTitle: string, position: { x: number; y: number }) => void
  removeBlock: (id: string) => void
  selectNode: (id: string | null) => void
  updateNodeData: (id: string, data: Record<string, unknown> | ((prev: Record<string, unknown>) => Record<string, unknown>)) => void
  applyRunPath: (runPath: Map<string, string>) => void
  setWorkflowName: (name: string) => void
  reset: () => void
  loadFromSnapshot: (nodes: Node[], edges: Edge[]) => void

  // Undo/Redo
  undo: () => void
  redo: () => void
}

let nodeIdCounter = 0
function getNextId(): string {
  return `block-${Date.now()}-${++nodeIdCounter}`
}

function isSingletonBlockType(type: string): boolean {
  return type === 'start' || type === 'end'
}

function hasBlockType(nodes: Node[], type: string): boolean {
  return nodes.some((node) => {
    const data = node.data as { blockType?: string }
    return (data.blockType || node.type) === type
  })
}

const initialState = {
  nodes: [] as Node[],
  edges: [] as Edge[],
  selectedNodeId: null as string | null,
  name: 'Untitled Workflow',
}

// ── 辅助：获取当前画布快照 ──
function getSnapshot(state: { nodes: Node[]; edges: Edge[] }): CanvasSnapshot {
  return {
    nodes: state.nodes.map((n) => ({ ...n, data: { ...n.data } })),
    edges: state.edges.map((e) => ({ ...e })),
  }
}

// ── 辅助：恢复快照到 React Flow 兼容格式 ──
function restoreSnapshot(snapshot: CanvasSnapshot): { nodes: Node[]; edges: Edge[] } {
  return {
    nodes: snapshot.nodes.map((n) => ({
      ...n,
      // 确保 position 是新对象，强制 React Flow 重新渲染
      position: { x: n.position.x, y: n.position.y },
      data: { ...n.data },
    })),
    edges: snapshot.edges.map((e) => ({ ...e })),
  }
}

export const useWorkflowStore = create<WorkflowStore>()(
  devtools(
    (set, get) => ({
      ...initialState,

      setNodes: (nodes) => set({ nodes }),
      setEdges: (edges) => set({ edges }),

      // 保存拖拽起始位置（只在 dragging=true 时记录一次）
      _dragStartPositions: {} as Record<string, { x: number; y: number }>,

      // 保存快照前的节点（用于比较拖拽前后是否变化）
      _preChangeNodes: null as Node[] | null,

      onNodesChange: (changes) => {
        const state = get()

        // 节点删除（Delete 键 / 右键菜单）前保存快照
        const hasRemove = changes.some((c) => c.type === 'remove')
        if (hasRemove) {
          useUndoRedoStore.getState().pushUndo(getSnapshot(state))
        }

        // 检测是否是拖拽开始（dragging=true 且之前没记录）
        const hasDragStart = changes.some(
          (c) => c.type === 'position' && c.dragging && c.position
        )
        if (hasDragStart) {
          // 保存拖拽前的快照（仅第一次）
          const firstDrag = changes.find(
            (c): c is Extract<typeof c, { type: 'position' }> =>
              c.type === 'position' && !!c.dragging
          )
          if (firstDrag && !(firstDrag.id in (state as any)._dragStartPositions)) {
            ;(state as any)._dragStartPositions[firstDrag.id] = {
              x: firstDrag.position!.x,
              y: firstDrag.position!.y,
            }
          }
        }

        // 拖拽结束时（dragging=false）保存快照到 undo 栈
        const hasDragEnd = changes.some(
          (c) => c.type === 'position' && !c.dragging && c.position
        )
        if (hasDragEnd) {
          const firstEnd = changes.find(
            (c): c is Extract<typeof c, { type: 'position' }> =>
              c.type === 'position' && !c.dragging && !!c.position
          )
          if (firstEnd) {
            const startPos = (state as any)._dragStartPositions[firstEnd.id]
            delete (state as any)._dragStartPositions[firstEnd.id]
            if (startPos) {
              const endPos = { x: firstEnd.position!.x, y: firstEnd.position!.y }
              if (startPos.x !== endPos.x || startPos.y !== endPos.y) {
                // 保存拖拽前的快照
                useUndoRedoStore.getState().pushUndo(getSnapshot(state))
        
              }
            }
          }
        }

        set({ nodes: applyNodeChanges(changes, state.nodes) })
      },

      addEdge: (connection) => {
        const state = get()
        // 添加连线前保存快照
        useUndoRedoStore.getState().pushUndo(getSnapshot(state))
        const newEdge: Edge = {
          id: `edge-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          source: connection.source || '',
          target: connection.target || '',
          sourceHandle: connection.sourceHandle || undefined,
          targetHandle: connection.targetHandle || undefined,
          type: 'default',
          animated: false,
        }
        set({ edges: [...state.edges, newEdge] })
      },

      addConnectedBlock: ({ prevNodeId, blockType, sourceHandle }) => {
        const config = getBlock(blockType)
        if (!config) return

        const state = get()
        if (isSingletonBlockType(blockType) && hasBlockType(state.nodes, blockType)) return
        const prevNode = state.nodes.find((node) => node.id === prevNodeId)
        if (!prevNode) return

        useUndoRedoStore.getState().pushUndo(getSnapshot(state))

        const id = getNextId()
        const subBlockValues: Record<string, unknown> = {}
        config.subBlocks.forEach((sb) => {
          subBlockValues[sb.id] = sb.value ?? ''
        })

        const prevBlockType = (prevNode.data as { blockType?: string }).blockType || ''
        const outputPorts = getNodeOutputPorts(
          prevBlockType,
          (prevNode.data as { subBlockValues?: Record<string, unknown> }).subBlockValues,
        )
        const outputIndex = Math.max(
          0,
          sourceHandle ? outputPorts.findIndex((item) => item.id === sourceHandle) : 0
        )
        const effectiveSourceHandle = sourceHandle || outputPorts[0]?.id || ''
        const outgoingEdges = state.edges
          .filter((edge) => (
            edge.source === prevNodeId
            && (edge.sourceHandle || outputPorts[0]?.id || '') === effectiveSourceHandle
          ))
        const outgoingNodes = outgoingEdges
          .map((edge) => state.nodes.find((node) => node.id === edge.target))
          .filter((node): node is Node => Boolean(node))
          .sort((left, right) => left.position.y - right.position.y)
        const continuationEdge = outgoingEdges.length === 1 && config.outputs[0]
          ? outgoingEdges[0]
          : null
        const continuationNode = continuationEdge
          ? state.nodes.find((node) => node.id === continuationEdge.target)
          : null
        const lastOutgoingNode = outgoingNodes.at(-1)
        const newNode: Node = {
          id,
          type: 'workflow-block',
          selected: true,
          position: {
            x: continuationNode
              ? prevNode.position.x + 300
              : lastOutgoingNode
              ? lastOutgoingNode.position.x
              : prevNode.position.x + 300,
            y: continuationNode
              ? continuationNode.position.y
              : lastOutgoingNode
              ? lastOutgoingNode.position.y + (lastOutgoingNode.height || 96) + 48
              : prevNode.position.y + outputIndex * 140,
          },
          data: {
            blockType,
            name: config.name,
            color: config.color,
            icon: config.icon,
            subBlockValues,
            enabled: true,
          },
        }

        const newEdge: Edge = {
          id: `edge-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          source: prevNodeId,
          target: id,
          sourceHandle: sourceHandle || undefined,
          targetHandle: config.inputs[0]?.id || undefined,
          type: 'default',
          animated: false,
        }
        const continuationEdgeFromNewNode: Edge | null = continuationEdge
          ? {
              id: `edge-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
              source: id,
              target: continuationEdge.target,
              sourceHandle: config.outputs[0]?.id || undefined,
              targetHandle: continuationEdge.targetHandle || undefined,
              type: 'default',
              animated: false,
            }
          : null

        const downstreamNodeIds = new Set<string>()
        if (continuationNode) {
          const queue = [continuationNode.id]
          while (queue.length) {
            const currentId = queue.shift()
            if (!currentId || downstreamNodeIds.has(currentId)) continue
            downstreamNodeIds.add(currentId)
            state.edges
              .filter((edge) => edge.source === currentId)
              .forEach((edge) => queue.push(edge.target))
          }
        }
        const nextNodes = state.nodes.map((node) => ({
          ...node,
          selected: false,
          position: downstreamNodeIds.has(node.id)
            ? { ...node.position, x: node.position.x + 300 }
            : node.position,
        }))
        const nextEdges = continuationEdge
          ? state.edges.filter((edge) => edge.id !== continuationEdge.id)
          : state.edges

        set({
          nodes: [...nextNodes, newNode],
          edges: [
            ...nextEdges,
            newEdge,
            ...(continuationEdgeFromNewNode ? [continuationEdgeFromNewNode] : []),
          ],
          selectedNodeId: id,
        })
      },

      onEdgesChange: (changes) => {
        const state = get()
        // 连线删除前保存快照
        const hasRemove = changes.some((c) => c.type === 'remove')
        if (hasRemove) {
          useUndoRedoStore.getState().pushUndo(getSnapshot(state))
        }
        set({ edges: applyEdgeChanges(changes, state.edges) })
      },

      addBlock: (type, position) => {
        const config = getBlock(type)
        if (!config) return

        const state = get()
        if (isSingletonBlockType(type) && hasBlockType(state.nodes, type)) return
        // 添加前保存快照
        useUndoRedoStore.getState().pushUndo(getSnapshot(state))


        const id = getNextId()
        const subBlockValues: Record<string, unknown> = {}
        config.subBlocks.forEach((sb) => {
          subBlockValues[sb.id] = sb.value ?? ''
        })

        const newNode: Node = {
          id,
          type: 'workflow-block',
          position,
          data: {
            blockType: type,
            name: config.name,
            color: config.color,
            icon: config.icon,
            subBlockValues,
            enabled: true,
          },
        }

        set({ nodes: [...state.nodes, newNode] })
      },

      addToolBlock: (toolName, toolTitle, position) => {
        const config = getBlock('tool')
        if (!config) return

        const state = get()
        useUndoRedoStore.getState().pushUndo(getSnapshot(state))
        const id = getNextId()
        const subBlockValues: Record<string, unknown> = {}
        config.subBlocks.forEach((sb) => {
          subBlockValues[sb.id] = sb.value ?? ''
        })
        subBlockValues.tool = toolName

        const newNode: Node = {
          id,
          type: 'workflow-block',
          selected: true,
          position,
          data: {
            blockType: 'tool',
            name: toolTitle || toolName,
            color: config.color,
            icon: config.icon,
            subBlockValues,
            enabled: true,
          },
        }
        set({
          nodes: [...state.nodes.map((node) => ({ ...node, selected: false })), newNode],
          selectedNodeId: id,
        })
      },

      removeBlock: (id) => {
        const state = get()
        if (!state.nodes.find((n) => n.id === id)) return

        // 删除前保存快照
        useUndoRedoStore.getState().pushUndo(getSnapshot(state))


        set({
          nodes: state.nodes.filter((n) => n.id !== id),
          edges: state.edges.filter((e) => e.source !== id && e.target !== id),
          selectedNodeId: state.selectedNodeId === id ? null : state.selectedNodeId,
        })
      },

      selectNode: (id) => set({ selectedNodeId: id }),

      updateNodeData: (id, data) => {
        const state = get()
        // 配置修改前保存快照
        useUndoRedoStore.getState().pushUndo(getSnapshot(state))

        set({
          nodes: state.nodes.map((n) => {
            if (n.id !== id) return n
            if (typeof data === 'function') {
              return { ...n, data: data(n.data) }
            }
            return { ...n, data: { ...n.data, ...data } }
          }),
        })
      },

      // Execution status is transient presentation state. Updating it must never
      // rebuild the canvas from the last persisted workflow snapshot.
      applyRunPath: (runPath) => {
        set((state) => {
          let changed = false
          const nodes = state.nodes.map((node) => {
            const status = runPath.get(node.id)
            const stepStatus = status === 'running'
              ? 'running'
              : status === 'success'
                ? 'succeeded'
                : status === 'error'
                  ? 'failed'
                  : status === 'skipped'
                    ? 'skipped'
                    : null
            if ((node.data as { stepStatus?: string | null }).stepStatus === stepStatus) return node
            changed = true
            return { ...node, data: { ...node.data, stepStatus } }
          })
          return changed ? { nodes } : state
        })
      },

      setWorkflowName: (name) => set({ name }),

      // 加载工作流时保存初始快照（用于撤销回初始状态）
      loadFromSnapshot: (nodes, edges) => {

        set({ nodes, edges })
        useUndoRedoStore.getState().clear()
        useUndoRedoStore.getState().pushUndo(getSnapshot({ nodes, edges }))
      },

      reset: () => {
        useUndoRedoStore.getState().clear()
        set(initialState)
      },

      // ── Undo：保存当前快照到 redo 栈，从 undo 栈恢复 ──
      undo: () => {
        const current = get()
        const currentSnapshot = getSnapshot(current)

        const snapshot = useUndoRedoStore.getState().popUndo()
        if (!snapshot) return

        useUndoRedoStore.getState().pushRedo(currentSnapshot)

        const restored = restoreSnapshot(snapshot)
        set({
          nodes: restored.nodes,
          edges: restored.edges,
          selectedNodeId: null,
        })
      },

      // ── Redo：保存当前快照到 undo 栈，从 redo 栈恢复 ──
      redo: () => {
        const current = get()
        const currentSnapshot = getSnapshot(current)
        const snapshot = useUndoRedoStore.getState().popRedo()
        if (!snapshot) return

        useUndoRedoStore.getState().pushUndo(currentSnapshot)

        const restored = restoreSnapshot(snapshot)
        set({
          nodes: restored.nodes,
          edges: restored.edges,
          selectedNodeId: null,
        })
      },
    }),
    { name: 'workflow-store' }
  )
)
