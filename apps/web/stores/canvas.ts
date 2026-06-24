/**
 * Canvas Mode Store（手/框选模式切换）。
 * 参考 Sim 的 interaction-mode，控制画布交互模式。
 */

import { create } from 'zustand'

export type CanvasMode = 'hand' | 'pointer'

interface CanvasStore {
  mode: CanvasMode
  setMode: (mode: CanvasMode) => void
}

export const useCanvasStore = create<CanvasStore>()((set) => ({
  mode: 'hand',
  setMode: (mode) => set({ mode }),
}))
