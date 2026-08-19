/**
 * Canvas Mode Store（手/框选模式切换 + 缩放控制）。
 * 参考 Sim 的 interaction-mode，控制画布交互模式。
 */

import { create } from 'zustand'
import type { ReactFlowInstance } from 'reactflow'

export type CanvasMode = 'hand' | 'pointer'

interface CanvasStore {
  mode: CanvasMode
  setMode: (mode: CanvasMode) => void
  isFullscreen: boolean
  toggleFullscreen: () => void
  setFullscreen: (v: boolean) => void
  reactFlowInstance: ReactFlowInstance | null
  setReactFlowInstance: (instance: ReactFlowInstance | null) => void
}

export const useCanvasStore = create<CanvasStore>()((set) => ({
  mode: 'hand',
  setMode: (mode) => set({ mode }),
  isFullscreen: false,
  toggleFullscreen: () => set((s) => ({ isFullscreen: !s.isFullscreen })),
  setFullscreen: (v) => set({ isFullscreen: v }),
  reactFlowInstance: null,
  setReactFlowInstance: (instance) => set({ reactFlowInstance: instance }),
}))
