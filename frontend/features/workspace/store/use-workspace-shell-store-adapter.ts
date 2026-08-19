import { useCanvasStore } from '@/stores/canvas'

type WorkspaceShellStoreSource = {
  isFullscreen: boolean
}

export function selectWorkspaceShellFullscreen(state: WorkspaceShellStoreSource) {
  return state.isFullscreen
}

export function useWorkspaceShellStoreAdapter() {
  const isFullscreen = useCanvasStore(selectWorkspaceShellFullscreen)

  return { isFullscreen }
}
