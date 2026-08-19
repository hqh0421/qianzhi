'use client'

import { useSyncExternalStore } from 'react'

const AUTO_SAVE_KEY = 'qianzhi:auto-save'

function getAutoSaveSnapshot(): boolean {
  if (typeof window === 'undefined') return true
  return localStorage.getItem(AUTO_SAVE_KEY) !== 'false'
}

function subscribeAutoSave(callback: () => void): () => void {
  window.addEventListener('storage', callback)
  return () => window.removeEventListener('storage', callback)
}

export function useAutoSave() {
  return useSyncExternalStore(subscribeAutoSave, getAutoSaveSnapshot, () => true)
}

export function setAutoSave(value: boolean) {
  localStorage.setItem(AUTO_SAVE_KEY, String(value))
  window.dispatchEvent(new StorageEvent('storage', { key: AUTO_SAVE_KEY }))
}

let saveStatusCallback: ((status: 'saving' | 'saved' | 'error' | 'idle') => void) | null = null

export function registerSaveStatusCallback(callback: typeof saveStatusCallback) {
  saveStatusCallback = callback
}

export function notifySaveStatus(status: 'saving' | 'saved' | 'error' | 'idle') {
  saveStatusCallback?.(status)
}
