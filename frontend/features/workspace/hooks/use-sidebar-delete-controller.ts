import { useCallback, useEffect, useState } from 'react'
import type { SidebarDeleteTarget } from '@/features/workspace/model/workspace-page'

type Options = {
  deleteConversation: (id: string) => Promise<boolean>
  deleteWorkflow: (id: string) => Promise<boolean>
}

export function useSidebarDeleteController({ deleteConversation, deleteWorkflow }: Options) {
  const [target, setTarget] = useState<SidebarDeleteTarget | null>(null)
  const [deleting, setDeleting] = useState(false)

  useEffect(() => {
    if (!target || deleting) return
    function closeDeleteDialog(event: KeyboardEvent) {
      if (event.key === 'Escape') setTarget(null)
    }
    window.addEventListener('keydown', closeDeleteDialog)
    return () => window.removeEventListener('keydown', closeDeleteDialog)
  }, [deleting, target])

  const cancelDelete = useCallback(() => setTarget(null), [])
  const requestDelete = useCallback((nextTarget: SidebarDeleteTarget) => setTarget(nextTarget), [])

  const confirmDelete = useCallback(async () => {
    if (!target || deleting) return
    setDeleting(true)
    const deleted = target.kind === 'conversation'
      ? await deleteConversation(target.id)
      : await deleteWorkflow(target.id)
    setDeleting(false)
    if (deleted) setTarget(null)
  }, [deleteConversation, deleteWorkflow, deleting, target])

  return { cancelDelete, confirmDelete, deleting, requestDelete, target }
}
