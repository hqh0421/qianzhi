/**
 * Workflow Zustand Store（参考 Sim stores/workflows/workflow/store.ts 简化版）。
 * 管理画布上的节点、连线和选中状态，集成 Undo/Redo。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { Node, Edge, NodeChange, EdgeChange } from 'reactflow'
import { applyNodeChanges, applyEdgeChanges } from 'reactflow'
import { getBlock } from '@/blocks/registry'
import {
  useUndoRedoStore,
  type UndoOperation,
  type AddNodeOp,
  type RemoveNodeOp,
  type MoveNodeOp,
  type AddEdgeOp,
  type RemoveEdgeOp,
} from './undo-redo'

export interface WorkflowStore {
  nodes: Node[]
  edges: Edge[]
  selectedNodeId: string | null
  name: string

  // Actions
  setNodes: (nodes: Node[]) => void
  setEdges: (edges: Edge[]) => void
  onNodesChange: (changes: NodeChange[]) => void
  onEdgesChange: (changes: EdgeChange[]) => void
  addBlock: (type: string, position: { x: number; y: number }) => void
  removeBlock: (id: string) => void
  selectNode: (id: string | null) => void
  updateNodeData: (id: string, data: Record<string, unknown>) => void
  setWorkflowName: (name: string) => void
  reset: () => void

  // Undo/Redo
  undo: () => void
  redo: () => void
}

let nodeIdCounter = 0
function getNextId(): string {
  return `block-${Date.now()}-${++nodeIdCounter}`
}

const initialState = {
  nodes: [] as Node[],
  edges: [] as Edge[],
  selectedNodeId: null as string | null,
  name: 'Untitled Workflow',
}

export const useWorkflowStore = create<WorkflowStore>()(
  devtools(
    (set, get) => ({
      ...initialState,

      setNodes: (nodes) => set({ nodes }),
      setEdges: (edges) => set({ edges }),

      onNodesChange: (changes) => {
        const state = get()
        // 记录移动操作到 undo 栈
        for (const change of changes) {
          if (change.type === 'position' && change.position && change.dragging) {
            const node = state.nodes.find((n) => n.id === change.id)
            if (node && node.position) {
              useUndoRedoStore.getState().push({
                type: 'move_node',
                nodeId: change.id,
                from: { x: node.position.x, y: node.position.y },
                to: { x: change.position.x, y: change.position.y },
              })
            }
          }
        }
        set({ nodes: applyNodeChanges(changes, state.nodes) })
      },

      onEdgesChange: (changes) => {
        const state = get()
        // 记录删除操作到 undo 栈
        for (const change of changes) {
          if (change.type === 'remove') {
            const edge = state.edges.find((e) => e.id === change.id)
            if (edge) {
              useUndoRedoStore.getState().push({
                type: 'remove_edge',
                edge,
              })
            }
          }
        }
        set({ edges: applyEdgeChanges(changes, state.edges) })
      },

      addBlock: (type, position) => {
        const config = getBlock(type)
        if (!config) return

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

        // 记录到 undo 栈
        useUndoRedoStore.getState().push({
          type: 'add_node',
          node: newNode,
        })

        set({ nodes: [...get().nodes, newNode] })
      },

      removeBlock: (id) => {
        const state = get()
        const node = state.nodes.find((n) => n.id === id)
        if (!node) return

        // 记录到 undo 栈（包含关联的边）
        const relatedEdges = state.edges.filter(
          (e) => e.source === id || e.target === id
        )
        useUndoRedoStore.getState().push({
          type: 'remove_node',
          node,
          edges: relatedEdges,
        })

        set({
          nodes: state.nodes.filter((n) => n.id !== id),
          edges: state.edges.filter((e) => e.source !== id && e.target !== id),
          selectedNodeId: state.selectedNodeId === id ? null : state.selectedNodeId,
        })
      },

      selectNode: (id) => set({ selectedNodeId: id }),

      updateNodeData: (id, data) => {
        set({
          nodes: get().nodes.map((n) =>
            n.id === id ? { ...n, data: { ...n.data, ...data } } : n
          ),
        })
      },

      setWorkflowName: (name) => set({ name }),

      reset: () => set(initialState),

      // ── Undo ──
      undo: () => {
        const op = useUndoRedoStore.getState().undo()
        if (!op) return

        const state = get()
        switch (op.type) {
          case 'add_node':
            // 撤销添加 = 删除节点
            set({
              nodes: state.nodes.filter((n) => n.id !== op.node.id),
              edges: state.edges.filter(
                (e) => e.source !== op.node.id && e.target !== op.node.id
              ),
            })
            break

          case 'remove_node':
            // 撤销删除 = 恢复节点和边
            set({
              nodes: [...state.nodes, op.node],
              edges: [...state.edges, ...op.edges],
            })
            break

          case 'move_node':
            // 撤销移动 = 恢复原位置
            set({
              nodes: state.nodes.map((n) =>
                n.id === op.nodeId
                  ? { ...n, position: { x: op.from.x, y: op.from.y } }
                  : n
              ),
            })
            break

          case 'remove_edge':
            // 撤销删除边 = 恢复边
            set({ edges: [...state.edges, op.edge] })
            break

          case 'add_edge':
            // 撤销添加边 = 删除边
            set({
              edges: state.edges.filter((e) => e.id !== op.edge.id),
            })
            break

          case 'batch':
            // 撤销批量 = 逆序执行每个操作的撤销
            for (const subOp of [...op.operations].reverse()) {
              useUndoRedoStore.getState().undo()
              // 递归应用（简化处理：只处理常见类型）
              if (subOp.type === 'add_node') {
                set({
                  nodes: get().nodes.filter((n) => n.id !== subOp.node.id),
                })
              } else if (subOp.type === 'remove_node') {
                set({ nodes: [...get().nodes, subOp.node] })
              }
            }
            break
        }
      },

      // ── Redo ──
      redo: () => {
        const op = useUndoRedoStore.getState().redo()
        if (!op) return

        const state = get()
        switch (op.type) {
          case 'add_node':
            // 重做添加 = 重新添加节点
            set({ nodes: [...state.nodes, op.node] })
            break

          case 'remove_node':
            // 重做删除 = 再次删除节点
            set({
              nodes: state.nodes.filter((n) => n.id !== op.node.id),
              edges: state.edges.filter(
                (e) => e.source !== op.node.id && e.target !== op.node.id
              ),
            })
            break

          case 'move_node':
            // 重做移动 = 移动到新位置
            set({
              nodes: state.nodes.map((n) =>
                n.id === op.nodeId
                  ? { ...n, position: { x: op.to.x, y: op.to.y } }
                  : n
              ),
            })
            break

          case 'remove_edge':
            // 重做删除边 = 再次删除边
            set({
              edges: state.edges.filter((e) => e.id !== op.edge.id),
            })
            break

          case 'add_edge':
            // 重做添加边 = 重新添加边
            set({ edges: [...state.edges, op.edge] })
            break

          case 'batch':
            for (const subOp of op.operations) {
              if (subOp.type === 'add_node') {
                set({ nodes: [...get().nodes, subOp.node] })
              } else if (subOp.type === 'remove_node') {
                set({
                  nodes: get().nodes.filter((n) => n.id !== subOp.node.id),
                })
              }
            }
            break
        }
      },
    }),
    { name: 'workflow-store' }
  )
)
