/**
 * Workflow Zustand Store（参考 Sim stores/workflows/workflow/store.ts 简化版）。
 * 管理画布上的节点、连线和选中状态。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { Node, Edge } from 'reactflow'
import { getBlock } from '@/blocks/registry'

export interface WorkflowStore {
  nodes: Node[]
  edges: Edge[]
  selectedNodeId: string | null
  name: string

  // Actions
  setNodes: (nodes: Node[]) => void
  setEdges: (edges: Edge[]) => void
  onNodesChange: (changes: unknown[]) => void
  onEdgesChange: (changes: unknown[]) => void
  addBlock: (type: string, position: { x: number; y: number }) => void
  removeBlock: (id: string) => void
  selectNode: (id: string | null) => void
  updateNodeData: (id: string, data: Record<string, unknown>) => void
  setWorkflowName: (name: string) => void
  reset: () => void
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
        // 应用 React Flow 的节点变更（拖拽、选中、删除等）
        const { applyNodeChanges } = require('reactflow')
        set({ nodes: applyNodeChanges(changes, get().nodes) })
      },

      onEdgesChange: (changes) => {
        const { applyEdgeChanges } = require('reactflow')
        set({ edges: applyEdgeChanges(changes, get().edges) })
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

        set({ nodes: [...get().nodes, newNode] })
      },

      removeBlock: (id) => {
        set({
          nodes: get().nodes.filter((n) => n.id !== id),
          edges: get().edges.filter((e) => e.source !== id && e.target !== id),
          selectedNodeId: get().selectedNodeId === id ? null : get().selectedNodeId,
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
    }),
    { name: 'workflow-store' }
  )
)
