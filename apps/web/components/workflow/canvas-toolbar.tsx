'use client'

/**
 * 画布工具栏组件（参考 Sim action-bar.tsx 简化版）。
 * 包含撤销/重做、缩放控制等画布操作按钮。
 */

import { Redo2, Undo2 } from 'lucide-react'
import { useWorkflowStore } from '@/stores/workflow'
import { useUndoRedoStore } from '@/stores/undo-redo'

export function CanvasToolbar() {
  const undo = useWorkflowStore((s) => s.undo)
  const redo = useWorkflowStore((s) => s.redo)
  const canUndo = useUndoRedoStore((s) => s.undoStack.length > 0)
  const canRedo = useUndoRedoStore((s) => s.redoStack.length > 0)

  return (
    <div className="canvasToolbar">
      <button
        className="canvasToolbarButton"
        disabled={!canUndo}
        onClick={undo}
        title="撤销 (Ctrl+Z)"
        type="button"
      >
        <Undo2 size={15} />
      </button>
      <button
        className="canvasToolbarButton"
        disabled={!canRedo}
        onClick={redo}
        title="重做 (Ctrl+Shift+Z)"
        type="button"
      >
        <Redo2 size={15} />
      </button>
    </div>
  )
}
