/**
 * Undo/Redo Store（纯栈管理，快照模式）。
 * 只负责管理快照栈，具体恢复逻辑由 workflow store 处理。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { Node, Edge } from 'reactflow'

export interface CanvasSnapshot {
  nodes: Node[]
  edges: Edge[]
}

interface UndoRedoStore {
  undoStack: CanvasSnapshot[]
  redoStack: CanvasSnapshot[]
  maxStackSize: number

  pushUndo: (snapshot: CanvasSnapshot) => void
  popUndo: () => CanvasSnapshot | null
  pushRedo: (snapshot: CanvasSnapshot) => void
  popRedo: () => CanvasSnapshot | null
  clear: () => void
}

function deepCopySnapshot(s: CanvasSnapshot): CanvasSnapshot {
  return {
    nodes: s.nodes.map((n) => ({ ...n, position: { x: n.position.x, y: n.position.y }, data: { ...n.data } })),
    edges: s.edges.map((e) => ({ ...e })),
  }
}

export const useUndoRedoStore = create<UndoRedoStore>()(
  devtools(
    (set, get) => ({
      undoStack: [],
      redoStack: [],
      maxStackSize: 50,

      pushUndo: (snapshot) => {
        const { undoStack, maxStackSize } = get()
        const copy = deepCopySnapshot(snapshot)
        const newStack = [...undoStack, copy]
        if (newStack.length > maxStackSize) newStack.shift()
        set({ undoStack: newStack })
      },

      popUndo: () => {
        const { undoStack } = get()
        if (!undoStack.length) return null
        const snapshot = undoStack[undoStack.length - 1]
        set({ undoStack: undoStack.slice(0, -1) })
        return snapshot
      },

      pushRedo: (snapshot) => {
        const { redoStack } = get()
        set({ redoStack: [...redoStack, deepCopySnapshot(snapshot)] })
      },

      popRedo: () => {
        const { redoStack } = get()
        if (!redoStack.length) return null
        const snapshot = redoStack[redoStack.length - 1]
        set({ redoStack: redoStack.slice(0, -1) })
        return snapshot
      },

      clear: () => set({ undoStack: [], redoStack: [] }),
    }),
    { name: 'undo-redo-store' }
  )
)
