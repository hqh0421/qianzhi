'use client'

import { formatDateTime } from '@/lib/datetime'

export function formatDuration(durationMs?: number) {
  const value = Number(durationMs || 0)
  if (value < 1000) return `${value}ms`
  return `${(value / 1000).toFixed(value >= 10_000 ? 0 : 1)}s`
}

export function formatTime(value?: string) {
  return formatDateTime(value)
}

export function statusClass(status?: string) {
  return status === 'failed' || status === 'error'
    ? 'error'
    : status === 'running'
      ? 'running'
      : status === 'pending' || status === 'waiting_approval'
        ? 'pending'
        : 'success'
}
