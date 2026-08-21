import { useCallback, useEffect, useRef, useState } from 'react'
import {
  deleteWorkflowRequest,
  listWorkflows,
  patchWorkflow,
  patchWorkflowRequired,
  saveWorkflowState,
} from '@/features/workflows/api/workflows'
import {
  createBlankWorkflow,
  getErrorMessage,
  sortPinnedItems,
  toWorkflowSavePayload,
  type WorkspaceModule,
} from '@/features/workspace/model/workspace-page'
import type { WorkflowDefinition } from '@/lib/workflows'
import { getActiveExecutionWorkflowId } from '@/features/workflows/store/workflow-execution-store-adapter'
import { useToastStore } from '@/stores/toast'
import { pushWorkspaceRecordPath, routeRecordId, workflowPath } from '@/features/workspace/model/workspace-route'

type SetWorkflows = (
  workflows: WorkflowDefinition[] | ((current: WorkflowDefinition[]) => WorkflowDefinition[]),
) => void

type Options = {
  setActiveModule: (module: WorkspaceModule) => void
  setWorkflow: (workflow: WorkflowDefinition | null) => void
  setWorkflowName: (name: string) => void
  setWorkflows: SetWorkflows
  workflow: WorkflowDefinition | null
  workflows: WorkflowDefinition[]
}

export function useWorkflowListController({
  setActiveModule,
  setWorkflow,
  setWorkflowName,
  setWorkflows,
  workflow,
  workflows,
}: Options) {
  const [menuId, setMenuId] = useState<string | null>(null)
  const [renamingId, setRenamingId] = useState<string | null>(null)
  const [renamingName, setRenamingName] = useState('')
  const renameCancelledRef = useRef(false)

  useEffect(() => {
    void (async () => {
      const data = await listWorkflows()
      const loaded = data.workflows || []
      if (!loaded.length) {
        const blank = createBlankWorkflow()
        setWorkflows([blank])
        setWorkflow(blank)
        return
      }
      setWorkflows(loaded)

      const requestedWorkflowId = routeRecordId(window.location.pathname, 'workflows')
        || new URLSearchParams(window.location.search).get('workflowId')
      const savedWorkflowId = localStorage.getItem('qianzhi_workflowId')
      const targetWorkflowId = requestedWorkflowId || savedWorkflowId
      if (targetWorkflowId) {
        const targetWorkflow = loaded.find((item) => item.id === targetWorkflowId)
        if (targetWorkflow) {
          setWorkflow(targetWorkflow)
          localStorage.setItem('qianzhi_workflowId', targetWorkflow.id)
          return
        }
      }
      setWorkflow(workflow || loaded[0])
    })()
  }, [])

  useEffect(() => {
    if (!menuId) return
    function closeWorkflowMenu(event: PointerEvent) {
      if (!(event.target as HTMLElement).closest('[data-workflow-menu]')) setMenuId(null)
    }
    document.addEventListener('pointerdown', closeWorkflowMenu)
    return () => document.removeEventListener('pointerdown', closeWorkflowMenu)
  }, [menuId])

  const createWorkflow = useCallback(() => {
    const next = createBlankWorkflow(`空白工作流 ${workflows.length + 1}`)
    setWorkflows((current) => [next, ...current])
    setWorkflow(next)
    setActiveModule('workflow')
    pushWorkspaceRecordPath(workflowPath(next.id))
  }, [setActiveModule, setWorkflow, setWorkflows, workflows.length])

  const selectWorkflow = useCallback((item: WorkflowDefinition) => {
    setWorkflow(item)
    setActiveModule('workflow')
    pushWorkspaceRecordPath(workflowPath(item.id))
  }, [setActiveModule, setWorkflow])

  const startRename = useCallback((item: WorkflowDefinition) => {
    renameCancelledRef.current = false
    setRenamingId(item.id)
    setRenamingName(item.name)
    setMenuId(null)
  }, [])

  const cancelRename = useCallback(() => {
    renameCancelledRef.current = true
  }, [])

  const submitRename = useCallback(async (item: WorkflowDefinition) => {
    if (renamingId !== item.id) return
    const cancelled = renameCancelledRef.current
    renameCancelledRef.current = false
    const name = renamingName.trim()
    setRenamingId(null)
    setRenamingName('')
    if (cancelled || !name || name === item.name) return

    const next = { ...item, name, updatedAt: new Date().toISOString() }
    setWorkflows((current) => current.map((candidate) => candidate.id === item.id ? next : candidate))
    if (workflow?.id === item.id) {
      setWorkflow(next)
      setWorkflowName(name)
    }

    try {
      const data = await patchWorkflow(item.id, { name })
      const savedWorkflow = data.workflow || next
      setWorkflows((current) => current.map((candidate) => candidate.id === item.id ? savedWorkflow : candidate))
      if (getActiveExecutionWorkflowId() === item.id) {
        setWorkflow(savedWorkflow)
        setWorkflowName(savedWorkflow.name)
      }
    } catch (renameError) {
      try {
        // A new blank workflow is local until its first full-state save.
        const data = await saveWorkflowState(item.id, toWorkflowSavePayload(next))
        const savedWorkflow = data.workflow || next
        setWorkflows((current) => current.map((candidate) => candidate.id === item.id ? savedWorkflow : candidate))
        if (getActiveExecutionWorkflowId() === item.id) {
          setWorkflow(savedWorkflow)
          setWorkflowName(savedWorkflow.name)
        }
      } catch (saveError) {
        setWorkflows((current) => current.map((candidate) => candidate.id === item.id ? item : candidate))
        if (getActiveExecutionWorkflowId() === item.id) {
          setWorkflow(item)
          setWorkflowName(item.name)
        }
        useToastStore.getState().addToast('error', getErrorMessage(saveError || renameError, '重命名失败，请稍后重试'))
      }
    }
  }, [renamingId, renamingName, setWorkflow, setWorkflowName, setWorkflows, workflow?.id])

  const copyWorkflow = useCallback((id: string) => {
    const current = workflows.find((item) => item.id === id)
    if (!current) return
    const now = new Date().toISOString()
    const copied = { ...current, id: `wf_${Date.now()}`, name: `${current.name} 副本`, createdAt: now, updatedAt: now }
    setWorkflows((items) => [copied, ...items])
    setWorkflow(copied)
    setActiveModule('workflow')
    pushWorkspaceRecordPath(workflowPath(copied.id))
  }, [setActiveModule, setWorkflow, setWorkflows, workflows])

  const togglePinned = useCallback(async (item: WorkflowDefinition) => {
    setMenuId(null)
    try {
      const data = await patchWorkflowRequired(item.id, { pinned: !item.pinned })
      setWorkflows((current) => sortPinnedItems(
        current.map((candidate) => candidate.id === item.id ? data.workflow : candidate),
      ))
      if (getActiveExecutionWorkflowId() === item.id) setWorkflow(data.workflow)
    } catch (pinError) {
      useToastStore.getState().addToast('error', getErrorMessage(pinError, '更新工作流失败'))
    }
  }, [setWorkflow, setWorkflows])

  const deleteWorkflowById = useCallback(async (id: string) => {
    try {
      await deleteWorkflowRequest(id)
      const next = workflows.filter((item) => item.id !== id)
      const fallback = next[0] ?? createBlankWorkflow()
      setWorkflows(next.length ? next : [fallback])
      if (getActiveExecutionWorkflowId() === id) {
        setWorkflow(fallback)
        pushWorkspaceRecordPath(workflowPath(fallback.id))
      }
      return true
    } catch (deleteError) {
      useToastStore.getState().addToast('error', getErrorMessage(deleteError, '删除工作流失败'))
      return false
    }
  }, [setWorkflow, setWorkflows, workflows])

  const toggleMenu = useCallback((item: WorkflowDefinition) => {
    setMenuId((current) => current === item.id ? null : item.id)
  }, [])

  return {
    cancelRename,
    closeMenu: () => setMenuId(null),
    copyWorkflow,
    createWorkflow,
    deleteWorkflowById,
    menuId,
    renamingId,
    renamingName,
    selectWorkflow,
    setRenamingName,
    startRename,
    submitRename,
    toggleMenu,
    togglePinned,
  }
}
