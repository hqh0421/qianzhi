'use client'

/**
 * 画布工具栏组件（参考 Sim action-bar + Dify 模式切换）。
 * 包含撤销/重做、保存、手/鼠标模式切换、自动保存开关。
 */

import { useState, useCallback, useEffect, useSyncExternalStore } from 'react'
import { MousePointer2, Hand, Redo2, Save, Undo2 } from 'lucide-react'
import { useWorkflowStore } from '@/stores/workflow'
import { useUndoRedoStore } from '@/stores/undo-redo'
import { useCanvasStore } from '@/stores/canvas'

// ── 自动保存开关：localStorage 持久化 ──
const AUTO_SAVE_KEY = 'qianzhi:auto-save'

function getAutoSaveInitial(): boolean {
  if (typeof window === 'undefined') return true
  const v = localStorage.getItem(AUTO_SAVE_KEY)
  return v !== 'false'
}

function subscribeAutoSave(callback: () => void): () => void {
  window.addEventListener('storage', callback)
  return () => window.removeEventListener('storage', callback)
}

function getAutoSaveSnapshot(): boolean {
  return getAutoSaveInitial()
}

function getAutoSaveServerSnapshot(): boolean {
  return true
}

export function useAutoSave() {
  return useSyncExternalStore(subscribeAutoSave, getAutoSaveSnapshot, getAutoSaveServerSnapshot)
}

export function setAutoSave(value: boolean) {
  localStorage.setItem(AUTO_SAVE_KEY, String(value))
  window.dispatchEvent(new StorageEvent('storage', { key: AUTO_SAVE_KEY }))
}

// ── 保存状态回调 ──
let _saveStatusCallback: ((status: 'saving' | 'saved' | 'error' | 'idle') => void) | null = null

export function notifySaveStatus(status: 'saving' | 'saved' | 'error' | 'idle') {
  _saveStatusCallback?.(status)
}

interface CanvasToolbarProps {
  onSave?: () => Promise<void>
}

export function CanvasToolbar({ onSave }: CanvasToolbarProps) {
  const undo = useWorkflowStore((s) => s.undo)
  const redo = useWorkflowStore((s) => s.redo)
  const canUndo = useUndoRedoStore((s) => s.undoStack.length > 0)
  const canRedo = useUndoRedoStore((s) => s.redoStack.length > 0)
  const [saveStatus, setSaveStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const mode = useCanvasStore((s) => s.mode)
  const setMode = useCanvasStore((s) => s.setMode)
  const autoSave = useAutoSave()

  // 注册保存状态回调
  useEffect(() => {
    _saveStatusCallback = setSaveStatus
    return () => { _saveStatusCallback = null }
  }, [])

  // saved 状态 2 秒后自动恢复
  useEffect(() => {
    if (saveStatus === 'saved') {
      const t = setTimeout(() => setSaveStatus('idle'), 2000)
      return () => clearTimeout(t)
    }
  }, [saveStatus])

  const handleSave = useCallback(async () => {
    if (!onSave || saveStatus === 'saving') return
    setSaveStatus('saving')
    try {
      await onSave()
      setSaveStatus('saved')
    } catch {
      setSaveStatus('error')
    }
  }, [onSave, saveStatus])

  const toggleAutoSave = useCallback(() => {
    setAutoSave(!autoSave)
  }, [autoSave])



  return (
    <div className="canvasToolbar">
      {/* 模式切换 */}
      <button
        className={`canvasToolbarButton ${mode === 'hand' ? 'active' : ''}`}
        onClick={() => setMode('hand')}
        title="拖动画布 (H)"
        type="button"
      >
        <Hand size={15} />
      </button>
      <button
        className={`canvasToolbarButton ${mode === 'pointer' ? 'active' : ''}`}
        onClick={() => setMode('pointer')}
        title="框选模式 (V)"
        type="button"
      >
        <MousePointer2 size={15} />
      </button>

      <div className="canvasToolbarDivider" />

      {/* 撤销/重做 */}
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

      <div className="canvasToolbarDivider" />

      {/* 保存 */}
      <button
        className="canvasToolbarButton"
        disabled={saveStatus === 'saving'}
        onClick={handleSave}
        title="保存工作流 (Ctrl+S)"
        type="button"
        style={
          saveStatus === 'saved'
            ? { color: '#22c55e', borderColor: '#22c55e' }
            : saveStatus === 'error'
              ? { color: '#ef4444', borderColor: '#fecaca' }
              : undefined
        }
      >
        <Save size={15} />
      </button>
      <span className="saveStatusText">
        {saveStatus === 'saving' && '保存中...'}
        {saveStatus === 'saved' && '已保存'}
        {saveStatus === 'error' && '保存失败'}
      </span>

      <div className="canvasToolbarDivider" />

      {/* 自动保存开关 */}
      <label className="autoSaveToggle" title={autoSave ? '自动保存已开启' : '自动保存已关闭'}>
        <input
          checked={autoSave}
          onChange={toggleAutoSave}
          type="checkbox"
        />
        <span className="autoSaveLabel">自动保存</span>
      </label>
    </div>
  )
}
