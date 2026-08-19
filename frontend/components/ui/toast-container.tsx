'use client'

/**
 * Toast 通知容器组件（参考 Sim toast-container.tsx）。
 * 全局浮层，显示保存成功/失败、操作反馈。
 */

import { useEffect } from 'react'
import { CheckCircle, AlertCircle, Info, X } from 'lucide-react'
import { useToastStore, type ToastType } from '@/stores/toast'

const ICONS: Record<ToastType, React.ReactNode> = {
  success: <CheckCircle size={16} />,
  error: <AlertCircle size={16} />,
  info: <Info size={16} />,
}

const COLORS: Record<ToastType, { bg: string; border: string; text: string; icon: string }> = {
  success: { bg: '#f0fdf4', border: '#bbf7d0', text: '#166534', icon: '#22c55e' },
  error: { bg: '#fef2f2', border: '#fecaca', text: '#991b1b', icon: '#ef4444' },
  info: { bg: '#eff6ff', border: '#bfdbfe', text: '#1e40af', icon: '#3b82f6' },
}

function ToastItem({ id, type, message }: { id: string; type: ToastType; message: string }) {
  const removeToast = useToastStore((s) => s.removeToast)
  const colors = COLORS[type]

  useEffect(() => {
    // 入场动画
    const el = document.getElementById(id)
    if (el) {
      el.style.transform = 'translateX(120%)'
      el.style.opacity = '0'
      requestAnimationFrame(() => {
        el.style.transition = 'transform 0.3s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.3s ease'
        el.style.transform = 'translateX(0)'
        el.style.opacity = '1'
      })
    }
  }, [id])

  const handleClose = () => {
    const el = document.getElementById(id)
    if (el) {
      el.style.transition = 'transform 0.25s ease, opacity 0.25s ease'
      el.style.transform = 'translateX(120%)'
      el.style.opacity = '0'
      setTimeout(() => removeToast(id), 250)
    } else {
      removeToast(id)
    }
  }

  return (
    <div
      id={id}
      className="toastItem"
      style={{
        alignItems: 'center',
        background: colors.bg,
        border: `1px solid ${colors.border}`,
        borderRadius: 10,
        boxShadow: '0 4px 12px rgba(0,0,0,0.08), 0 1px 3px rgba(0,0,0,0.06)',
        display: 'flex',
        gap: 8,
        padding: '10px 14px',
        transform: 'translateX(120%)',
        width: 280,
      }}
    >
      <span style={{ color: colors.icon, display: 'flex', flexShrink: 0 }}>
        {ICONS[type]}
      </span>
      <span style={{ color: colors.text, flex: 1, fontSize: 13, fontWeight: 500, lineHeight: 1.4 }}>
        {message}
      </span>
      <button
        onClick={handleClose}
        style={{
          alignItems: 'center',
          background: 'none',
          border: 'none',
          color: colors.text,
          cursor: 'pointer',
          display: 'flex',
          flexShrink: 0,
          opacity: 0.5,
          padding: 2,
        }}
        type="button"
      >
        <X size={14} />
      </button>
    </div>
  )
}

export function ToastContainer() {
  const toasts = useToastStore((s) => s.toasts)

  if (!toasts.length) return null

  return (
    <div
      style={{
        bottom: 20,
        display: 'flex',
        flexDirection: 'column',
        gap: 8,
        pointerEvents: 'none',
        position: 'fixed',
        right: 20,
        zIndex: 9999,
      }}
    >
      {toasts.map((t) => (
        <div key={t.id} style={{ pointerEvents: 'auto' }}>
          <ToastItem id={t.id} message={t.message} type={t.type} />
        </div>
      ))}
    </div>
  )
}
