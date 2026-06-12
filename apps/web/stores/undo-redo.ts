/**
 * Undo/Redo Zustand Store（参考 Sim stores/undo-redo 简化版）。
 * 记录画布操作栈，支持撤销和重做。
 *
 * 操作类型：
 * - add_node: 添加节点
 * - remove_node: 删除节点（保存完整节点数据）
 * - move_node: 移动节点位置（保存前后坐标）
 * - add_edge: 添加连线
 * - remove_edge: 删除连线（保存完整边数据）
 * - batch: 批量操作（如框选删除）
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { Node, Edge } from 'reactflow'

// ── 操作类型定义 ──

export interface AddNodeOp {
  type: 'add_node'
  node: Node
}

export interface RemoveNodeOp {
  type: 'remove_node'
  node: Node
  // 删除节点时关联的边
  edges: Edge[]
}

export interface MoveNodeOp {
  type: 'move_node'
  nodeId: string
  from: { x: number; y: number }
  to: { x: number; y: number }
}

export interface AddEdgeOp {
  type: 'add_edge'
  edge: Edge
}

export interface RemoveEdgeOp {
  type: 'remove_edge'
  edge: Edge
}

export interface BatchOp {
  type: 'batch'
  operations: UndoOperation[]
}

export type UndoOperation =
  | AddNodeOp
  | RemoveNodeOp
  | MoveNodeOp
  | AddEdgeOp
  | RemoveEdgeOp
  | BatchOp

// ── Store 定义 ──

interface UndoRedoStore {
  undoStack: UndoOperation[]
  redoStack: UndoOperation[]
  maxStackSize: number

  // Actions
  push: (operation: UndoOperation) => void
  undo: () => UndoOperation | null
  redo: () => UndoOperation | null
  canUndo: () => boolean
  canRedo: () => boolean
  clear: () => void
}

export const useUndoRedoStore = create<UndoRedoStore>()(
  devtools(
    (set, get) => ({
      undoStack: [],
      redoStack: [],
      maxStackSize: 50,

      push: (operation) => {
        const { undoStack, maxStackSize } = get()
        const newStack = [...undoStack, operation]
        // 限制栈大小
        if (newStack.length > maxStackSize) newStack.shift()
        set({ undoStack: newStack, redoStack: [] }) // 新操作清空 redo 栈
      },

      undo: () => {
        const { undoStack, redoStack } = get()
        if (!undoStack.length) return null
        const op = undoStack[undoStack.length - 1]
        set({
          undoStack: undoStack.slice(0, -1),
          redoStack: [...redoStack, op],
        })
        return op
      },

      redo: () => {
        const { undoStack, redoStack } = get()
        if (!redoStack.length) return null
        const op = redoStack[redoStack.length - 1]
        set({
          redoStack: redoStack.slice(0, -1),
          undoStack: [...undoStack, op],
        })
        return op
      },

      canUndo: () => get().undoStack.length > 0,
      canRedo: () => get().redoStack.length > 0,

      clear: () => set({ undoStack: [], redoStack: [] }),
    }),
    { name: 'undo-redo-store' }
  )
)
